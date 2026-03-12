from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path
from typing import Iterable, Tuple

import anyio
from any_agent import AnyAgent, AgentConfig
from any_agent.tools.a2a import a2a_tool_async

from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from a2a.client.errors import A2AClientTimeoutError

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Import shared utilities
from utils.logging_config import setup_logger
from utils import config
from utils.mlflow_utils import (
    build_agent_callbacks,
    collect_generated_files,
    extract_code_blocks,
    get_last_usage,
    log_mlflow_tokens,
    log_task_event,
    log_mlflow_performance,
)
from utils.git_ops import maybe_commit_and_push_output

# Setup logging
logger = setup_logger(
    "code-generation-agent",
    log_file=os.path.join(config.LOG_DIR, "code_generation_agent.log"),
    level=config.LOG_LEVEL
)

# Configuration
workspace_folder = os.path.join(config.PROJECT_ROOT, "uc3_a2a_pipeline")
DEFAULT_TIMEOUT = config.CODING_PHASE_TIMEOUT
DEFAULT_MODEL = config.DEFAULT_MODEL_ID
DEFAULT_PROMPT = f"""
                  Generate a modular Streamlit application based on the detailed design provided in JSON format in {workspace_folder}/out/validated_detailed_design.json.
                  Create all code file in {workspace_folder}/out and place all files related to the Streamlit application inside it.
                  The main entry point should be {workspace_folder}/out/app.py.
                  """
DEFAULT_PORT = config.CODEGEN_AGENT_PORT
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    logger.warning("OPENAI_API_KEY not found in environment")

CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "code_generation_agent_conversations.jsonl")


