import os
import sys
import asyncio
import json
import copy
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.tools.a2a import a2a_tool_async
from any_agent.serving.a2a.config_a2a import A2AServingConfig

# Import shared utilities
from utils.logging_config import setup_logger
from utils.response_parser import extract_json_from_response, extract_path_from_response
from utils.path_validator import validate_input_path, ensure_output_dir, PathValidationError
from utils import config

# Setup logging
logger = setup_logger(
    "design-orchestrator",
    log_file=os.path.join(config.LOG_DIR, "design_orchestrator.log"),
    level=config.LOG_LEVEL
)


class LocalASPICEValidator:
    """Local ASPICE SWE.3 validator with rule loading."""
    
    def __init__(self):
        self.rules_path = Path(config.VALIDATION_RULES_PATH)
        if self.rules_path.exists():
            try:
                with open(self.rules_path, 'r', encoding='utf-8') as f:
                    self.rules = json.load(f)
                logger.info(f"Loaded validation rules from {self.rules_path}")
            except (json.JSONDecodeError, IOError) as e:
                logger.error(f"Failed to load validation rules: {e}")
                self.rules = {}
        else:
            logger.warning(f"Validation rules file not found at {self.rules_path}")
            self.rules = {}

    def create_validation_prompt(self, design_chunk: dict) -> str:
        """Create validation prompt for a design chunk."""
        return f"""
VALIDATION TASK:
You are an expert ASPICE SWE.3 Validator.
Review the following design specification chunk against these rules:
{json.dumps(self.rules, indent=2)}

DESIGN CHUNK:
{json.dumps(design_chunk, indent=2)}

INSTRUCTIONS:
1. Identify missing or invalid fields (e.g., "TBD", "any").
2. CORRECT them by replacing with valid defaults or specific values.
3. Return ONLY a JSON object with:
   - "validation_report": {{ ... }}
   - "corrected_design_spec": {{ <The corrected chunk content only> }}
"""


