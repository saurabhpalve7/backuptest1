"""
Code validation agent for coder.py output using Ruff CLI.
Exposes /coder-validate; calls validate_generated_code (Ruff) for each Python file.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Sequence

import anyio
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig

from utils.logging_config import setup_logger
from utils import config
from utils.mlflow_utils import (
    build_agent_callbacks,
    get_last_usage,
    log_task_event,
    log_mlflow_performance,
)

load_dotenv()

DEFAULT_CODER_VALIDATE_PORT = int(os.getenv("CODER_VALIDATE_PORT", "7110"))
DEFAULT_TIMEOUT = float(os.getenv("CODER_VALIDATE_TIMEOUT", "60.0"))
DEFAULT_TARGET_DIR = os.getenv("CODER_VALIDATE_DIR", os.path.join("uc3_a2a_pipeline", "out"))

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "coder_validate_conversations.jsonl")

logger = setup_logger(
    "coder-validate-agent",
    log_file=os.path.join(config.LOG_DIR, "coder_validate_agent.log"),
    level=config.LOG_LEVEL,
)


def _discover_python_files(paths: Sequence[str] | None, directory: str) -> list[str]:
    """Return a sorted list of Python files from explicit paths or a directory tree."""
    files: list[str] = []

    if paths:
        files.extend(str(Path(p).resolve()) for p in paths)
    else:
        dir_path = Path(directory)
        if dir_path.is_dir():
            for path in sorted(dir_path.rglob("*.py")):
                if "__pycache__" in path.parts:
                    continue
                files.append(str(path.resolve()))

    return files


async def create_coder_validation_agent(
    port: int = DEFAULT_CODER_VALIDATE_PORT,
) -> tuple[AnyAgent, A2AServingConfig]:
    api_key = os.getenv("OPENAI_API_KEY")

    package_root = Path(__file__).resolve().parents[1]
    server_script = package_root / "mcp_server" / "combined_tools.py"

    mcp_cfg = MCPStdio(
        command=sys.executable,
        args=[str(server_script)],
        tools=["validate_generated_code"],
        client_session_timeout_seconds=600,
    )

    agent = await AnyAgent.create_async(
        agent_framework="tinyagent",
        agent_config=AgentConfig(
            name="coder-validate-agent",
            description="Validates coder.py generated Python code using Ruff CLI via MCP tools",
            instructions=(
                "You are a code validation specialist. For every Python file path provided, call "
                "`validate_generated_code(file_path, auto_fix=True, store_report=True)` to run "
                "Ruff validation with auto-fix and persist a JSON report next to the file. "
                "Return the validation results, remaining issues, and report path."
            ),
            model_id=config.DEFAULT_MODEL_ID,
            api_key=api_key,
            api_base=None,
            callbacks=build_agent_callbacks("coder-validate-agent", CONVERSATION_LOG_PATH),
            tools=[mcp_cfg],
        ),
    )

    serving = A2AServingConfig(port=port, endpoint="/coder-validate")
    return agent, serving


async def main(
    files: Sequence[str] | None = None,
    directory: str = DEFAULT_TARGET_DIR,
    port: int = DEFAULT_CODER_VALIDATE_PORT,
    run_client_once: bool = False,
    client_timeout: float = DEFAULT_TIMEOUT,
) -> None:
    """Run the coder validation agent in server mode or validate once and exit."""
    agent = None
    handle = None

    try:
        agent, _ = await create_coder_validation_agent(port=port)
        cfg = A2AServingConfig(port=port, endpoint="/coder-validate")
        handle = await agent.serve_async(cfg)
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        logger.info(f"Coder validation agent listening at {url}")

        if run_client_once:
            target_files = _discover_python_files(files, directory)
            if not target_files:
                logger.warning("No Python files found for validation.")
                print("No Python files found for validation. Provide --files or ensure the directory exists.")
                return

            from any_agent.tools.a2a import a2a_tool_async

            call_validate = await a2a_tool_async(
                url=url,
                toolname="call_design",
                http_kwargs={"timeout": client_timeout},
            )

            for file_path in target_files:
                msg = (
                    f"Validate Python code at {file_path} with Ruff auto-fix enabled. "
                    "Store a validation report alongside the file (store_report=true) and return the outcome, "
                    "remaining issues, and report path."
                )
                try:
                    started_at = time.time()
                    result = await call_validate(msg)
                    print(result)
                    log_task_event(
                        agent_name="coder-validate-agent",
                        conversation_log_path=CONVERSATION_LOG_PATH,
                        status="success",
                        prompt=msg,
                        response=str(result),
                        usage=get_last_usage("coder-validate-agent"),
                        extra={"file_path": file_path},
                    )
                    log_mlflow_performance(
                        duration_ms=(time.time() - started_at) * 1000.0,
                        status="success",
                        context={"agent": "coder-validate-agent", "scope": "end_to_end"},
                        run_name="coder-validate-agent",
                    )
                except Exception as exc:
                    log_task_event(
                        agent_name="coder-validate-agent",
                        conversation_log_path=CONVERSATION_LOG_PATH,
                        status="failure",
                        prompt=msg,
                        error=str(exc),
                        usage=get_last_usage("coder-validate-agent"),
                        extra={"file_path": file_path},
                    )
                    log_mlflow_performance(
                        duration_ms=(time.time() - started_at) * 1000.0,
                        status="failure",
                        context={"agent": "coder-validate-agent", "scope": "end_to_end"},
                        run_name="coder-validate-agent",
                    )
                    raise
        else:
            try:
                await anyio.sleep_forever()
            except (KeyboardInterrupt, anyio.get_cancelled_exc_class()):
                pass
    finally:
        if handle is not None:
            try:
                await handle.shutdown()
            except Exception:
                pass
        if agent is not None:
            try:
                for client in list(getattr(agent, "_mcp_clients", [])):
                    try:
                        await client.disconnect()
                    except Exception:
                        pass
            except Exception:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Coder validation agent for Ruff-based code checks")
    parser.add_argument("--files", nargs="*", help="Explicit Python files to validate")
    parser.add_argument(
        "--dir",
        dest="directory",
        default=DEFAULT_TARGET_DIR,
        help="Directory containing coder.py generated Python files",
    )
    parser.add_argument("--port", type=int, default=DEFAULT_CODER_VALIDATE_PORT, help="Port for server mode")
    parser.add_argument("--server", action="store_true", help="Run in server mode (for external clients)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Client timeout in seconds")
    args = parser.parse_args()

    try:
        anyio.run(
            main,
            args.files,
            args.directory,
            args.port,
            not args.server,
            args.timeout,
        )
    except KeyboardInterrupt:
        pass