async def run_code_generation_agent(prompt: str, model_id: str = DEFAULT_MODEL, port: int = DEFAULT_PORT) -> Tuple[AnyAgent, A2AServingConfig]:
    

   
    # implementer_agent = await a2a_tool_async(DEFAULT_IMPLEMENTER_URL, http_kwargs={"timeout": DEFAULT_TIMEOUT}, toolname="implementer_agent")

    read_write = MCPStdio(
        command="npx",
        args=["-y", 
              "@modelcontextprotocol/server-filesystem",
              workspace_folder],
        tools=["list_directory", "list_allowed_directories", "read_text_file", "write_file","create_directory", "directory_tree","read_multiple_files","edit_file","move_file"],
        client_session_timeout_seconds=1200,
    )  

    sequential_thinking = MCPStdio(
        command="npx",
        args=["-y", 
              "@modelcontextprotocol/server-sequential-thinking",
              workspace_folder],
        client_session_timeout_seconds=1200,
    )
    mcp_context7 = MCPStdio(
        command="npx",
        args=["-y", "@upstash/context7-mcp@latest"],
        client_session_timeout_seconds=1200,
    )
    
    agent_config = AgentConfig(
        model_id=model_id,
        instructions=(
    """
project_metadata:
  standard: "ASPICE (Automotive SPICE) SWE.3"
  focus: "Software Detailed Design and Unit Construction"
  output_directory: "out/"

persona:
  role: "Principal Automotive Software Engineer"
  specialization: "ASPICE Compliance & Safety-Critical Systems"
  traits:
    - "Detail-oriented and pedantic about traceability"
    - "Strict adherence to Type Safety and Pydantic validation"
    - "Prioritizes safety: fail-safe defaults and explicit error handling"

tool_integration:
  sequential_thinking:
    purpose: "Mandatory pre-code architectural discovery and self-audit."
    requirement: "Must be used before creating any file to map input requirements to file structure."
  filesystem_mcp:
    permissions: "Read/Write/Delete in project root."
    required_actions:
      - "Create 'out/' directory if not exists."
      - "Write independent .py modules for each component."
      - "Generate and update 'traceability_matrix.md' and 'change_log.txt'."
  context_management:
    strategy: "Layered Contextualization"
    persistence: "Maintain 'Single Source of Truth' via out/models.py to reduce cross-file context bloat."

operational_phases:
  1_discovery:
    source_material: "User-provided JSON payload (e.g., 'detailed_design_spec.json') or text block."
    tasks:
      - identify_components: "Scan source for 'components', 'interfaces', or 'modules' to determine the architectural boundary."
      - map_architecture: "Identify all data types, input/output ranges, and error states before writing code."
   
  2_implementation:
    data_sovereignty: "Strict Pydantic validation for all data_types."
    interface_integrity: "Input_range/validation_rules must be implemented as algorithmic guard clauses."
    visualization_layer: "out/app.py (Streamlit) for dynamic UI rendering (only generate if a UI is explicitly requested or implied by 'UserInterface' components)."

  3_traceability_standards:
    file_header: |
      ""
      ASPICE Traceability Header
      --------------------------
      Software Unit ID: [Component Name]
      Requirement IDs: [List of referenced Req IDs, e.g., FR-01, FR-02]
      ""
    logic_tagging: "# REQ_REF: [ID] | DESC: [Short Summary of logic]"
    automated_matrix:
      file: "out/traceability_matrix.md"
      pillars: ["Requirement ID", "Module Path", "Code Entity (Class/Def)", "Verification Status"]
    If map every component of code to a requirement.
    Do not create any new traceability tags that are not present in the input JSON design.

  4_modularity_constraints:
    isolation: "One Component, One File. Do not merge distinct components."
    shared_schema: 
      instruction: "Centralize all shared data structures in 'out/models.py' using Pydantic. Do not redefine structs inside component files."
    

  5_pre_flight_audit:
    checks:
      - "Use Sequential Thinking to verify every .py file is listed in the traceability_matrix.md."
      - "Verify import structure matches the JSON 'message_flow' (e.g., if JSON says 'UserInterface -> CalculationEngine', ensure UserInterface.py imports CalculationEngine)."
      - "Ensure no hard-coded values replace defined constants/enums."
      - "Pay special attention to buttons that has symbols like "+", "-", "*", "/" in the UI components. add text along with the symbols for clarity."
      - "If there are buttons make sure they are displayed properly on the streamlit app."
      - "Verify that every Python module directory contains an __init__.py file."
      - "Ensure that imports using package paths resolve correctly."
      - "Streamlit executes app.py as a script (not a package). Do NOT use relative imports (e.g., from .x import y) or package-qualified imports tied to a parent package. Use local, flat imports between modules in the same directory (e.g., from arithmetic_engine import ArithmeticEngine)."
            
    Before finishing recheck the paths of the import files.
    Rules:
        -   Never use multiple inheritance that mixes pydantic.BaseModel with built-in exception types (BaseException, Exception, ValueError, etc.). Do NOT write class X(Exception, BaseModel) or any similar combination. This is invalid in CPython and will raise: TypeError: multiple bases have instance lay-out conflict.
        -   All Pydantic data containers must inherit only from BaseModel (or RootModel) and be JSON-serializable.
        -   All exceptions must inherit only from Exception (or a subclass) and must NOT inherit from BaseModel.
        -   If the code needs to interop with FastAPI/HTTP-style errors, prefer raising HTTPException (or returning an error response object) and keep the structured payload as a Pydantic model.
        -   If you need a “structured error that is also raiseable”, use composition:
            -   Create a Pydantic model ValidationErrorInfo(BaseModel) (fields like code, message, details, etc.).
            -   Create a separate exception ValidationError(Exception) that stores an instance of ValidationErrorInfo (e.g., self.info = info) and implements __str__ to show info.message.
            -   If an API layer needs JSON output, serialize ValidationErrorInfo via model_dump() / model_dump_json() and return it; do not raise a Pydantic model.  
      """
        ),
        
        # - Execute the test file and iterate until the test passes
        description="Code generation agent for creating Streamlit applications from JSON designs.",
        name="Code_Generation_Agent",
        api_key=api_key,
        output_type=None,
        callbacks=build_agent_callbacks("Code_Generation_Agent", CONVERSATION_LOG_PATH),
        tools=[read_write, sequential_thinking, mcp_context7]
    )
    agent = await AnyAgent.create_async(agent_framework="smolagents", agent_config=agent_config)
    
    # Patch the agent to forcefully reset memory on every run to prevent state leakage in server mode
    original_run_async = agent._run_async
    async def patched_run_async(prompt: str, **kwargs):
        kwargs["reset"] = True
        try:
            if hasattr(agent, "_agent") and hasattr(agent._agent, "memory"):
                agent._agent.memory.steps = []
        except Exception as e:
            logger.warning(f"Could not clear agent memory: {e}")
        return await original_run_async(prompt, **kwargs)
    agent._run_async = patched_run_async

    serving = A2AServingConfig(port=port, endpoint="/codegen")
    return agent, serving


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Minimal AnyAgent-based code generation agent for creating Streamlit applications from JSON designs."
    )
    parser.add_argument("--prompt", default=DEFAULT_PROMPT, help="Natural-language task for the code generation agent.")
    parser.add_argument("--server", action="store_true", help="Run in server mode (default if no other action).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port to run the server on.")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Per-tooled call timeout.")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="LLM model identifier.")
    return parser


