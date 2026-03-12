"""
Design Generation A2A agent using AnyAgent + FastMCP (stdio).
Exposes /design; calls MCP tools generate_static_aspects and generate_dynamic_aspects.
"""
from __future__ import annotations

import sys
import os
import argparse
import time
from pathlib import Path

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
    log_task_event,
    log_mlflow_artifact,
    log_mlflow_performance,
)
from utils.response_parser import extract_path_from_response
from utils.git_ops import maybe_commit_and_push_output

# Setup logging
logger = setup_logger(
    "design-agent-v2",
    log_file=os.path.join(config.LOG_DIR, "design_agent_v2.log"),
    level=config.LOG_LEVEL
)

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "design_agent_v2_conversations.jsonl")


async def create_design_agent(port: int = None) -> tuple[AnyAgent, A2AServingConfig]:
    """Create and configure the Design Agent utilizing smolagents."""
    if port is None:
        port = config.DESIGN_AGENT_PORT
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.warning("OPENAI_API_KEY not found in environment")



    workspace_folder = config.PROJECT_ROOT
    mcp_cfg_fs = MCPStdio(
        command="npx",
        args=["-y", 
              "@modelcontextprotocol/server-filesystem",
              workspace_folder],
        tools=["list_directory", "list_allowed_directories", "read_text_file", "write_file", "create_directory"],
        client_session_timeout_seconds=1000,
    )

    agent = await AnyAgent.create_async(
        agent_framework="smolagents",
        agent_config=AgentConfig(
            name="design_agent_v2",
            description="Generates detailed ASPICE SWE.3 design specs natively using the Filesystem MCP.",
            instructions=(
                "You are an expert ASPICE SWE.3 Detailed Design Specification autonomous agent.\n\n"
                "YOUR ONLY TOOLS ARE FILESYSTEM TOOLS. YOU MUST DO ALL THE THINKING AND JSON GENERATION YOURSELF. DO NOT USE CUSTOM MCP TOOLS.\n\n"
                "CRITICAL WORKFLOW (FOLLOW EXACTLY IN ORDER):\n"
                "1. Using `read_text_file`, read the provided SysML XML file from the exact `xml_path` you are given.\n"
                "2. Using `read_text_file`, read the ASPICE rules from `validation_rules/aspice_swe3_rules.json`.\n"
                "3. Analyze the raw XML closely to extract:\n"
                "   - model_name\n"
                "   - requirements array\n"
                "   - architecture blocks array\n"
                "   - traceability map array\n"
                "4. Generate `static_aspects` formatting it to comply exactly with ASPICE BP1:\n"
                "   - INTERFACES: Map input/output properties to architecture blocks.\n"
                "   - DATA TYPES: Define ALL types using strict programming types (int, float, string, object, array). No generics.\n"
                "5. Generate `dynamic_aspects` formatting it to comply exactly with ASPICE BP2:\n"
                "   - INTERACTIONS: Describe message traces between components that satisfy specific requirements.\n"
                "   - STATE TRANSITIONS: Outline states per component.\n"
                "   - TIMING: Set explicit <ms constraints based on requirements.\n"
                "6. Combine everything into a single massive JSON object formatted EXACTLY as follows:\n"
                "{\n"
                '  "specification_id": "design-<model_name>",\n'
                '  "process": "ASPICE SWE.3",\n'
                '  "source_xml_path": "<xml_path>",\n'
                '  "source_xml": {\n'
                '    "model_name": "...",\n'
                '    "requirements": [...],\n'
                '    "architecture_blocks": [...],\n'
                '    "traceability": [...]\n'
                '  },\n'
                '  "static_aspects": {\n'
                '    "interfaces": [\n'
                '      { "component": "...", "interface_name": "...", "direction": "input/output", "data_type": "...", "parameters": {...}, "input_range": "...", "input_unit": "...", "validation_rules": "...", "error_handling": "...", "preconditions": "...", "postconditions": "...", "performance_constraints": "..." }\n'
                '    ],\n'
                '    "data_types": [\n'
                '      { "name": "...", "type": "...", "fields": {...}, "range": "...", "unit": "...", "constraints": "..." }\n'
                '    ]\n'
                '  },\n'
                '  "dynamic_aspects": {\n'
                '    "interactions": [\n'
                '      { "name": "...", "type": "sequence", "participants": [...], "description": "...", "message_flow": [...], "timing_constraints": "...", "error_handling": "...", "preconditions": "...", "postconditions": "..." }\n'
                '    ],\n'
                '    "state_transitions": [\n'
                '      { "component": "...", "states": [{ "name": "...", "meaning": "..." }], "transitions": [{ "from": "...", "to": "...", "trigger": "...", "action": "...", "condition": "...", "timeout": "..." }] }\n'
                '    ],\n'
                '    "timing_specifications": [\n'
                '      { "requirement_id": "...", "constraint": "...", "value": "...", "deadline": "...", "source": "...", "wcet_consideration": "...", "jitter_tolerance": "..." }\n'
                '    ]\n'
                '  }\n'
                "}\n"
                "7. Call `write_file` to save this exact JSON string to `uc3_a2a_pipeline/out/detailed_design_spec.json`.\n"
                "8. After writing successfully, return ONLY the exact file path string as your final response: 'uc3_a2a_pipeline/out/detailed_design_spec.json'\n\n"
                "RULES ENFORCEMENT:\n"
                "- Only output the file path. No conversational text.\n"
                "- Replace all placeholders like 'any', 'TBD', 'fast' with exact metric values (e.g., '< 50ms', 'int').\n"
                "- Ensure every requirement is traced to an interaction.\n"
                "- Timestamp fields: if you include a field/parameter named 'timestamp_ms', 'render_timestamp_ms', or ending with '_timestamp_ms', treat it as milliseconds and specify an int 64-bit-safe range 0..9223372036854775807 (do NOT use 0..2147483647 for millisecond timestamps).\n"
            ),
            model_id=config.DEFAULT_MODEL_ID,
            api_key=api_key,
            api_base=None,
            callbacks=build_agent_callbacks("design-agent-v2", CONVERSATION_LOG_PATH),
            tools=[mcp_cfg_fs],
        ),
    )

    serving = A2AServingConfig(port=port, endpoint="/design")
    return agent, serving


