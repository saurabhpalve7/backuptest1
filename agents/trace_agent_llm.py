"""
LLM-Enhanced Traceability Agent

This agent uses hybrid LLM + deterministic verification for traceability analysis.
It orchestrates the complete workflow from parsing to report generation.

Key Features:
- LLM semantic traceability link generation
- Deterministic evidence-based verification
- Automatic hallucination detection
- Verification and final HTML reports
- Bidirectional completeness and coverage completeness reporting

Port: 7117 (config.TRACE_LLM_AGENT_PORT)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import anyio
from dotenv import load_dotenv

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

load_dotenv()

from any_agent import AnyAgent, AgentConfig
from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from any_agent.tools.a2a import a2a_tool_async

from utils.logging_config import setup_logger
from utils import config
from utils.mlflow_utils import (
    build_agent_callbacks,
    get_last_usage,
    log_mlflow_artifact,
    log_mlflow_performance,
    log_task_event,
)
from utils.git_ops import maybe_commit_and_push_output

# Setup logging
logger = setup_logger(
    "trace-llm-agent",
    log_file=os.path.join(config.LOG_DIR, "trace_llm_agent.log"),
    level=config.LOG_LEVEL,
)

CONVERSATION_LOG_PATH = os.path.join(
    config.LOG_DIR, "conversations", "trace_llm_agent_conversations.jsonl"
)

# MCP tools configuration
TRACE_TOOLS_LLM_PATH = Path(__file__).parent.parent / "mcp_server" / "trace_tools_llm.py"

# Tool selection: all 4 pipeline tools in execution order
ENABLED_TOOLS = [
    "parse_all_traceability_inputs",
    "build_llm_verified_traceability_matrix",
    "generate_verification_html_report",
    "generate_final_rectified_report",
]

# System prompt — instructs LLM to call the 4 tools in strict order
SYSTEM_PROMPT = """You are a traceability analysis agent.

The user will send you a JSON with file paths. You must call these 4 tools IN ORDER:

1. parse_all_traceability_inputs(xml_path, design_json_path, code_dir, db_path)
2. build_llm_verified_traceability_matrix(db_path)
3. generate_verification_html_report(db_path, output_path)
4. generate_final_rectified_report(db_path, output_path)

Extract the paths from the user's JSON message and call each tool with the appropriate arguments.

After calling all 4 tools, return the 'user_message' from the final tool's response."""


