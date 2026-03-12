"""
MCP Server for Orchestration Tools.
Exposes the heavy-lifting pipeline logic as tools for the Orchestrator Agents.
"""
from typing import Any
import asyncio
import os
import json
import sys
import copy
import ast
import re
from pathlib import Path
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from any_agent.tools.a2a import a2a_tool_async

# Setup
load_dotenv()
mcp = FastMCP("OrchestratorTools")

# Config
DESIGN_AGENT_URL = os.getenv("DESIGN_AGENT_URL", "http://localhost:7101/design")
VALIDATION_AGENT_URL = os.getenv("VALIDATION_AGENT_URL", "http://localhost:7103/validate")

def log_debug(msg):
    with open("orchestrator_debug.log", "a", encoding="utf-8") as f:
        f.write(msg + "\n")

log_debug("Orchestrator Tool Server Script Loaded")



# Logic Helpers
def _extract_validation_response(res) -> dict | None:
    """Recursively extract JSON dict response from agent result."""
    if isinstance(res, str):
        cleaned_res = res.strip()
        if "```" in cleaned_res:
            cleaned_res = re.sub(r'```[a-zA-Z]*\n', '', cleaned_res)
            cleaned_res = re.sub(r'\n```', '', cleaned_res)
            cleaned_res = cleaned_res.strip()
        try:
            parsed = json.loads(cleaned_res)
            if isinstance(parsed, (dict, list, set)):
                return _extract_validation_response(parsed)
        except:
            pass
        try:
            parsed = ast.literal_eval(cleaned_res)
            if isinstance(parsed, (dict, list, set, tuple)):
                return _extract_validation_response(parsed)
        except:
            pass
        return None

    if isinstance(res, dict):
        if "validation_report" in res or "corrected_design_spec" in res:
            return res
        for key in ["message", "result", "data"]:
            if key in res:
                found = _extract_validation_response(res[key])
                if found: return found
    if isinstance(res, (list, set, tuple)):
        if len(res) > 0:
            return _extract_validation_response(list(res)[0])
    return None

class LocalASPICEValidator:
    def __init__(self):
        # Path resolution logic
        self.rules_path = Path(__file__).resolve().parents[1] / "validation_rules" / "aspice_swe3_rules.json"
        
        # Fallback if running from different cwd
        if not self.rules_path.exists():
             self.rules_path = Path("validation_rules/aspice_swe3_rules.json")

        if self.rules_path.exists():
            with open(self.rules_path, 'r', encoding='utf-8') as f:
                self.rules = json.load(f)
        else:
            print(f"WARNING: Rules file not found at {self.rules_path}")
            self.rules = {}

    def create_validation_prompt(self, design_chunk: dict) -> str:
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

@mcp.tool()
async def orchestrate_design_phase(xml_path: str) -> dict[str, Any]:
    """
    Orchestrates the full Design Phase.
    1. Calls Design Agent (localhost:7101) to convert XML -> Design JSON.
    2. Calls Validation Agent (localhost:7103) to validate/fix the JSON.
    Returns: {"status": "success", "file_path": "path/to/validated_detailed_design.json"}
    """
    log_debug(f"--- Starting Design Orchestration Tool ---")
    log_debug(f"Input XML: {xml_path}")
    
    # Step 1: Design Generation
    # Step 1: Design Generation
    log_debug(f"\n[Step 1] Calling Design Agent at {DESIGN_AGENT_URL}...")
    design_file_path = None
    
    try:
        call_design = await a2a_tool_async(url=DESIGN_AGENT_URL, toolname="call_design", http_kwargs={"timeout": 5.0})
        # Explicitly enforce timeout here because a2a might not yield
        response = await asyncio.wait_for(call_design(xml_path), timeout=5.0)
        
        def extract_path(res):
            if isinstance(res, str):
                try:
                    parsed = json.loads(res)
                    if isinstance(parsed, (dict, list)): return extract_path(parsed)
                except: pass
                clean = res.strip().strip('"').strip("'")
                if os.path.exists(clean) or "uc3_a2a_pipeline" in clean:
                    return clean
                return res
            if isinstance(res, dict):
                if "result" in res: return extract_path(res["result"])
                if "message" in res: return extract_path(res["message"])
                return str(res)
            return str(res)

        design_file_path = extract_path(response)
        if isinstance(design_file_path, str):
            design_file_path = design_file_path.strip().strip('"').strip("'")
            
        log_debug(f"SUCCESS: Design Agent returned path: {design_file_path}")
        
    except Exception as e:
        log_debug(f"WARNING: Design Agent call raised exception: {e}")
        # Fallback: Check if file was created anyway
        potential_path = Path("uc3_a2a_pipeline/out/detailed_design_spec.json")
        if potential_path.exists():
             log_debug(f"FALLBACK: Found potential output file at {potential_path}. Proceeding.")
             design_file_path = str(potential_path)
        else:
             log_debug(f"ERROR: Design Agent failed and no output file found.")
             return {"status": "error", "message": f"Design Agent call failed and no file created: {e}"}

    # Verify we have a path
    if not design_file_path or not os.path.exists(design_file_path):
         # Try absolute path resolution if relative failed
         if design_file_path and os.path.exists(os.path.abspath(design_file_path)):
             design_file_path = os.path.abspath(design_file_path)
         else:
             return {"status": "error", "message": f"Could not determine valid design file path. Got: {design_file_path}"}

    # Step 2: Validation
    log_debug(f"\n[Step 2] Triggering Validation on {design_file_path}...")
    try:
        validator = LocalASPICEValidator()
        
        # Check if file exists
        if not os.path.exists(design_file_path):
             return {"status": "error", "message": f"Design file not found at {design_file_path}"}
             
        with open(design_file_path, 'r', encoding='utf-8') as f:
            design_spec = json.load(f)

        corrected_full_spec = copy.deepcopy(design_spec)
        full_consolidation_report = {}
        
        call_validation = await a2a_tool_async(url=VALIDATION_AGENT_URL, toolname="call_validation", http_kwargs={"timeout": 600.0})
        
        for section in ["static_aspects", "dynamic_aspects"]:
            if section in design_spec:
                log_debug(f"--- Validating chunk: {section} ---")
                partial_spec = {section: design_spec[section]}
                prompt = validator.create_validation_prompt(partial_spec)
                
                res = await call_validation(prompt)
                val_resp = _extract_validation_response(res)
                
                if val_resp and "corrected_design_spec" in val_resp:
                    corrected_chunk = val_resp["corrected_design_spec"]
                    if section in corrected_chunk:
                        corrected_full_spec[section] = corrected_chunk[section]
                        log_debug(f"OK: Merged corrected {section}")
                    if "validation_report" in val_resp:
                        full_consolidation_report[section] = val_resp["validation_report"]
                else:
                    log_debug(f"Warning: Failed to validate {section}")

        # Save outputs
        output_dir = Path("uc3_a2a_pipeline/out")
        output_dir.mkdir(parents=True, exist_ok=True)
        
        report_path = output_dir / "validation_report.json"
        report_path.write_text(json.dumps(full_consolidation_report, indent=2, ensure_ascii=False), encoding="utf-8")
        
        validated_path = output_dir / "validated_detailed_design.json"
        validated_path.write_text(json.dumps(corrected_full_spec, indent=2, ensure_ascii=False), encoding="utf-8")
        
        log_debug(f"SUCCESS: Pipeline complete. Validated design at: {validated_path}")
        return {
            "status": "success",
            "file_path": str(validated_path),
            "report_path": str(report_path)
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": f"Validation logic failed: {e}"}

if __name__ == "__main__":
    mcp.run()