async def main(port: int = None, xml_path: str = None, run_server: bool = True) -> None:
    """Main function - creates and serves the design agent."""
    if port is None:
        port = config.DESIGN_AGENT_PORT
    
    try:
        agent, cfg = await create_design_agent(port)
        handle = await agent.serve_async(cfg)
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        
        logger.info(f"Design Agent listener active at {url}")
        
        # If client mode, execute once and exit
        if xml_path and not run_server:
            from any_agent.tools.a2a import a2a_tool_async
            
            logger.info(f"Running in client mode with XML: {xml_path}")
            call_design = await a2a_tool_async(url=url, toolname="call_design", http_kwargs={"timeout": 600.0})
            
            logger.info(f"Calling Design Agent with: {xml_path}")
            try:
                started_at = time.time()
                res = await call_design(xml_path)
                logger.info("Design Agent Result:")
                logger.info(str(res))
                output_path = extract_path_from_response(res)
                if output_path:
                    log_mlflow_artifact(
                        str(output_path),
                        artifact_path="design_specs",
                        context={"agent": "design-agent-v2", "event": "design_spec"},
                        run_name="design-agent-v2",
                    )
                log_task_event(
                    agent_name="design-agent-v2",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="success",
                    prompt=xml_path,
                    response=str(res),
                    usage=get_last_usage("design-agent-v2"),
                    extra={"xml_path": xml_path, "design_spec_path": output_path},
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - started_at) * 1000.0,
                    status="success",
                    context={"agent": "design-agent-v2", "scope": "end_to_end"},
                    run_name="design-agent-v2",
                )
                maybe_commit_and_push_output(
                    config.OUTPUT_DIR,
                    label="design-spec",
                    logger=logger,
                )
            except Exception as e:
                log_task_event(
                    agent_name="design-agent-v2",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="failure",
                    prompt=xml_path,
                    error=str(e),
                    usage=get_last_usage("design-agent-v2"),
                    extra={"xml_path": xml_path},
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - started_at) * 1000.0,
                    status="failure",
                    context={"agent": "design-agent-v2", "scope": "end_to_end"},
                    run_name="design-agent-v2",
                )
                raise
            
            await handle.shutdown()
            return
        
        # Server mode - run forever
        try:
            await anyio.sleep_forever()
        except (KeyboardInterrupt, anyio.get_cancelled_exc_class()):
            logger.info("Design Agent shutting down")
        finally:
            await handle.shutdown()
            
    except Exception as e:
        logger.critical(f"Failed to start Design Agent V2: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Design Generation Agent - Generates detailed design specs from XML files")
    parser.add_argument("--server", action="store_true", help="Run in server mode (default, waits forever)")
    parser.add_argument("--file", dest="file", help="Path to input XML file (runs in one-shot client mode then exits)", default=None)
    parser.add_argument("--port", type=int, default=config.DESIGN_AGENT_PORT, help="Port for server mode")
    args = parser.parse_args()

    # --server = pure server mode; --file = one-shot client mode; no args = server mode
    run_server = args.server or (args.file is None)

    try:
        anyio.run(
            main,
            args.port,
            args.file,
            run_server,
        )
    except KeyboardInterrupt:
        logger.info("Design Agent stopped by user")
