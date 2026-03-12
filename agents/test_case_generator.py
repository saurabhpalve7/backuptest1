import argparse
import json
import os
import re
from datetime import datetime
import subprocess
import sys

import anyio
import litellm
from any_agent import AnyAgent, AgentConfig
from dotenv import load_dotenv

from utils import config as _cfg
from agents.semantic_mapping_agent import create_semantic_mapping_agent, resolve_methods_for_component, reflect_methods_for_component

DEFAULT_MODEL = _cfg.DEFAULT_MODEL_ID
DEFAULT_TIMEOUT = 300.0

load_dotenv()
litellm.drop_params = True
api_key = os.getenv("OPENAI_API_KEY")
workspace_folder = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def normalize_name(name: str) -> str:
    return re.sub(r"_+", "", name or "").lower()

def find_component_file(out_dir: str, component: str) -> str | None:
    preferred = os.path.join(out_dir, f"{component}.py")
    if os.path.exists(preferred): return preferred
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", component).lower()
    snake_path = os.path.join(out_dir, f"{snake}.py")
    if os.path.exists(snake_path): return snake_path
    target_norm = normalize_name(component) + ".py"
    if not os.path.isdir(out_dir): return None
    for fname in os.listdir(out_dir):
        if fname.endswith('.py') and normalize_name(fname) == target_norm:
            return os.path.join(out_dir, fname)
    return None

def extract_code_from_llm_response(text: str) -> str:
    clean_out = text.strip()
    if clean_out.startswith("```python"): clean_out = clean_out[9:]
    elif clean_out.startswith("```"): clean_out = clean_out[3:]
    if clean_out.endswith("```"): clean_out = clean_out[:-3]
    return clean_out.strip()

def extract_json_from_llm_response(text: str) -> dict | list:
    clean_out = text.strip()
    if clean_out.startswith("```json"): clean_out = clean_out[7:]
    elif clean_out.startswith("```"): clean_out = clean_out[3:]
    if clean_out.endswith("```"): clean_out = clean_out[:-3]
    return json.loads(clean_out.strip())

def _dummy_tool() -> str:
    "A dummy tool to satisfy tinyagent requirements."
    return "ok"

async def create_generator_agent(model_id: str = DEFAULT_MODEL) -> AnyAgent:
    config = AgentConfig(
        model_id=model_id,
        instructions=(
            "You are an ASPICE SWE.4 Software Unit Verification test generator running in a multi-agent testing pipeline.\n"
            "You have two tasks:\n"
            "Task 1: Read a Detailed Design JSON and semantically extract components mapped to requirements with 'verifyBy: UnitTest'.\n"
            "Task 2: Write true black-box pytest unit tests using a design slice and an interface-to-method mapping. You will NOT see the source code.\n"
        ),
        description="Test Case Generator matching ASPICE SWE.4 requirements",
        name="ASPICE_Generator",
        api_key=api_key,
        tools=[_dummy_tool]
    )
    
    # Using tinyagent logic:
    return await AnyAgent.create_async(agent_framework="tinyagent", agent_config=config)

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Generate a suite of pytest files from detailed design JSON (Blackbox)")
    p.add_argument("--file", default=None, help="Path to detailed design JSON file.")
    p.add_argument("--model", default=DEFAULT_MODEL, help="LLM model identifier.")
    return p

def _pick_design_file(cli_file: str | None) -> str:
    if cli_file:
        if not os.path.isfile(cli_file):
            raise FileNotFoundError(f"Detailed design file not found: {cli_file}")
        return cli_file
    base_dir = workspace_folder
    candidates_dir = os.path.join(base_dir, "uc3_a2a_pipeline", "out")
    json_files = []
    if os.path.isdir(candidates_dir):
        for name in os.listdir(candidates_dir):
            if name.lower().endswith(".json"):
                json_files.append(os.path.join(candidates_dir, name))
    if not json_files:
        raise FileNotFoundError(f"No .json files found in {candidates_dir}. Please provide --file manually.")
    design_files = [f for f in json_files if "design" in os.path.basename(f).lower()]
    if design_files: json_files = design_files
    json_files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
    return json_files[0]

