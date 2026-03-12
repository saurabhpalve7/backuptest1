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
    "design-agent",
    log_file=os.path.join(config.LOG_DIR, "design_agent.log"),
    level=config.LOG_LEVEL
)

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "design_agent_conversations.jsonl")


async def create_design_agent(port: int = None) -> tuple[AnyAgent, A2AServingConfig]:
    """Create and configure the Design Agent."""
    if port is None:
        port = config.DESIGN_AGENT_PORT
    
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        logger.warning("OPENAI_API_KEY not found in environment")

    # Configure MCP stdio server (shared tools)
    package_root = Path(__file__).resolve().parents[1]
    server_script = package_root / "mcp_server" / "combined_tools.py"

    if not server_script.exists():
        logger.error(f"MCP server script not found at {server_script}")
        raise FileNotFoundError(f"MCP server script not found: {server_script}")

    mcp_cfg_custom = MCPStdio(
        command=sys.executable,
        args=[str(server_script)],
        tools=[
            "generate_static_aspects", 
            "generate_dynamic_aspects",
        ],
        client_session_timeout_seconds=1000,
    )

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
        agent_framework="tinyagent",
        agent_config=AgentConfig(
            name="design-agent",
            description="Generates detailed design specs from SysML XML via MCP tools",
            instructions=(
                "You are an autonomous design specification agent. When given a path to an XML file, "
                "you MUST use your filesystem tools to read the file, process it with your architecture tools, "
                "and save the outcome.\n\n"
                "CRITICAL WORKFLOW - FOLLOW EXACTLY:\n"
                "1. Read the XML file by calling `read_text_file` with the provided `xml_path`.\n"
                "   - Extract the raw XML string from the response.\n"
                "2. Call `generate_static_aspects(xml_content=<raw xml string>)` to get the static aspects data.\n"
                "   - Extract the 'static_aspects' dictionary from the JSON response.\n"
                "3. Call `generate_dynamic_aspects(xml_content=<raw xml string>)` to get the dynamic aspects data.\n"
                "   - Extract the 'dynamic_aspects' dictionary from the JSON response.\n"
                "4. Analyze the raw XML string directly to extract the 'model_name', 'requirements' array, 'architecture' blocks array, and 'traceability' map array.\n"
                "   - Format this extracted data into a dictionary called 'source_xml'.\n"
                "5. Combine everything into a final Python dictionary object:\n"
                "   Example: `final_spec = {'specification_id': 'design-123', 'process': 'ASPICE SWE.3', 'source_xml_path': xml_path, 'source_xml': <extracted source xml>, 'static_aspects': <extracted static aspects>, 'dynamic_aspects': <extracted dynamic aspects>}`\n"
                "6. Convert that dictionary into a formatted JSON string.\n"
                
                f"7. Call `write_file` to save the JSON string to '{os.path.join(config.OUTPUT_DIR, 'detailed_design_spec.json')}'.\n"
                "   - If the directory does not exist, use `create_directory` first.\n"
                "8. After saving, return ONLY this simple message as a string:\n"
                f'   "{os.path.join(config.OUTPUT_DIR, "detailed_design_spec.json")}"\n\n'
                "CRITICAL: Do not summarize the design. Only return the file path after writing it successfully."
            ),
            model_id=config.DEFAULT_MODEL_ID,
            api_key=api_key,
            api_base=None,
            callbacks=build_agent_callbacks("design-agent", CONVERSATION_LOG_PATH),
            tools=[mcp_cfg_custom, mcp_cfg_fs],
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
        
        logger.info(f"Design Agent listening at {url}")
        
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
                        context={"agent": "design-agent", "event": "design_spec"},
                        run_name="design-agent",
                    )
                log_task_event(
                    agent_name="design-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="success",
                    prompt=xml_path,
                    response=str(res),
                    usage=get_last_usage("design-agent"),
                    extra={"xml_path": xml_path, "design_spec_path": output_path},
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - started_at) * 1000.0,
                    status="success",
                    context={"agent": "design-agent", "scope": "end_to_end"},
                    run_name="design-agent",
                )
                maybe_commit_and_push_output(
                    config.OUTPUT_DIR,
                    label="design-spec",
                    logger=logger,
                )
            except Exception as e:
                log_task_event(
                    agent_name="design-agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="failure",
                    prompt=xml_path,
                    error=str(e),
                    usage=get_last_usage("design-agent"),
                    extra={"xml_path": xml_path},
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - started_at) * 1000.0,
                    status="failure",
                    context={"agent": "design-agent", "scope": "end_to_end"},
                    run_name="design-agent",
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
        logger.critical(f"Failed to start Design Agent: {e}", exc_info=True)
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