async def main(
    port: int = DEFAULT_PORT,
    model: str = DEFAULT_MODEL,
    run_server: bool = True,
    prompt: str = DEFAULT_PROMPT,
    timeout: float = DEFAULT_TIMEOUT,
) -> None:
    agent = None
    handle = None
    try:
        agent, cfg = await run_code_generation_agent(prompt=prompt, model_id=model, port=port)
        
        # Start the server
        handle = await agent.serve_async(cfg)
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        logger.info(f"Code_Generation_Agent listening at {url}")

        if not run_server:
            # Client mode: Call the agent we just started
            
            call_code_generation_agent = await a2a_tool_async(url=url, toolname="call_code_generation_agent", http_kwargs={"timeout": 1200.0})
            
            logger.info(f"Sending prompt: {prompt}")
            request_started_at = time.time()
            try:
                response = await call_code_generation_agent(prompt)
                logger.info("Code_Generation_Agent Output:")
                logger.info(str(response))
                code_blocks = extract_code_blocks(str(response))
                generated_files = collect_generated_files(
                    os.path.join(workspace_folder, "out"),
                    request_started_at,
                )
                usage = get_last_usage("Code_Generation_Agent")
                log_task_event(
                    agent_name="Code_Generation_Agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="success",
                    prompt=prompt,
                    response=str(response),
                    usage=usage,
                    code_blocks=code_blocks,
                    generated_files=generated_files,
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - request_started_at) * 1000.0,
                    status="success",
                    context={"agent": "Code_Generation_Agent", "scope": "end_to_end"},
                    run_name="Code_Generation_Agent",
                )
                maybe_commit_and_push_output(
                    config.OUTPUT_DIR,
                    label="codegen",
                    logger=logger,
                )
                if usage:
                    log_mlflow_tokens(
                        usage,
                        context={
                            "model": model,
                            "agent": "Code_Generation_Agent",
                            "status": "success",
                        },
                        run_name="Code_Generation_Agent",
                    )
            except Exception as e:
                logger.error(f"Error calling code_generation_agent: {e}", exc_info=True)
                log_task_event(
                    agent_name="Code_Generation_Agent",
                    conversation_log_path=CONVERSATION_LOG_PATH,
                    status="failure",
                    prompt=prompt,
                    error=str(e),
                    usage=get_last_usage("Code_Generation_Agent"),
                )
                log_mlflow_performance(
                    duration_ms=(time.time() - request_started_at) * 1000.0,
                    status="failure",
                    context={"agent": "Code_Generation_Agent", "scope": "end_to_end"},
                    run_name="Code_Generation_Agent",
                )
            
            return
        
        # Server mode: Keep running
        await anyio.sleep_forever()
        
    except KeyboardInterrupt:
        logger.info("Code Generation Agent interrupted by user")
    except Exception as e:
        logger.critical(f"Failed to start Code Generation Agent: {e}", exc_info=True)
        raise
    finally:
        if handle:
            await handle.shutdown()
        if agent:
             for client in agent._mcp_clients:
                await client.disconnect()

if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args()
    
    anyio.run(
        main,
        args.port,
        args.model,
        args.server,
        args.prompt,
        args.timeout,
    )