async def main(file: str | None = None, model: str = DEFAULT_MODEL) -> None:
    agent = await create_generator_agent(model_id=model)
    semantic_mapping_agent = await create_semantic_mapping_agent(model_id=model)
    design_file = _pick_design_file(file)
    with open(design_file, "r", encoding="utf-8") as f:
        json_text = f.read()

    tests_root = os.path.join(workspace_folder, "tests")
    os.makedirs(tests_root, exist_ok=True)
    
    # Phase 6: Feedback Loop Check
    cycle = os.environ.get("PIPELINE_CYCLE", "")
    feedback_file = None
    latest_run_dir = None
    
    # Do NOT check for feedback on Cycle 1 (fresh generation)
    if cycle != "1":
        # Find the latest test directory to see if tester.py left us a feedback file
        candidates = []
        if os.path.exists(tests_root):
            for root, dirs, _ in os.walk(tests_root):
                if os.path.basename(root).startswith("run_"):
                    if any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(root)):
                        candidates.append((os.path.getmtime(root), root))
        if candidates:
            latest_run_dir = sorted(candidates, key=lambda x: x[0], reverse=True)[0][1]

        feedback_file = os.path.join(latest_run_dir, "test_feedback.json") if latest_run_dir else None
    
    if feedback_file and os.path.exists(feedback_file):
        print(f"\n[Generator] Detected Feedback File: {feedback_file}")
        print("[Generator] Entering REFLECTION MODE...")
        
        with open(feedback_file, "r") as f:
            component_errors = json.load(f)
            
        for comp_name, errors in component_errors.items():
            payload_path = os.path.join(latest_run_dir, ".payloads", f"{comp_name}.json")
            if not os.path.exists(payload_path):
                # case insensitive match
                for pf in os.listdir(os.path.join(latest_run_dir, ".payloads")):
                    if pf.lower() == f"{comp_name}.json": payload_path = os.path.join(latest_run_dir, ".payloads", pf)
            
            if not os.path.exists(payload_path):
                print(f"[WARNING] Could not find payload for {comp_name} during reflection.")
                continue
                
            with open(payload_path, "r") as f:
                enriched_payload = json.load(f)
                
            print(f"Fetching *new* Enriched Payload from Semantic Mapping Agent for {comp_name}...")
            source_dir = os.path.join(workspace_folder, "uc3_a2a_pipeline", "out")
            enriched_payload = await reflect_methods_for_component(
                semantic_mapping_agent,
                comp_name,
                design_file,
                source_dir,
                enriched_payload,
                errors
            )
            
            # Save the fixed payload overwriting the old one
            with open(payload_path, "w", encoding="utf-8") as f:
                json.dump(enriched_payload, f, indent=2)
                
            print(f"Reflecting on test file for {comp_name}...")
            reflection_prompt = (
                "Task: Self-Correction of User Tests.\n"
                f"The previously generated test file for '{comp_name}' crashed because of invalid test implementation (Test Errors).\n"
                "Here are the exact tracebacks for the tests you wrote incorrectly:\n"
                f"{json.dumps(errors, indent=2)}\n\n"
                "You are acting as a TRUE BLACK-BOX TESTER. You only know the provided 'Enriched Payload'.\n"
                "Fix ONLY the tests that crashed with these specific implementation errors. Pay very close attention to Pydantic ValidationErrors for lengths/sizes.\n"
                "If a test exposed a real source bug, leave its assertions exactly as is.\n"
                "- CRITICAL RULE ON INSTANTIATING MODELS: You are testing a system heavily reliant on Pydantic and Data Classes. You MUST ALWAYS instantiate models using explicit keyword arguments based on the `models_required` schemas. NEVER use positional arguments! (e.g. REQUIRED: `MyDto(field_name=\"value\", count=5)` FORBIDDEN: `MyDto(\"value\", 5)`).\n"
                "- CRITICAL RULE ON IMPORTS: If a method in `signatures` has a `self` parameter, it belongs to a class! DO NOT try to import it as a standalone function (e.g. `from module import my_method`). You MUST import the component class, instantiate it, and call it on the instance.\n"
                "- DO NOT IMPORT other classes (like `ErrorHandler` or `InputHandler`) from the component's module unless they are the component being tested. Only import the component class itself.\n"
                "- DO NOT DEFINE ANY PYDANTIC MODELS YOURSELF. All required interface models and Enums referenced in the interfaces are ALREADY defined in `models.py`. YOU MUST import them (e.g., `from models import MyDto, MyEnum`).\n"
                "Return the FULL, corrected pytest Python file. Output ONLY raw python code.\n\n"
                f"--- ENRICHED PAYLOAD (Original Black-Box Context) ---\n{json.dumps(enriched_payload, indent=2)}\n"
            )
            
            trace2 = await agent.run_async(reflection_prompt)
            test_code = extract_code_from_llm_response(getattr(trace2, "final_output", ""))
            
            if test_code:
                tgt_filename = f"test_{comp_name.replace(' ', '').lower()}.py"
                tgt_path = os.path.join(latest_run_dir, tgt_filename)
                with open(tgt_path, "w", encoding="utf-8") as f:
                    f.write(test_code)
                print(f"[Generator] Overwrote {tgt_path} with reflected fixes.")
                
        print("\n[Generator] Reflection Complete. Handing back to Tester...")
        return # Exit the script here so the orchestrator takes over


    # --- NORMAL GENERATION MODE ---
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir_abs = os.path.join(tests_root, f"run_{ts}")
    os.makedirs(run_dir_abs, exist_ok=True)

    print(f"Selected design file: {design_file}")

    # Phase 1: Semantic Extraction
    extraction_prompt = (
        "Task 1: Component Extraction.\n"
        "Read the following Detailed Design JSON.\n"
        "Identify all components that are linked to requirements with the property \"verifyBy\": \"UnitTest\".\n"
        "Output ONLY a raw JSON array of strings containing the exact component names. Do not use markdown tags.\n"
        "Example:\n"
        "[\"ComponentA\", \"ComponentB\"]\n\n"
        f"--- DETAILED DESIGN JSON ---\n{json_text}\n"
    )

    print("\nExtracting components with verifyBy: UnitTest via LLM...")
    trace1 = await agent.run_async(extraction_prompt)
    out_text = getattr(trace1, "final_output", "[]")
    try:
        extracted_components = extract_json_from_llm_response(out_text)
    except Exception as e:
        print(f"Fatal: Failed to parse extraction JSON from LLM: {str(e)}\nRaw output was:\n{out_text}")
        return

    out_dir = os.path.join(workspace_folder, "uc3_a2a_pipeline", "out")

    # Phase 2 & 3: Method Mapping (via AST Agent) & Test Generation
    for comp_name in extracted_components:
        if not isinstance(comp_name, str):
            if isinstance(comp_name, dict) and "component" in comp_name:
                comp_name = comp_name["component"]
            else:
                continue
        if not comp_name: continue

        # Phase 2: Call Semantic Mapping Agent (Isolated code and design sight)
        print(f"\nBuilding Enriched Payload for {comp_name} via Semantic Mapping Agent...")
        enriched_payload = await resolve_methods_for_component(semantic_mapping_agent, comp_name, design_file, out_dir)

        if not enriched_payload:
            print(f"[SKIP] Failed to build Enriched Payload for '{comp_name}'")
            continue

        # Phase 3: Generate Tests (Black Box sight)
        print(f"Generating test file for {comp_name}...")
        generation_prompt = (
            "Task 2: Pytest generation.\n"
            f"Write a comprehensive pytest unit test file for the component '{comp_name}'.\n"
            "You are acting as a TRUE BLACK-BOX TESTER. You have NOT been shown the python source code. You only know the provided 'Enriched Payload'.\n"
            "Guidelines according to ASPICE SWE.4 Base Practices:\n"
            "- BP1 (Specify Measures): Provide clear entry/exit criteria and concrete assertions on values/types and postconditions.\n"
            "- BP2 (Select Measures): Include both positive (happy path) and negative (invalid input/error handling) tests for each covered requirement.\n"
            "- BP3/BP4 (Traceability): Tag EVERY test with its requirement using EXACTLY: @pytest.mark.requirement(\"<ID>\"). Do not invent other decorators.\n"
            "- BP5 (Summarize): Assertions must verify `contract.postconditions` and `contract.error_handling`.\n"
            "Further Rules:\n"
            "- CRITICAL RULE ON PROPERTIES: If a method in `signatures` has `\"is_property\": true`, you MUST access it as a Python attribute WITHOUT parenthesis! (e.g. `obj.my_property` NOT `obj.my_property()`). This is the most common reason tests fail.\n"
            "- CRITICAL RULE ON INSTANTIATING MODELS: You are testing a system heavily reliant on Pydantic and Data Classes. You MUST ALWAYS instantiate models using explicit keyword arguments based on the `models_required` schemas. NEVER use positional arguments! (e.g. REQUIRED: `MyDto(field_name=\"value\", count=5)` FORBIDDEN: `MyDto(\"value\", 5)`).\n"
            "- CRITICAL RULE ON IMPORTS: If a method in `signatures` has a `self` parameter, it belongs to a class! DO NOT try to import it as a standalone function. You MUST import the component class, instantiate it, and call it on the instance.\n"
            "- DO NOT IMPORT other classes from the component's module unless they are the component being tested. Only import the component class itself.\n"
            "- The payload explicitly lists the `methods_to_test` and their exact `signatures`. ONLY call these methods.\n"
            "- DO NOT DEFINE ANY PYDANTIC MODELS YOURSELF. All required interface models and Enums referenced in the interfaces are ALREADY defined in `models.py`. YOU MUST import them (e.g., `from models import MyDto, MyEnum`).\n"
            "- When writing negative tests (invalid lengths, ranges, or Enums), remember Pydantic raises `pydantic.ValidationError` upon instantiation! You MUST use `with pytest.raises(Exception):` (or Catch ValueError/ValidationError) around the DTO creation or method call to pass negative tests.\n"
            "- If the signature says a method returns `Optional[...]` (like `Optional[MyDto]`), it means it legitimately returns `None` in many cases. DO NOT blanket assert `is not None` without consideration. Provide conditional assertions or invoke the finalize method explicitly.\n"
            "- Import the component normally based on its name without pathing (e.g., `from my_component import MyComponent`).\n"
            "- Output ONLY the raw Python code. Do not output markdown decorators (e.g. no ` ```python `).\n\n"
            f"--- ENRICHED PAYLOAD ---\n{json.dumps(enriched_payload, indent=2)}\n"
        )

        trace2 = await agent.run_async(generation_prompt)
        test_code = extract_code_from_llm_response(getattr(trace2, "final_output", ""))

        if not test_code:
            print(f"[WARNING] Generated empty test code for {comp_name}")
            continue

        tgt_filename = f"test_{comp_name.replace(' ', '').lower()}.py"
        tgt_path = os.path.join(run_dir_abs, tgt_filename)
        with open(tgt_path, "w", encoding="utf-8") as f:
            f.write(test_code)
        
        # Phase 6: Save Enriched Payload for the Tester Agent (Strict Black-Box Isolation)
        payloads_dir = os.path.join(run_dir_abs, ".payloads")
        os.makedirs(payloads_dir, exist_ok=True)
        payload_path = os.path.join(payloads_dir, f"{comp_name}.json")
        with open(payload_path, "w", encoding="utf-8") as f:
            json.dump(enriched_payload, f, indent=2)
            
        print(f"Saved {tgt_path} and payload.")

    print("\nTest Generation Complete. Automatically executing Tester Agent...")
    tester_script = os.path.join(workspace_folder, "agents", "tester.py")
    subprocess.run([sys.executable, tester_script])

if __name__ == "__main__":
    args = build_parser().parse_args()
    anyio.run(main, args.file, args.model)