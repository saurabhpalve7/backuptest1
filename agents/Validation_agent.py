"""
ASPICE Validation A2A agent using AnyAgent + LLM-based rule checking.
Exposes /validate; checks design specs against ASPICE SWE.3 compliance rules.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import anyio

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig

# Import shared utilities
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
    "validation-agent",
    log_file=os.path.join(config.LOG_DIR, "validation_agent.log"),
    level=config.LOG_LEVEL
)

DEFAULT_VALIDATION_PORT = config.VALIDATION_AGENT_PORT

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "validation_agent_conversations.jsonl")



def _print_validation_summary(report: dict[str, Any]) -> None:
    """Print a short, human-readable summary of the validation report."""
    print("\n Validation Report Summary:")
    overall = report.get("overall_compliance_score")
    if overall is not None:
        print(f"  Overall Compliance Score: {overall}")
    base_practices = report.get("base_practices")
    if isinstance(base_practices, dict):
        print("  Base Practices:")
        for key, entry in base_practices.items():
            if isinstance(entry, dict):
                status = entry.get("status", "N/A")
                score = entry.get("score", "N/A")
                print(f"    - {key}: status={status}, score={score}")
    generic_practices = report.get("generic_practices")
    if isinstance(generic_practices, dict):
        print("  Generic Practices:")
        for key, entry in generic_practices.items():
            if isinstance(entry, dict):
                status = entry.get("status", "N/A")
                score = entry.get("score", "N/A")
                print(f"    - {key}: status={status}, score={score}")
    critical = report.get("critical_issues")
    if isinstance(critical, list) and critical:
        print("  Critical Issues:")
        for issue in critical:
            if isinstance(issue, dict):
                desc = issue.get("description", "")
                severity = issue.get("severity", "")
                print(f"    - [{severity}] {desc}")


def _save_validation_report(validation_report: dict[str, Any], output_dir: str = "uc3_a2a_pipeline/out") -> dict[str, Any]:
    """Save validation report to JSON file with proper error handling."""
    try:
        from pathlib import Path
        import json
        from datetime import datetime
        
        # Create output directory if it doesn't exist
        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"aspice_validation_report_{timestamp}.json"
        file_path = output_path / filename
        
        # Add metadata to the report
        enhanced_report = {
            "validation_metadata": {
                "generated_at": datetime.now().isoformat(),
                "agent": "aspice-validation-agent",
                "version": "1.0",
                "file_path": str(file_path)
            },
            "validation_report": validation_report
        }
        
        # Save the validation report
        file_path.write_text(json.dumps(enhanced_report, indent=2, ensure_ascii=False), encoding="utf-8")
        
        # Get file info
        file_size = file_path.stat().st_size
        
        return {
            "status": "success",
            "file_path": str(file_path),
            "file_name": filename,
            "file_size_bytes": file_size,
            "message": f"Validation report saved successfully to {file_path}"
        }
        
    except Exception as exc:
        return {
            "status": "error",
            "file_path": str(file_path) if 'file_path' in locals() else output_dir,
            "error": str(exc),
            "message": f"Failed to save validation report: {exc}"
        }

async def create_validation_agent(port: int = DEFAULT_VALIDATION_PORT) -> tuple[AnyAgent, A2AServingConfig]:
    # Get API key from environment
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.warning("OPENAI_API_KEY not found in environment. Using default configuration.")
        api_key = None
    else:
        logger.info(f"Using OpenAI API key")

    # Configure filesystem MCP so the agent can read/write files directly
    workspace_folder = os.path.join(config.PROJECT_ROOT, "uc3_a2a_pipeline", "out")
    os.makedirs(workspace_folder, exist_ok=True)
    
    filesystem_mcp = MCPStdio(
        command="npx",
        args=["-y", 
              "@modelcontextprotocol/server-filesystem",
              config.PROJECT_ROOT],
        tools=["read_text_file", "write_file", "list_directory"],
        client_session_timeout_seconds=1200,
    )

    # Create the agent with Filesystem MCP tools
    agent = await AnyAgent.create_async(
        agent_framework="smolagents",
        agent_config=AgentConfig(
            name="aspice_validation_agent",  # Must be valid Python identifier (no hyphens)
            description="Validates detailed design specifications against ASPICE SWE.3 compliance rules using LLM analysis",
            instructions=(
                "You are an ASPICE SWE.3 compliance validator and corrector. When given a path to a design specification file, "
                "you must:\n"
                "1. Load and read the design specification from the provided file path.\n"
                "2. Check it against ASPICE SWE.3 rules from the validation_rules/aspice_swe3_rules.json file\n"
                "3. AUTOMATICALLY FIX any parts that do not follow the rules\n"
                "4. KEEP ALL CORRECT CONTENT exactly as it is (do not modify correct parts)\n"
                "5. Save a 'validation_report.json' and a 'validated_detailed_design.json' to 'uc3_a2a_pipeline/out/' folder with your findings.\n"
                "6. Return ONLY the string path to the validated design file: 'uc3_a2a_pipeline/out/validated_detailed_design.json'\n\n"
                "CRITICAL WORKFLOW:\n"
                "1. Read the JSON file at the provided path.\n"
                "2. FIRST: Calculate compliance score BEFORE corrections:\n"
                "   - Analyze the original design spec against ASPICE rules\n"
                "   - Calculate initial compliance scores for BP1, BP2, and overall\n"
                "   - Document all issues found (before_correction_issues)\n"
                "3. Systematically check the design spec against each rule:\n"
                "   - BP1: All interfaces must have input/output types, ranges, units, consistent naming\n"
                "   - BP2: All interactions, state transitions, timing specs must be present\n"
                "   - Generic Practices: Check all GP requirements\n"
                "   - Traceability: All requirements traced, interfaces consistent, states consistent\n"
                "4. For each violation found:\n"
                "   - Fix it immediately to comply with the rule\n"
                "   - Document what was corrected\n"
                "   - Include the fix in the corrected_design_spec\n"
                "5. FINALLY: Calculate compliance score AFTER corrections:\n"
                "   - Re-evaluate the corrected spec\n"
                "   - Provide 'final_compliance_scores' which MUST be higher or equal to initial\n"
                "6. Write 'uc3_a2a_pipeline/out/validation_report.json' with your report findings.\n"
                "7. Write 'uc3_a2a_pipeline/out/validated_detailed_design.json' with the corrected design spec.\n"
                "8. NOTE: You may receive a PARTIAL design (e.g., only 'static_aspects'). Validate only what is provided.\n"
                "9. Do NOT complain about missing sections if they were not provided in the input.\n\n"
                "CRITICAL RULES:\n"
                "- YOU HAVE THE FILESYSTEM MCP TOOL. You MUST use it to read the input JSON and save the output JSON files!\n"
                "- Use `read_text_file` to read the input design spec.\n"
                "- Use `write_file` to save the output reports.\n"
                "- Replace invalid placeholders like 'TBD', 'any', 'none', 'fast' with '[VALIDATED_DEFAULT]' or specific standard values.\n"
                "- Example: Change 'timing: fast' to 'timing: < 50ms (Standard)'.\n"
                "- Example: Change 'range: any' to 'range: defined_type_range'.\n"
                "- CRITICAL: You MUST preserve ALL original content unchanged unless it violates a rule. DO NOT TRUNCATE the output JSON.\n"
                "- CRITICAL: You MUST output all top-level keys in the corrected design spec, including `source_xml`, `static_aspects`, and `dynamic_aspects` if they were present in the input. NEVER omit sections to save space.\n\n"
                "OUTPUT FORMAT:\n"
                "Return ONLY a single valid file path string pointing to 'uc3_a2a_pipeline/out/validated_detailed_design.json'.\n"
                "Do NOT include JSON arrays, markdown, or any other explanations."

            ),
            model_id=config.DEFAULT_MODEL_ID,
            api_key=api_key,
            api_base=None,
            tools=[filesystem_mcp],
            callbacks=build_agent_callbacks("aspice-validation-agent", CONVERSATION_LOG_PATH),
        ),
    )

    serving = A2AServingConfig(port=port, endpoint="/validate")
    return agent, serving


async def main(design_spec_path: str | None = None, port: int = DEFAULT_VALIDATION_PORT,
               run_server: bool = True, client_timeout: float = 60.0) -> None:
    agent = None
    handle = None
    try:
        agent, _ = await create_validation_agent(port=port)
        cfg = A2AServingConfig(port=port, endpoint="/validate")
        handle = await agent.serve_async(cfg)
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        logger.info(f"ASPICE Validation agent listening at {url}")

        if design_spec_path and not run_server:
            from any_agent.tools.a2a import a2a_tool_async

            started_at = time.time()
            call_validation = await a2a_tool_async(url=url, toolname="call_validation", http_kwargs={"timeout": client_timeout})
            
            logger.info(f"Sending design spec path to validation agent: {design_spec_path}")
            try:
                # Call agent passing just the path
                res = await call_validation(design_spec_path)
                logger.info(f"Validation Agent raw response: {str(res)[:500]}")
                
                # Optionally parse response to get paths if we need them
                from utils.response_parser import extract_path_from_response
                validated_path = extract_path_from_response(res)
                if validated_path:
                    logger.info(f"Validated design available at: {validated_path}")
                    
                log_task_event(
                    agent_name="aspice-validation-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="success",
                    prompt=design_spec_path,
                    response=str(res),
                    usage=get_last_usage("aspice-validation-agent"),
                    extra={
                        "validated_design_path": str(validated_path),
                    },
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - started_at) * 1000.0,
                    status="success",
                    context={"agent": "aspice-validation-agent", "scope": "end_to_end"},
                    run_name="aspice-validation-agent",
                )
                        
            except Exception as e:
                logger.error(f"Failed validation call: {e}")
                log_task_event(
                    agent_name="aspice-validation-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="failure",
                    prompt=design_spec_path,
                    error=str(e),
                    usage=get_last_usage("aspice-validation-agent"),
                    extra={},
                )
                    
            maybe_commit_and_push_output(
                config.OUTPUT_DIR,
                label="validation",
                logger=logger,
            )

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
    import argparse

    p = argparse.ArgumentParser(description="Run ASPICE Validation A2A agent")
    p.add_argument("--server", action="store_true", help="Run in server mode (default, waits forever)")
    p.add_argument("--file", dest="file", help="Path to design spec JSON (runs in one-shot client mode then exits)", default=None)
    p.add_argument("--port", type=int, default=DEFAULT_VALIDATION_PORT)
    p.add_argument("--timeout", type=float, default=600.0, help="Validation call timeout in seconds")
    args = p.parse_args()

    # --server = pure server mode; --file = one-shot client mode; no args = server mode
    run_server = args.server or (args.file is None)

    try:
        anyio.run(
            main,
            args.file,
            args.port,
            run_server,
            args.timeout,
        )
    except KeyboardInterrupt:
        pass
