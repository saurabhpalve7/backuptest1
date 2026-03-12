import os
import sys
import asyncio
import argparse
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from any_agent.tools.a2a import a2a_tool_async

# Import shared utilities
from utils.logging_config import setup_logger
from utils import config

# Setup logging
logger = setup_logger(
    "llm-main-orchestrator",
    log_file=os.path.join(config.LOG_DIR, "llm_main_orchestrator.log"),
    level=config.LOG_LEVEL
)


async def main(xml_file: str = None):
    """Main entry point for LLM-Driven Main Orchestrator."""
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OPENAI_API_KEY not found in environment")

        # Create A2A tool connections to orchestrators/agents
        logger.info("Setting up LLM-driven orchestrator...")
        
        design_orchestrator = await a2a_tool_async(
            url=config.DESIGN_ORCHESTRATOR_URL,
            toolname="design_orchestrator",
            http_kwargs={"timeout": config.FULL_PIPELINE_TIMEOUT}
        )
        
        coder_orchestrator = await a2a_tool_async(
            url=config.CODER_ORCHESTRATOR_URL,
            toolname="coder_orchestrator",
            http_kwargs={"timeout": config.FULL_PIPELINE_TIMEOUT}
        )

        testing_orchestrator = await a2a_tool_async(
            url=config.TESTING_ORCHESTRATOR_URL,
            toolname="testing_orchestrator",
            http_kwargs={"timeout": config.FULL_PIPELINE_TIMEOUT}
        )

        trace_llm_agent = await a2a_tool_async(
            url=config.TRACE_LLM_AGENT_URL,
            toolname="trace_llm_agent",
            http_kwargs={"timeout": config.TRACEABILITY_PHASE_TIMEOUT}
        )

        agent = await AnyAgent.create_async(
            agent_framework="tinyagent",
            agent_config=AgentConfig(
                name="llm-main-orchestrator",
                description="LLM-driven orchestrator for the complete ASPICE engineering pipeline",
                instructions=(
                    "You are the Main Orchestrator for an ASPICE SWE.3 engineering pipeline.\\n\\n"

                    "AVAILABLE TOOLS:\\n"
                    "1. design_orchestrator(xml_path) - Orchestrates design generation and ASPICE validation\\n"
                    "   Input: Path to SysML XML file\\n"
                    "   Output: Path to validated_detailed_design.json\\n"
                    "   Internally calls design_agent then validation_agent\\n\\n"

                    "2. coder_orchestrator(prompt) - Generates and validates implementation code\\n"
                    "   Input: Prompt describing what to generate (include design spec path)\\n"
                    "   Output: Code generation + Ruff validation result\\n"
                    "   Internally calls coder (code generation) then coder_validate (Ruff analysis)\\n\\n"

                    "3. testing_orchestrator() - Runs SWE.4 test generation, execution, and reflection loop\\n"
                    "   Input: No arguments (auto-discovers design and code outputs)\\n"
                    "   Output: Writes results.md under tests/run_*/ and returns a summary\\n\\n"

                    "4. trace_llm_agent(json_payload) - Runs LLM traceability analysis across the V-model\\n"
                    "   Input: JSON string with these exact keys:\\n"
                    "     requirements_xml_path  - path to the SysML XML file\\n"
                    "     design_json_path       - path to validated_detailed_design.json\\n"
                    "     code_directory         - path to the directory containing generated Python files\\n"
                    "     output_report_path     - path for comparison HTML report (include timestamp)\\n"
                    "     final_report_path      - path for final ASPICE HTML report (include timestamp)\\n"
                    "     db_path                - path for traceability SQLite database\\n"
                    "   Output: ASPICE SWE.3 traceability reports (HTML) and compliance summary\\n\\n"

                    "WORKFLOW:\\n"
                    "When given an XML file path, execute the full pipeline in order:\\n"
                    "1. Call design_orchestrator with the XML path\\n"
                    "2. Verify it returned a valid validated design path\\n"
                    "3. Call coder_orchestrator with a prompt to generate and validate code from the validated design\\n"
                    "4. Call testing_orchestrator to generate and execute unit tests (writes results.md)\\n"
                    "5. Call trace_llm_agent with a JSON payload containing the XML path, the validated\\n"
                    "   design path returned in step 1, and the code directory from step 3\\n"
                    "   - Use uc3_a2a_pipeline/out/traceability_llm/ as the output directory\\n"
                    "6. Return a comprehensive summary of all pipeline phases\\n\\n"

                    "INTELLIGENT BEHAVIOR:\\n"
                    "- If design_orchestrator fails, report the error clearly and do not proceed\\n"
                    "- If design succeeds but coder_orchestrator fails, report both results\\n"
                    "- If coder_orchestrator fails, report the error clearly and do not proceed\\n"
                    "- Always explain which tools you're calling and why\\n"
                    "- Provide clear summaries of each phase\\n\\n"

                    "ERROR HANDLING:\\n"
                    "- If a tool returns an error, analyze it and decide whether to retry or stop\\n"
                    "- Don't blindly continue if a critical step fails\\n"
                    "- Provide helpful error messages\\n\\n"

                    "FINAL OUTPUT:\\n"
                    "Return a comprehensive summary including:\\n"
                    "- Input XML path\\n"
                    "- Design orchestration result (path to validated design)\\n"
                    "- Code generation result (files created, Ruff validation outcome)\\n"
                    "- Traceability analysis result (paths to HTML reports)\\n"
                    "- Any warnings or issues encountered"
                ),
                model_id=config.DEFAULT_MODEL_ID,
                api_key=api_key,
                tools=[design_orchestrator, coder_orchestrator, testing_orchestrator, trace_llm_agent],
            ),
        )
        
        # If XML file provided, run in client mode
        if xml_file:
            import os as _os
            validated_design_path = _os.path.join(config.OUTPUT_DIR, "validated_detailed_design.json")
            logger.info(f"Running in client mode with file: {xml_file}")
            task_prompt = (
                f"Process the SysML XML file: {xml_file}. Execute the complete ASPICE pipeline:\n"
                f"1. Call design_orchestrator with xml_path='{xml_file}'\n"
                f"2. After design succeeds, call coder_orchestrator with a prompt that includes:\n"
                f"   - The absolute path to the validated design: '{validated_design_path}'\n"
                f"   - The absolute output directory for generated code: '{config.OUTPUT_DIR}'\n"
                f"   Always use these ABSOLUTE paths, never relative paths like 'out/'.\n"
                f"3. After code generation and validation, call testing_orchestrator (no arguments).\n"
                f"4. Finally, call trace_llm_agent with a JSON payload that includes:\n"
                f"   - requirements_xml_path: '{xml_file}'\n"
                f"   - design_json_path: '{validated_design_path}'\n"
                f"   - code_directory: '{config.OUTPUT_DIR}'\n"
                f"   - output_report_path/final_report_path/db_path under uc3_a2a_pipeline/out/traceability_llm/ (use timestamped filenames)."
            )
            result = await agent.run_async(task_prompt)
            final_output = str(result.final_output) if result.final_output else "No output"
            logger.info(f"Pipeline result:\\n{final_output}")
            print("\\n" + "="*80)
            print("PIPELINE RESULT:")
            print("="*80)
            print(final_output)
            print("="*80)
            return
        
        # Otherwise, run in server mode
        cfg = A2AServingConfig(
            port=config.MAIN_ORCHESTRATOR_PORT,
            endpoint="/orchestrate"
        )
        handle = await agent.serve_async(cfg)
        
        logger.info(
            f"LLM Main Orchestrator listening at "
            f"http://localhost:{config.MAIN_ORCHESTRATOR_PORT}/orchestrate"
        )
        
        try:
            await asyncio.Future()  # Run forever
        except asyncio.CancelledError:
            logger.info("Shutting down LLM Main Orchestrator")
        finally:
            await handle.shutdown()
            
    except Exception as e:
        logger.critical(f"Failed to start LLM Main Orchestrator: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="LLM-Driven Main Orchestrator - Full Engineering Pipeline")
    parser.add_argument("--file", help="XML file to process (runs in client mode)")
    args = parser.parse_args()
    
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    
    try:
        asyncio.run(main(xml_file=args.file))
    except KeyboardInterrupt:
        logger.info("LLM Main Orchestrator stopped by user")
