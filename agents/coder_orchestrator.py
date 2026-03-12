"""
Coder Orchestrator Agent
Orchestrates coder.py (code generation) + coder_validate.py (Ruff validation).

The LLM server only dispatches to `orchestrate_coder_phase` which does the
real work deterministically — same pattern as design_orchestrator_agent.py.

Server mode:   python agents/coder_orchestrator.py --server
One-shot mode: python agents/coder_orchestrator.py --file path/to/validated_detailed_design.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import anyio
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from any_agent.tools.a2a import a2a_tool_async

from utils import config
from utils.logging_config import setup_logger
from utils.mlflow_utils import (
    build_agent_callbacks,
    get_last_usage,
    log_task_event,
    log_mlflow_performance,
)
from utils.git_ops import maybe_commit_and_push_output

load_dotenv()

CODER_ORCHESTRATOR_PORT = config.CODER_ORCHESTRATOR_PORT
CODER_ORCHESTRATOR_ENDPOINT = "/orchestrate-implementation"
CODER_ORCHESTRATOR_TIMEOUT = float(os.getenv("CODER_ORCHESTRATOR_TIMEOUT", "1800.0"))  # 30 min

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "coder_orchestrator_conversations.jsonl")

logger = setup_logger(
    "coder-orchestrator",
    log_file=os.path.join(config.LOG_DIR, "coder_orchestrator.log"),
    level=config.LOG_LEVEL,
)

# ---------------------------------------------------------------------------
# Deterministic orchestration function — exposed as the single LLM tool
# ---------------------------------------------------------------------------

async def orchestrate_coder_phase(design_path: str = "") -> str:
    """
    Orchestrate the full code generation + Ruff validation pipeline.

    Steps:
      1. Call coder.py (smolagents code-gen agent) to generate a Streamlit app.
      2. Call orc1.py (deterministic loop) to apply fixes.
      3. Discover all generated .py files in OUTPUT_DIR.
      4. Call coder_validate.py (Ruff) for each .py file individually.

    Args:
        design_path: Absolute path to validated_detailed_design.json.
                     Defaults to OUTPUT_DIR/validated_detailed_design.json.

    Returns:
        Human-readable summary of both steps.
    """
    started_at = time.time()

    def _extract_orc1_status(response) -> str | None:
        try:
            if isinstance(response, dict):
                payload = response.get("data", response)
                if isinstance(payload, dict):
                    if "result" in payload:
                        payload = payload["result"]
                    if isinstance(payload, dict) and "status" in payload:
                        return str(payload["status"])
                if isinstance(payload, str):
                    try:
                        parsed = json.loads(payload)
                        if isinstance(parsed, dict) and "status" in parsed:
                            return str(parsed["status"])
                    except Exception:
                        return None
            else:
                text = str(response)
                parsed = json.loads(text)
                if isinstance(parsed, dict) and "status" in parsed:
                    return str(parsed["status"])
        except Exception:
            return None
        return None

    # Resolve design path
    if not design_path:
        design_path = os.path.join(config.OUTPUT_DIR, "validated_detailed_design.json")
    elif not os.path.isabs(design_path):
        design_path = os.path.abspath(design_path)

    logger.info(f"=== Starting Code Generation Phase ===")
    logger.info(f"Design path: {design_path}")

    # ------------------------------------------------------------------
    # Step 1: Code Generation
    # ------------------------------------------------------------------
    logger.info(f"[Step 1] Calling Code Generation Agent at {config.CODEGEN_AGENT_URL}")
    codegen_ok = False
    try:
        call_coder = await a2a_tool_async(
            url=config.CODEGEN_AGENT_URL,
            toolname="call_coder",
            http_kwargs={"timeout": config.CODING_PHASE_TIMEOUT},
        )
        codegen_prompt = (
            f"Generate a modular Streamlit application based on the detailed design "
            f"provided in JSON format at: {design_path}. "
            f"Create all code files in the absolute directory: {config.OUTPUT_DIR}. "
            f"The main entry point must be: {os.path.join(config.OUTPUT_DIR, 'app.py')}."
        )
        codegen_response = await call_coder(codegen_prompt)
        logger.info(f"Code generation complete: {str(codegen_response)[:200]}")
        log_task_event(
            agent_name="coder-orchestrator",
            conversation_log_path=CONVERSATION_LOG_PATH,
            status="success",
            prompt=codegen_prompt,
            response=str(codegen_response),
            usage=get_last_usage("coder-orchestrator"),
            extra={"step": "codegen"},
        )
        codegen_ok = True
    except Exception as e:
        logger.error(f"Code generation failed: {e}", exc_info=True)
        log_task_event(
            agent_name="coder-orchestrator",
            conversation_log_path=CONVERSATION_LOG_PATH,
            status="failure",
            prompt="codegen",
            error=str(e),
            usage=get_last_usage("coder-orchestrator"),
        )
        raise RuntimeError(f"Code generation failed: {e}") from e

    # ------------------------------------------------------------------
    # Step 2: ORC1 (deterministic loop)
    # ------------------------------------------------------------------
    logger.info(f"[Step 2] Calling ORC1 at {config.ORC1_URL}")
    orc1_summary = "skipped"
    orc1_status = None
    try:
        call_orc1 = await a2a_tool_async(
            url=config.ORC1_URL,
            toolname="call_orc1",
            http_kwargs={"timeout": CODER_ORCHESTRATOR_TIMEOUT},
        )
        orc1_response = await call_orc1(json.dumps({"max_iters": 5}))
        logger.info(f"ORC1 complete: {str(orc1_response)[:200]}")
        orc1_status = _extract_orc1_status(orc1_response)
        log_task_event(
            agent_name="coder-orchestrator",
            conversation_log_path=CONVERSATION_LOG_PATH,
            status="success",
            prompt="orc1",
            response=str(orc1_response),
            usage=get_last_usage("coder-orchestrator"),
            extra={"step": "orc1"},
        )
        orc1_summary = "completed"
    except Exception as e:
        logger.warning(f"ORC1 failed (non-blocking): {e}", exc_info=True)
        log_task_event(
            agent_name="coder-orchestrator",
            conversation_log_path=CONVERSATION_LOG_PATH,
            status="failure",
            prompt="orc1",
            error=str(e),
            usage=get_last_usage("coder-orchestrator"),
        )
        orc1_summary = f"failed: {e}"

    if orc1_status == "passed":
        maybe_commit_and_push_output(
            config.OUTPUT_DIR,
            label="code results after agents loop",
            logger=logger,
        )

    # ------------------------------------------------------------------
    # Step 3: Ruff Validation
    # ------------------------------------------------------------------
    logger.info(f"[Step 3] Calling Code Validation Agent at {config.CODER_VALIDATE_URL}")
    validation_summary = "skipped"
    try:
        call_validate = await a2a_tool_async(
            url=config.CODER_VALIDATE_URL,
            toolname="call_coder_validate",
            http_kwargs={"timeout": CODER_ORCHESTRATOR_TIMEOUT},
        )

        # Discover generated Python files — validate_generated_code takes one file_path at a time
        py_files = sorted(
            str(p) for p in Path(config.OUTPUT_DIR).rglob("*.py")
            if "__pycache__" not in p.parts
        )

        if not py_files:
            logger.warning("No Python files found in output directory — skipping validation")
            validation_summary = "no .py files found"
        else:
            file_list = "\n".join(f"  - {f}" for f in py_files)
            validate_msg = (
                f"Validate each of the following Python files with Ruff auto-fix enabled "
                f"(auto_fix=True, store_report=True). "
                f"Call validate_generated_code once per file using the EXACT absolute path listed:\n"
                f"{file_list}"
            )
            logger.info(f"Validating {len(py_files)} Python file(s)")
            validate_response = await call_validate(validate_msg)
            logger.info(f"Code validation complete: {str(validate_response)[:200]}")
            log_task_event(
                agent_name="coder-orchestrator",
                conversation_log_path=CONVERSATION_LOG_PATH,
                status="success",
                prompt=validate_msg,
                response=str(validate_response),
                usage=get_last_usage("coder-orchestrator"),
                extra={"step": "coder-validate", "files_validated": len(py_files)},
            )
            validation_summary = f"{len(py_files)} files validated"

    except Exception as e:
        logger.warning(f"Code validation failed (non-blocking): {e}", exc_info=True)
        log_task_event(
            agent_name="coder-orchestrator",
            conversation_log_path=CONVERSATION_LOG_PATH,
            status="failure",
            prompt="coder-validate",
            error=str(e),
            usage=get_last_usage("coder-orchestrator"),
        )
        validation_summary = f"failed: {e}"

    elapsed = (time.time() - started_at) * 1000.0
    log_mlflow_performance(
        duration_ms=elapsed,
        status="success",
        context={"agent": "coder-orchestrator", "scope": "end_to_end"},
        run_name="coder-orchestrator",
    )

    logger.info("=== Code Generation Phase Complete ===")
    return (
        f"Code generation phase complete.\n"
        f"  Design used:       {design_path}\n"
        f"  Output directory:  {config.OUTPUT_DIR}\n"
        f"  ORC1:              {orc1_summary}\n"
        f"  Ruff validation:   {validation_summary}\n"
        f"  Duration:          {elapsed / 1000:.1f}s"
    )


# ---------------------------------------------------------------------------
# A2A server — thin LLM that only calls orchestrate_coder_phase
# ---------------------------------------------------------------------------

async def main(
    design_path: str | None = None,
    port: int = CODER_ORCHESTRATOR_PORT,
    run_server: bool = True,
) -> None:
    agent = None
    handle = None
    try:
        api_key = os.getenv("OPENAI_API_KEY")

        agent = await AnyAgent.create_async(
            agent_framework="tinyagent",
            agent_config=AgentConfig(
                name="coder-orchestrator",
                description="Orchestrates code generation followed by Ruff-based code validation",
                instructions=(
                    "You are the Coder Orchestrator.\n"
                    "Your ONLY job is to call `orchestrate_coder_phase` when asked.\n"
                    "Pass the `design_path` provided by the caller (if any) to the tool.\n"
                    "Return the result from the tool directly."
                ),
                model_id=config.DEFAULT_MODEL_ID,
                api_key=api_key,
                callbacks=build_agent_callbacks("coder-orchestrator", CONVERSATION_LOG_PATH),
                tools=[orchestrate_coder_phase],
            ),
        )

        cfg = A2AServingConfig(port=port, endpoint=CODER_ORCHESTRATOR_ENDPOINT)
        handle = await agent.serve_async(cfg)
        logger.info(f"Coder Orchestrator listening at http://localhost:{port}{CODER_ORCHESTRATOR_ENDPOINT}")

        if design_path and not run_server:
            # One-shot mode: call the function directly
            logger.info(f"[--file mode] Running coder phase for: {design_path}")
            try:
                result = await orchestrate_coder_phase(design_path)
                logger.info(f"[--file mode] Result:\n{result}")
                print(f"\n{result}")
            except Exception as e:
                logger.error(f"[--file mode] Coder phase failed: {e}", exc_info=True)
            finally:
                await handle.shutdown()
        else:
            try:
                await anyio.sleep_forever()
            except (KeyboardInterrupt, anyio.get_cancelled_exc_class()):
                pass
            finally:
                await handle.shutdown()

    except KeyboardInterrupt:
        logger.info("Coder Orchestrator interrupted by user")
    except Exception as e:
        logger.critical(f"Failed to start Coder Orchestrator: {e}", exc_info=True)
        raise
    finally:
        if handle is not None:
            try:
                await handle.shutdown()
            except Exception:
                pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Coder Orchestrator: code generation + Ruff validation")
    parser.add_argument("--server", action="store_true", help="Run in server mode (default)")
    parser.add_argument(
        "--file",
        dest="file",
        default=None,
        help="Path to validated_detailed_design.json (one-shot mode, then exits)",
    )
    parser.add_argument("--port", type=int, default=CODER_ORCHESTRATOR_PORT)
    args = parser.parse_args()

    run_server = args.server or (args.file is None)

    try:
        anyio.run(main, args.file, args.port, run_server)
    except KeyboardInterrupt:
        pass