async def orchestrate_design_phase(xml_path: str) -> str:
    """
    Orchestrates the full Design Phase.
    
    1. Calls Design Agent to convert XML -> Design JSON
    2. Calls Validation Agent to validate/fix the JSON
    
    Args:
        xml_path: Path to input SysML XML file
        
    Returns:
        Path to the validated design file
        
    Raises:
        PathValidationError: If input path is invalid
        RuntimeError: If design or validation phase fails
    """
    logger.info("=== Starting Design Orchestration ===")
    logger.info(f"Input XML: {xml_path}")
    
    # Validate input path
    try:
        xml_path_obj = validate_input_path(
            xml_path,
            allowed_base_dirs=config.ALLOWED_INPUT_DIRS,
            must_exist=True,
            allowed_extensions=['.xml']
        )
        xml_path = str(xml_path_obj)
    except PathValidationError as e:
        logger.error(f"Invalid input path: {e}")
        raise
    
    # Ensure output directory exists
    ensure_output_dir(config.OUTPUT_DIR)
    
    # Step 1: Design Generation
    logger.info(f"[Step 1] Calling Design Agent at {config.DESIGN_AGENT_URL}")
    design_file_path = None
    
    try:
        call_design = await a2a_tool_async(
            url=config.DESIGN_AGENT_URL,
            toolname="call_design",
            http_kwargs={"timeout": config.DESIGN_PHASE_TIMEOUT}
        )
        
        design_result = await call_design(xml_path)
        logger.debug(f"Design Agent raw response: {design_result}")
        
        # Extract file path from response
        design_file_path = extract_path_from_response(design_result)
        
        if not design_file_path:
            logger.error("Design Agent did not return a file path")
            raise RuntimeError("Design Agent failed to return output file path")
            
        logger.info(f"Design Agent returned path: {design_file_path}")
        
    except Exception as e:
        logger.error(f"Design Agent call failed: {e}", exc_info=True)
        # Try to find the file anyway as fallback
        fallback_path = os.path.join(config.OUTPUT_DIR, "detailed_design_spec.json")
        if os.path.exists(fallback_path):
            logger.warning(f"Using fallback path: {fallback_path}")
            design_file_path = fallback_path
        else:
            raise RuntimeError(f"Design Agent failed and no output file found: {e}") from e

    # Verify path exists
    if not design_file_path or not os.path.exists(design_file_path):
        if design_file_path and os.path.exists(os.path.abspath(design_file_path)):
            design_file_path = os.path.abspath(design_file_path)
        else:
            error_msg = f"Invalid design file path: {design_file_path}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)

    # Step 2: Validation
    logger.info(f"[Step 2] Triggering Validation on {design_file_path}")
    
    try:
        # Call Validator
        logger.info(f"Connecting to Validation Agent at {config.VALIDATION_AGENT_URL}")
        
        try:
            call_validation = await a2a_tool_async(
                url=config.VALIDATION_AGENT_URL,
                toolname="call_validation",
                http_kwargs={"timeout": config.VALIDATION_PHASE_TIMEOUT}
            )
        except Exception as e:
            logger.error(f"Failed to connect to Validation Agent: {e}")
            raise RuntimeError(f"Failed to connect to Validation Agent: {e}") from e
        
        logger.info(f"Sending design file path to Validation Agent: {design_file_path}")
        
        try:
            # Execute validation call by sending JUST the file path
            res = await call_validation(design_file_path)
            logger.debug(f"Validation Agent raw response: {str(res)[:200]}")
            
            # The Validation Agent should now return the path to the validated design
            validated_path = extract_path_from_response(res)
            
            if not validated_path or not os.path.exists(validated_path):
                # Fallback to default output names if extraction failed but files were created
                default_validated = os.path.join(config.OUTPUT_DIR, "validated_detailed_design.json")
                if os.path.exists(default_validated):
                    validated_path = default_validated
                else:
                    logger.error(f"Validation Agent did not return a valid file path: {validated_path}")
                    raise RuntimeError("Validation Agent failed to return validated file path")
                    
            logger.info(f"Saved validated design to: {validated_path}")
            
        except Exception as e:
            logger.error(f"Validation failed: {e}", exc_info=True)
            raise RuntimeError(f"Validation failed: {e}") from e

        logger.info("=== Design Phase Complete ===")
        return validated_path
        
    except Exception as e:
        logger.error(f"Validation phase failed: {e}", exc_info=True)
        raise RuntimeError(f"Validation phase failed: {e}") from e


async def health_check() -> dict:
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "design-orchestrator",
        "version": "1.0.0"
    }


async def main():
    """Main entry point for Design Orchestrator."""
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OPENAI_API_KEY not found in environment")

        agent = await AnyAgent.create_async(
            agent_framework="tinyagent",
            agent_config=AgentConfig(
                name="design-orchestrator",
                description="Orchestrates Design and Validation phases",
                instructions=(
                    "You are the Design Orchestrator.\n"
                    "Your ONLY job is to execute the `orchestrate_design_phase` tool when asked.\n"
                    "Pass the `xml_path` provided by the user to the tool.\n"
                    "Return the validated design file path from the tool result."
                ),
                model_id=config.DEFAULT_MODEL_ID,
                api_key=api_key,
                tools=[orchestrate_design_phase, health_check],
            ),
        )
        
        cfg = A2AServingConfig(
            port=config.DESIGN_ORCHESTRATOR_PORT,
            endpoint="/orchestrate-design"
        )
        handle = await agent.serve_async(cfg)
        
        logger.info(f"Design Orchestrator listening at http://localhost:{config.DESIGN_ORCHESTRATOR_PORT}/orchestrate-design")
        
        try:
            await asyncio.Future()  # Run forever
        except asyncio.CancelledError:
            logger.info("Shutting down Design Orchestrator")
        finally:
            await handle.shutdown()
            
    except Exception as e:
        logger.critical(f"Failed to start Design Orchestrator: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Design Orchestrator stopped by user")