def _discover_inputs(workspace_root: Path) -> tuple[str, str, str]:
    """Auto-discover requirements XML, design JSON, and code directory from the workspace.

    Search order:
      XML    — uc3_a2a_pipeline/src/**/*.xml  (most recently modified wins)
      Design — uc3_a2a_pipeline/out/  matching *validated*design*, *detailed_design*, *design*
      Code   — uc3_a2a_pipeline/out/generated_code/  (or any subdir containing .py files)

    Returns (xml_path, design_json_path, code_dir) as absolute strings.
    Raises FileNotFoundError if any input type cannot be found.
    """
    pipeline_dir = workspace_root / "uc3_a2a_pipeline"
    out_dir  = pipeline_dir / "out"

    # ---- Requirements XML — search in/src/root of pipeline dir ---------------
    xml_candidates = []
    for search_dir in [pipeline_dir / "in", pipeline_dir / "src", pipeline_dir]:
        if search_dir.exists():
            xml_candidates = sorted(
                search_dir.glob("**/*.xml"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if xml_candidates:
                break
    if not xml_candidates:
        raise FileNotFoundError(f"No XML file found under {pipeline_dir}")
    xml_path = str(xml_candidates[0].absolute())
    if len(xml_candidates) > 1:
        logger.warning(f"Multiple XML files found — using most recent: {xml_path}")

    # ---- Design JSON -----------------------------------------------------
    design_path = None
    for pattern in ["*validated*design*.json", "*detailed_design*.json", "*design*.json"]:
        matches = sorted(
            out_dir.glob(pattern) if out_dir.exists() else [],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if matches:
            design_path = str(matches[0].absolute())
            if len(matches) > 1:
                logger.warning(f"Multiple design JSON files found — using most recent: {design_path}")
            break
    if design_path is None:
        raise FileNotFoundError(f"No design JSON file found under {out_dir}")

    # ---- Code directory — prefer generated_code/, fall back to out/ itself ---
    py_files_generated = list(out_dir.glob("generated_code/**/*.py")) if out_dir.exists() else []
    py_files_out = [p for p in out_dir.glob("*.py")] if out_dir.exists() else []

    if py_files_generated:
        code_dir_path = out_dir / "generated_code"
    elif py_files_out:
        code_dir_path = out_dir
        logger.warning(f"No .py files in generated_code/ — using out/ directly: {code_dir_path}")
    else:
        # Fall back to generated_code/ even if empty, so traceability can report zero coverage
        code_dir_path = out_dir / "generated_code" if (out_dir / "generated_code").exists() else out_dir
        logger.warning(f"No Python files found — using: {code_dir_path}")
    code_dir = str(code_dir_path.absolute())

    return xml_path, design_path, code_dir


def _cleanup_old_outputs(output_dir: Path) -> None:
    """Delete previous run artifacts from output_dir before starting a new analysis.

    Removes:
      - verification_report_*.html
      - final_report_*.html
      - traceability_llm.db  (so the new run starts with a clean database)
    """
    patterns = ["verification_report_*.html", "comparison_report_*.html", "final_report_*.html", "traceability_llm.db"]
    deleted = []
    for pattern in patterns:
        for f in output_dir.glob(pattern):
            try:
                f.unlink()
                deleted.append(f.name)
            except OSError as e:
                logger.warning(f"Could not delete {f.name}: {e}")
    if deleted:
        logger.info(f"Cleaned up {len(deleted)} old output file(s): {', '.join(deleted)}")
    else:
        logger.info("No old output files to clean up.")


async def create_trace_agent(port: int = None) -> tuple[AnyAgent, A2AServingConfig]:
    """Create and configure the LLM traceability agent."""
    if port is None:
        port = config.TRACE_LLM_AGENT_PORT

    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.warning("OPENAI_API_KEY not found in environment")

    if not TRACE_TOOLS_LLM_PATH.exists():
        raise FileNotFoundError(
            f"MCP tools file not found: {TRACE_TOOLS_LLM_PATH}\n"
            f"Expected location: {TRACE_TOOLS_LLM_PATH.absolute()}"
        )

    mcp_config = MCPStdio(
        command=sys.executable,
        args=[str(TRACE_TOOLS_LLM_PATH)],
        tools=ENABLED_TOOLS,
        client_session_timeout_seconds=1000,
    )

    filesystem_mcp = MCPStdio(
        command="npx",
        args=["-y", "@modelcontextprotocol/server-filesystem", str(config.PROJECT_ROOT)],
        tools=["list_directory", "directory_tree", "read_text_file", "list_allowed_directories"],
        client_session_timeout_seconds=1200,
    )

    agent = await AnyAgent.create_async(
        agent_framework="tinyagent",
        agent_config=AgentConfig(
            name="llm_traceability_agent",
            description="LLM-enhanced traceability agent with deterministic verification",
            instructions=SYSTEM_PROMPT,
            model_id=config.DEFAULT_MODEL_ID,
            api_key=api_key,
            api_base=None,
            callbacks=build_agent_callbacks("trace-llm-agent", CONVERSATION_LOG_PATH),
            tools=[mcp_config, filesystem_mcp],
        ),
    )

    serving = A2AServingConfig(port=port, endpoint="/trace_llm")
    return agent, serving


async def main(
    port: int = None,
    xml_path: str = None,
    design_path: str = None,
    code_dir: str = None,
    run_server: bool = True,
    timeout: float = None,
) -> None:
    """Start the LLM traceability agent in server mode or run once and exit."""
    if port is None:
        port = config.TRACE_LLM_AGENT_PORT
    if timeout is None:
        timeout = config.TRACEABILITY_PHASE_TIMEOUT

    agent = None
    handle = None

    try:
        agent, cfg = await create_trace_agent(port)
        handle = await agent.serve_async(cfg)
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        logger.info(f"Trace LLM Agent listening at {url}")

        # ── auto-discovery: fill missing paths from workspace ───────────────
        if not run_server and (not xml_path or not design_path or not code_dir):
            logger.info("Input paths not fully provided — attempting auto-discovery from workspace...")
            try:
                disc_xml, disc_design, disc_code = _discover_inputs(Path(config.PROJECT_ROOT))
                xml_path    = xml_path    or disc_xml
                design_path = design_path or disc_design
                code_dir    = code_dir    or disc_code
                logger.info(f"  XML:    {xml_path}")
                logger.info(f"  Design: {design_path}")
                logger.info(f"  Code:   {code_dir}")
            except FileNotFoundError as e:
                logger.warning(f"Auto-discovery failed: {e} — switching to server-only mode")
                run_server = True

        if xml_path and not run_server:
            # ── inline client mode ──────────────────────────────────────────
            output_dir = Path(config.OUTPUT_DIR) / "traceability_llm"
            output_dir.mkdir(parents=True, exist_ok=True)
            _cleanup_old_outputs(output_dir)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            db_path           = output_dir / "traceability_llm.db"
            verification_report = output_dir / f"verification_report_{ts}.html"
            final_report        = output_dir / f"final_report_{ts}.html"

            call_trace = await a2a_tool_async(
                url=url,
                toolname="trace_llm",
                http_kwargs={"timeout": timeout},
            )

            msg = json.dumps({
                "requirements_xml_path": str(Path(xml_path).absolute()),
                "design_json_path":      str(Path(design_path).absolute()),
                "code_directory":        str(Path(code_dir).absolute()),
                "output_report_path":    str(verification_report.absolute()),
                "final_report_path":     str(final_report.absolute()),
                "db_path":               str(db_path.absolute()),
            })

            logger.info("Starting traceability analysis...")
            started_at = time.time()

            try:
                result = await call_trace(msg)
                elapsed_ms = (time.time() - started_at) * 1000.0
                logger.info(f"Analysis completed in {elapsed_ms / 1000:.1f}s")

                log_task_event(
                    agent_name="trace-llm-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="success",
                    prompt=msg,
                    response=str(result),
                    usage=get_last_usage("trace-llm-agent"),
                )
                log_mlflow_performance(
                    duration_ms=elapsed_ms,
                    status="success",
                    context={"agent": "trace-llm-agent", "scope": "end_to_end"},
                    run_name="trace-llm-agent",
                )
                if final_report.exists():
                    log_mlflow_artifact(
                        str(final_report),
                        artifact_path="traceability_reports",
                        context={"agent": "trace-llm-agent", "event": "final_report"},
                        run_name="trace-llm-agent",
                    )
                if verification_report.exists():
                    log_mlflow_artifact(
                        str(verification_report),
                        artifact_path="traceability_reports",
                        context={"agent": "trace-llm-agent", "event": "verification_report"},
                        run_name="trace-llm-agent",
                    )
                maybe_commit_and_push_output(
                    config.OUTPUT_DIR,
                    label="traceability-llm",
                    logger=logger,
                )

            except Exception as e:
                elapsed_ms = (time.time() - started_at) * 1000.0
                logger.error(f"Traceability analysis failed: {e}", exc_info=True)
                log_task_event(
                    agent_name="trace-llm-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="failure",
                    prompt=msg,
                    error=str(e),
                    usage=get_last_usage("trace-llm-agent"),
                )
                log_mlflow_performance(
                    duration_ms=elapsed_ms,
                    status="failure",
                    context={"agent": "trace-llm-agent", "scope": "end_to_end"},
                    run_name="trace-llm-agent",
                )
                raise

            return

        # ── server mode ────-────────────────────────────────────────────────
        logger.info("Agent is ready to receive traceability analysis requests.")

        try:
            await anyio.sleep_forever()
        except (KeyboardInterrupt, anyio.get_cancelled_exc_class()):
            logger.info("Trace LLM Agent shutting down")

    except Exception as e:
        logger.critical(f"Failed to start Trace LLM Agent: {e}", exc_info=True)
        raise

    finally:
        if handle is not None:
            try:
                await handle.shutdown()
            except BaseException:
                pass
        if agent is not None:
            for client in list(getattr(agent, "_mcp_clients", [])):
                try:
                    await client.disconnect()
                except BaseException:
                    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="LLM-Enhanced Traceability Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Server mode (default)
  python trace_agent_llm.py --server

  # One-shot client mode (starts server, runs analysis, exits)
  python trace_agent_llm.py --xml basic_cal_1.xml --design validated_detailed_design.json --code uc3_a2a_pipeline/out
""",
    )
    parser.add_argument(
        "--xml",
        default=None,
        help="Path to SysML requirements XML file. If omitted, auto-discovered from uc3_a2a_pipeline/src/",
    )
    parser.add_argument(
        "--design",
        default=None,
        help="Path to validated design JSON file. If omitted, auto-discovered from uc3_a2a_pipeline/out/",
    )
    parser.add_argument(
        "--code",
        default=None,
        help="Directory containing generated Python code. If omitted, auto-discovered from uc3_a2a_pipeline/out/generated_code/",
    )
    parser.add_argument(
        "--server",
        action="store_true",
        help="Run in server-only mode (ignores --xml/--design/--code)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Port for the agent server (default: {config.TRACE_LLM_AGENT_PORT})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help=f"Client request timeout in seconds (default: {config.TRACEABILITY_PHASE_TIMEOUT})",
    )
    args = parser.parse_args()

    # Server mode if --server flag set; otherwise attempt analysis (with auto-discovery if paths omitted)
    run_server = args.server

    try:
        anyio.run(
            main,
            args.port,
            args.xml,
            args.design,
            args.code,
            run_server,
            args.timeout,
        )
    except KeyboardInterrupt:
        logger.info("Trace LLM Agent stopped by user")
