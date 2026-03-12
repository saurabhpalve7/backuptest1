from __future__ import annotations

from typing import Any, Optional, TypedDict
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import xml.etree.ElementTree as ET

from dotenv import load_dotenv
from openai import OpenAI

try:
    from fastmcp import FastMCP
except Exception as e:  # pragma: no cover
    raise RuntimeError(
        "fastmcp is required. Install with `pip install fastmcp`."
    ) from e


# Load environment variables - try multiple locations
_THIS_FILE = Path(__file__).resolve()
_PROJECT_ROOT = _THIS_FILE.parent.parent  # Go up from mcp_server/ to project root
_PARENT_DIR = _PROJECT_ROOT.parent  # Go up one more level (D:\A2A_New\)

# Debug: Write to both stderr and a log file for debugging
_log_file = _PROJECT_ROOT / "mcp_server.log"
def _debug_log(msg: str):
    print(msg, file=sys.stderr)
    try:
        _log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(_log_file, "a", encoding="utf-8") as f:
            print(msg, file=f, flush=True)
    except Exception:
        pass

# Try loading .env from multiple locations (including parent directory where agents read from)
env_paths = [
    _PARENT_DIR / ".env",  # D:\A2A_New\.env - where agents find it
    _PROJECT_ROOT / ".env",  # uc3-engineering-agent-platform/.env
    _THIS_FILE.parent / ".env",  # mcp_server/.env
    Path(".env").resolve(),  # Current directory
]

# Try to load .env file
_debug_log(f"[MCP SERVER INIT] Searching for .env file...")
env_loaded = False
for env_path in env_paths:
    _debug_log(f"[MCP SERVER INIT] Checking: {env_path}")
    if env_path.exists():
        _debug_log(f"[MCP SERVER INIT] Found .env at: {env_path}")
        load_dotenv(env_path, override=True)
        _debug_log(f"[MCP SERVER INIT] Loaded .env from: {env_path}")
        env_loaded = True
        
        # Check if we got the key
        api_key = os.getenv("OPENAI_API_KEY")
        if api_key:
            _debug_log(f"[MCP SERVER INIT] SUCCESS: OPENAI_API_KEY loaded from {env_path} (length: {len(api_key)})")
        else:
            _debug_log(f"[MCP SERVER INIT] ERROR: .env file found but OPENAI_API_KEY not in it!")
        break

if not env_loaded:
    # If no .env found, try loading from current directory
    _debug_log(f"[MCP SERVER INIT] WARNING: No .env file found in standard locations.")
    _debug_log(f"[MCP SERVER INIT] Tried: {[str(p) for p in env_paths]}")
    load_dotenv(override=True)
    api_key = os.getenv("OPENAI_API_KEY")
    if api_key:
        _debug_log(f"[MCP SERVER INIT] OPENAI_API_KEY found in environment (length: {len(api_key)})")
    else:
        _debug_log(f"[MCP SERVER INIT] ERROR: OPENAI_API_KEY not found in environment!")


_OPENAI_CLIENT: Optional[OpenAI] = None

def _standardize_model_name(value: str) -> str:
    normalized = value.strip()
    if normalized.lower() == "gpt-4.1":
        return "gpt-4.1"
    return normalized


_DEFAULT_CODEGEN_MODEL = _standardize_model_name(os.getenv("CODEGEN_LLM_MODEL", "gpt-4.1"))


class DesignInputs(TypedDict):
    model_name: str
    requirements: list[dict[str, Any]]
    architecture_blocks: list[dict[str, Any]]
    traceability: list[dict[str, Any]]


class DesignSpec(TypedDict):
    specification_id: str
    process: str
    inputs: DesignInputs
    static_aspects: dict[str, Any]
    dynamic_aspects: dict[str, Any]
    compliance: dict[str, Any]


def _parse_sysml_xml(xml_content: str) -> DesignInputs:
    root = ET.fromstring(xml_content)

    # Extract model name
    model_name = root.get("name", "").strip()

    # Requirements
    requirements: list[dict[str, Any]] = []
    for req in root.findall(".//requirements/requirement"):
        requirements.append(
            {
                "id": (req.get("id") or "").strip(),
                "name": (req.findtext("name") or "").strip(),
                "text": (req.findtext("text") or "").strip(),
                "type": (req.findtext("type") or "").strip(),
                "verifyBy": (req.findtext("verifyBy") or "").strip(),
            }
        )

    # Architecture blocks
    architecture_blocks: list[dict[str, Any]] = []
    for blk in root.findall(".//architecture/block"):
        # Extract interfaces
        interfaces = {}
        interfaces_elem = blk.find("interfaces")
        if interfaces_elem is not None:
            input_elem = interfaces_elem.find("input")
            output_elem = interfaces_elem.find("output")
            if input_elem is not None:
                interfaces["input"] = (input_elem.text or "").strip()
            if output_elem is not None:
                interfaces["output"] = (output_elem.text or "").strip()
        
        # Extract allocated requirements
        allocated_reqs = []
        allocated_elem = blk.find("allocatedRequirements")
        if allocated_elem is not None and allocated_elem.text:
            allocated_reqs = [req.strip() for req in allocated_elem.text.split(",") if req.strip()]
        
        architecture_blocks.append(
            {
                "id": (blk.get("id") or "").strip(),
                "name": (blk.get("name") or "").strip(),
                "interfaces": interfaces,
                "allocatedRequirements": allocated_reqs,
            }
        )

    # Traceability
    traceability: list[dict[str, Any]] = []
    for m in root.findall(".//traceability/map"):
        traceability.append(
            {
                "requirement_id": (m.get("requirement") or "").strip(),
                "component": (m.get("component") or "").strip(),
            }
        )

    return {
        "model_name": model_name,
        "requirements": requirements,
        "architecture_blocks": architecture_blocks,
        "traceability": traceability,
    }


def _load_aspice_rules() -> dict[str, Any]:
    """Load ASPICE SWE.3 validation rules from JSON file."""
    try:
        rules_path = Path(__file__).parent.parent / "validation_rules" / "aspice_swe3_rules.json"
        if rules_path.exists():
            with open(rules_path, 'r', encoding='utf-8') as f:
                rules_data = json.load(f)
                return rules_data.get("aspice_swe3_validation_rules", {})
    except Exception as e:
        print(f"Warning: Could not load ASPICE rules: {e}", file=sys.stderr)
    return {}


def _build_static_aspects(inputs: DesignInputs) -> dict[str, Any]:
    """Build static aspects using LLM prompts instead of static constraints."""
    
    # Load ASPICE rules for BP1 enforcement
    aspice_rules = _load_aspice_rules()
    bp1 = aspice_rules.get("base_practices", {}).get("BP1", {})
    bp1_criteria = bp1.get("criteria", [])
    bp1_description = bp1.get("description", "Specify interfaces, data types, ranges, and units for all components")
    
    # Create a comprehensive prompt for static aspects generation
    static_prompt = f"""
You are a detailed design specification expert for program-like software systems (calculators, text editors, games, utilities, etc.). Generate comprehensive static aspects following ASPICE SWE.3 Base Practice 1 (BP1) requirements.

ASPICE SWE.3 BASE PRACTICE 1 (BP1) - {bp1_description}:
CRITICAL REQUIREMENTS (must be followed):
{chr(10).join(f"- {criterion}" for criterion in bp1_criteria)}

SYSTEM ARCHITECTURE BLOCKS:
{json.dumps(inputs["architecture_blocks"], indent=2)}

SYSTEM ARCHITECTURE BLOCKS:
{json.dumps(inputs["architecture_blocks"], indent=2)}

REQUIREMENTS:
{json.dumps(inputs["requirements"], indent=2)}

TRACEABILITY MAPPING:
{json.dumps(inputs["traceability"], indent=2)}

TASK: Generate detailed static aspects for a PROGRAM-LIKE SYSTEM including:

CRITICAL REQUIREMENTS:
- Use STANDARD PROGRAMMING DATA TYPES: int, float, string, bool, array, object
- AVOID generic names like "Struct" - use descriptive names with standard types
- For calculator systems: use int for numbers, string for operations, float for results
- For other systems: adapt types appropriately (e.g., temperature: float, status: string)

1. **INTERFACES**: For each architecture block, specify:
   - Component name and interface names
   - Input/output parameters with proper data structures (e.g., "UserInput: InputData", "CalculationResult: ResultData")
   - Input/output ranges and constraints (e.g., "Valid operations: ADD, SUBTRACT, MULTIPLY, DIVIDE", "Result range: -999999 to 999999")
   - Data formats and structures (e.g., "JSON format", "Key-value pairs", "Structured data")
   - Validation rules and constraints (e.g., "Numbers must be valid integers", "Operations must be supported")
   - Error handling specifications (e.g., "Invalid input returns ERROR_INVALID_INPUT", "Division by zero returns ERROR_DIVIDE_BY_ZERO")

2. **DATA TYPES**: Define all data types used in the system using STANDARD PROGRAMMING TYPES:
   - Use standard types: int, float, string, bool, array, object
   - ALWAYS include "type" field with the actual data type
   - For objects: include "fields" with specific field definitions
   - For simple types: specify the type directly (int, float, string, bool)
   - Structured data types (e.g., "InputData {{ operation: string, operand1: int, operand2: int }}")
   - Result data types (e.g., "ResultData {{ value: float, status: string, error: string }}")
   - Range specifications (e.g., "Numbers: int (-999999 to 999999)", "Operations: string (ADD, SUBTRACT, MULTIPLY, DIVIDE)")
   - Data validation rules (e.g., "Numbers must be valid int/float", "Operations must be valid string")
   - Error data types (e.g., "ErrorData {{ code: string, message: string, details: string }}")
   - AVOID generic names like "Struct" - use descriptive names with standard types
   - REQUIRED FORMAT: Each data type MUST have "name", "type", "range", "unit", "constraints" fields

3. **INTERFACE CONTRACTS**: For each interface:
   - Preconditions and postconditions (e.g., "Pre: Valid input data provided, Post: Result calculated and returned")
   - Input validation rules (e.g., "Input must contain valid operation and operands", "Numbers must be within range")
   - Output guarantees (e.g., "Result returned within specified time", "Error handling for invalid inputs")
   - Error conditions and handling (e.g., "Invalid operation returns error", "Timeout returns timeout error")
   - Performance constraints (e.g., "Response time < 200ms", "Maximum 100 operations per second")

4. **PROGRAM-SPECIFIC SPECIFICATIONS**:
   - Input processing specifications (e.g., "User input parsing", "Data validation")
   - Processing logic specifications (e.g., "Calculation algorithms", "Business logic")
   - Output formatting specifications (e.g., "Result formatting", "Error message formatting")
   - State management specifications (e.g., "Application state", "Memory management")

EXAMPLE OF GOOD INTERFACE SPECIFICATION (ADAPT TO YOUR SYSTEM):
{{
  "component": "ProcessingEngine",
  "interface_name": "ProcessingEngine_MainInterface",
  "input": "ProcessingInput: object {{command: string, parameter1: int/float/string, parameter2: int/float/string}}",
  "output": "ProcessingResult: object {{result: int/float/string, status: string, error: string}}",
  "input_range": "Valid commands: {{system-specific commands}}, parameters: appropriate ranges",
  "output_range": "Result values: {{SUCCESS, ERROR, INVALID}}, result: appropriate type",
  "input_unit": "command_type, parameter_value",
  "output_unit": "result_type, status_value",
  "validation_rules": "Input must contain valid command and parameters, values must be within range",
  "error_handling": "Invalid input returns ERROR_INVALID_INPUT, processing errors return appropriate error codes"
}}

EXAMPLE OF GOOD DATA TYPE SPECIFICATION (ADAPT TO YOUR SYSTEM):
{{
  "name": "SystemInput",
  "type": "object",
  "fields": {{
    "command": "string (valid commands for the system)",
    "parameter1": "int/float/string (appropriate type and range)",
    "parameter2": "int/float/string (appropriate type and range)"
  }},
  "range": "Commands: {{system-specific commands}}, Parameters: appropriate ranges",
  "unit": "command_type, parameter_value",
  "precision": "Appropriate precision for the system",
  "constraints": "Command must be supported, parameters must be valid for the system",
  "validation": "Must pass command and parameter validation before processing"
}}

EXAMPLE OF SIMPLE DATA TYPE (for basic values):
{{
  "name": "CommandType",
  "type": "string",
  "range": "Valid commands for the system",
  "unit": "command_type",
  "constraints": "Must be one of the valid command strings"
}}

EXAMPLE OF NUMERIC DATA TYPE:
{{
  "name": "ParameterValue",
  "type": "int/float",
  "range": "Appropriate range for the system",
  "unit": "parameter_value",
  "constraints": "Must be a valid number within the system's range"
}}

EXAMPLE OF GENERIC DATA TYPES (ADAPT TO YOUR SYSTEM):
{{
  "name": "UserInput",
  "type": "string",
  "range": "Valid input characters for the system",
  "unit": "character",
  "constraints": "Must be a valid input for the system"
}},
{{
  "name": "DataStream",
  "type": "array",
  "range": "Array of processed data elements",
  "unit": "data_array",
  "constraints": "Must contain valid data elements in sequence"
}},
{{
  "name": "ProcessingRequest",
  "type": "object",
  "fields": {{
    "command": "string (valid commands for the system)",
    "parameter1": "float/int/string (as appropriate)",
    "parameter2": "float/int/string (as appropriate)"
  }},
  "range": "Commands: {{valid system commands}}, Parameters: appropriate types",
  "unit": "processing_request",
  "constraints": "Command must be valid, parameters must be appropriate types"
}},
{{
  "name": "ProcessingResult",
  "type": "object",
  "fields": {{
    "result": "float/int/string (as appropriate)",
    "error": "string"
  }},
  "range": "Result: appropriate type, Error: string (empty if success)",
  "unit": "result",
  "constraints": "Error message present only on processing failure"
}}

IMPORTANT: The examples above are GENERIC TEMPLATES. You must ADAPT them to the ACTUAL system in the XML:
- Replace "ComponentName" with actual component names from the XML
- Use STANDARD PROGRAMMING DATA TYPES: int, float, string, bool, array, object
- AVOID generic names like "Struct" - use descriptive names with standard types
- Replace "InputType/OutputType" with actual data types relevant to the system
- Replace "VALID_VALUE1, VALID_VALUE2" with actual valid values for the system
- ANALYZE THE XML CONTENT to understand what the system actually does
- For calculator systems: use int for numbers, string for operations, float for results
- For lighting systems: use string for commands, int for brightness, bool for status
- For automotive systems: use float for sensor values, string for diagnostic codes
- For IoT systems: use float for sensor readings, string for device IDs
- Replace "REQ-ID" with actual requirement IDs from the XML
- Replace "specified_time_ms" with actual timing requirements from the XML
- Make all specifications relevant to the actual system domain found in the XML

CRITICAL: Return ONLY valid JSON format, not markdown or text descriptions.

Return a JSON structure with "interfaces" and "data_types" arrays containing detailed specifications.

ASPICE SWE.3 BP1 COMPLIANCE CHECKLIST (must satisfy all):
{chr(10).join(f"- {criterion}" for criterion in bp1_criteria)}

Focus on program-like systems context and ensure full ASPICE SWE.3 BP1 compliance.

DATA TYPE FORMAT REQUIREMENTS:
- Each data type MUST have: "name", "type", "range", "unit", "constraints"
- Use standard types: int, float, string, bool, array, object
- For objects: include "fields" with field definitions
- For arrays: specify what type of array (e.g., "array of strings")
- Example: {{"name": "OperationType", "type": "string", "range": "ADD, SUBTRACT, MULTIPLY, DIVIDE", "unit": "operation_type", "constraints": "Must be valid operation"}}
- Example object: {{"name": "ComputationRequest", "type": "object", "fields": {{"operation": "string", "operand1": "float", "operand2": "float"}}, "range": "Operations: ADD, SUBTRACT, MULTIPLY, DIVIDE", "unit": "computation_request", "constraints": "Operation must be valid"}}

DO NOT include any markdown formatting, headers, or additional text. Return ONLY the JSON object.
"""
    
    # For now, return a basic structure that can be enhanced by LLM
    # The actual LLM processing will be handled by the design agent
    return {
        "interfaces": [],
        "data_types": [],
        "llm_prompt": static_prompt,
        "requires_llm_processing": True
    }


def _build_dynamic_aspects(inputs: DesignInputs) -> dict[str, Any]:
    """Build dynamic aspects using LLM prompts instead of static constraints."""
    
    # Load ASPICE rules for BP2 enforcement
    aspice_rules = _load_aspice_rules()
    bp2 = aspice_rules.get("base_practices", {}).get("BP2", {})
    bp2_criteria = bp2.get("criteria", [])
    bp2_description = bp2.get("description", "Specify interactions, state transitions, and timing specifications")
    
    # Create a comprehensive prompt for dynamic aspects generation
    dynamic_prompt = f"""
You are a detailed design specification expert for program-like software systems (calculators, text editors, games, utilities, etc.). Generate comprehensive dynamic aspects following ASPICE SWE.3 Base Practice 2 (BP2) requirements.

ASPICE SWE.3 BASE PRACTICE 2 (BP2) - {bp2_description}:
CRITICAL REQUIREMENTS (must be followed):
{chr(10).join(f"- {criterion}" for criterion in bp2_criteria)}

SYSTEM ARCHITECTURE BLOCKS:
{json.dumps(inputs["architecture_blocks"], indent=2)}

REQUIREMENTS:
{json.dumps(inputs["requirements"], indent=2)}

TRACEABILITY MAPPING:
{json.dumps(inputs["traceability"], indent=2)}

TASK: Generate detailed dynamic aspects for a PROGRAM-LIKE SYSTEM including:

CRITICAL REQUIREMENTS:
- Use STANDARD PROGRAMMING DATA TYPES: int, float, string, bool, array, object
- AVOID generic names like "Struct" - use descriptive names with standard types
- For calculator systems: use int for numbers, string for operations, float for results
- For other systems: adapt types appropriately (e.g., temperature: float, status: string)

1. **INTERACTIONS**: For each functional requirement, specify:
   - Interaction name and type (sequence, parallel, conditional)
   - Participants (components involved)
   - Message flow and data exchange (e.g., "InputHandler -> Controller: {{operation: ADD, operand1: 5, operand2: 3}}")
   - Timing constraints and deadlines (e.g., "Complete calculation within 200ms", "User input processing < 50ms")
   - Error handling and recovery mechanisms (e.g., "Retry failed operations up to 3 times", "Fallback to error state on timeout")
   - Preconditions and postconditions (e.g., "Pre: Valid input provided, Post: Result calculated and displayed")

2. **STATE TRANSITIONS**: For each component, define:
   - Component states and their meanings (e.g., "IDLE: Waiting for input", "PROCESSING: Executing operation", "ERROR: Error condition")
   - State transition triggers and conditions (e.g., "CALCULATION_REQUEST received", "Timeout after 1000ms", "Error detected")
   - Actions performed during transitions (e.g., "Execute calculation", "Update display", "Log error event")
   - State entry/exit behaviors (e.g., "On entry: Initialize calculator", "On exit: Clear temporary data")
   - Error states and recovery paths (e.g., "ERROR -> IDLE after reset", "TIMEOUT -> RETRY after delay")
   - Concurrent state handling (e.g., "Handle multiple simultaneous operations", "Queue-based operation processing")

3. **TIMING SPECIFICATIONS**: Based on performance requirements:
   - Response time constraints (e.g., "User input response < 200ms", "Calculation processing < 100ms")
   - Deadline specifications (e.g., "Critical operations must complete within 200ms", "Non-critical within 1000ms")
   - Real-time behavior requirements (e.g., "Soft real-time for user interactions", "Interactive response requirements")
   - Timing dependencies between components (e.g., "Controller must respond before Display timeout")
   - Worst-case execution time (WCET) considerations (e.g., "Maximum calculation time: 50ms", "Memory allocation protection")
   - Jitter and latency requirements (e.g., "Maximum jitter: +/-10ms", "End-to-end latency < 200ms")

4. **BEHAVIORAL SPECIFICATIONS**:
   - Component lifecycle management (e.g., "Initialize -> Ready -> Processing -> Shutdown")
   - Initialization and shutdown sequences (e.g., "Load configuration -> Initialize calculator -> Enable input")
   - Error propagation and handling (e.g., "Component error -> System error -> Error display")
   - Resource management and allocation (e.g., "Memory management", "CPU time scheduling")
   - Concurrency and synchronization requirements (e.g., "Thread-safe operation processing", "Mutex for shared data")

5. **PROGRAM-SPECIFIC DYNAMICS**:
   - Input processing requirements (e.g., "User input parsing", "Data validation timing")
   - Processing logic requirements (e.g., "Calculation algorithm timing", "Business logic execution")
   - Output formatting requirements (e.g., "Result formatting timing", "Display update timing")
   - State management requirements (e.g., "Application state transitions", "Memory state management")

EXAMPLE OF GOOD INTERACTION SPECIFICATION (ADAPT TO YOUR SYSTEM):
{{
  "name": "SystemProcessingInteraction",
                    "type": "sequence",
  "participants": ["InputHandler", "Controller", "ProcessingEngine", "OutputHandler"],
  "description": "User enters input, system processes and provides result",
  "message_flow": [
    "InputHandler -> Controller: {{command: PROCESS, parameter1: value1, parameter2: value2, timestamp: 1234567890}}",
    "Controller -> ProcessingEngine: {{command: PROCESS, parameter1: value1, parameter2: value2}}",
    "ProcessingEngine -> Controller: {{result: processed_value, status: SUCCESS}}",
    "Controller -> OutputHandler: {{result: processed_value, status: SUCCESS}}"
  ],
  "timing_constraints": "Complete processing within system-specific time",
  "error_handling": "Retry failed operations up to 3 times, fallback to error handling on timeout"
}}

EXAMPLE OF GOOD STATE TRANSITION SPECIFICATION (ADAPT TO YOUR SYSTEM):
{{
  "component": "ProcessingEngine",
  "requirement_id": "FR-01",
                "transitions": [
    {{
      "from": "IDLE",
      "to": "PROCESSING",
      "trigger": "PROCESSING_REQUEST received",
      "action": "Execute system operation",
      "condition": "Valid command and parameters provided",
      "timeout": "1000ms"
    }},
    {{
      "from": "PROCESSING",
      "to": "IDLE",
      "trigger": "Processing completed successfully",
      "action": "Return result and reset to idle",
      "condition": "No pending operations"
    }}
  ]
}}

EXAMPLE OF GOOD TIMING SPECIFICATION (ADAPT TO YOUR SYSTEM):
{{
  "requirement_id": "PR-01",
                    "constraint": "response_time",
  "value": "<= system-specific time",
  "deadline": "system-specific deadline",
  "source": "Performance requirement PR-01",
  "wcet_consideration": "Maximum processing time: Xms, communication: Yms, output update: Zms",
  "jitter_tolerance": "+/-tolerance_ms"
}}

IMPORTANT: The examples above are TEMPLATES. You must ADAPT them to the ACTUAL system in the XML:
- Replace "SystemOperationInteraction" with actual operation names from the XML
- Replace "InputComponent/ProcessingComponent/OutputComponent" with actual component names
- Replace "OPERATION_TYPE" with actual operations (ON/OFF, ADD/SUBTRACT, etc.)
- Replace "REQ-ID" with actual requirement IDs from the XML
- Replace "specified_time_ms" with actual timing requirements from the XML
- Make all specifications relevant to the actual system domain (calculator, lighting, automotive, etc.)

CRITICAL: Return ONLY valid JSON format, not markdown or text descriptions.
IMPORTANT: Dynamic aspects should ONLY contain "interactions", "state_transitions", and "timing_specifications" arrays.
DO NOT include "data_types" in dynamic_aspects - data types belong only in static_aspects.

Return a JSON structure with ONLY these three fields:
- "interactions": array of interaction specifications
- "state_transitions": array of state transition specifications  
- "timing_specifications": array of timing specifications

ASPICE SWE.3 BP2 COMPLIANCE CHECKLIST (must satisfy all):
{chr(10).join(f"- {criterion}" for criterion in bp2_criteria)}

Focus on program-like systems context and ensure full ASPICE SWE.3 BP2 compliance.

DO NOT include any markdown formatting, headers, or additional text. Return ONLY the JSON object.
"""
    
    # For now, return a basic structure that can be enhanced by LLM
    # The actual LLM processing will be handled by the design agent
    return {
        "interactions": [],
        "state_transitions": [],
        "timing_specifications": [],
        "llm_prompt": dynamic_prompt,
        "requires_llm_processing": True
    }


def _build_design_spec(inputs: DesignInputs) -> DesignSpec:
    static_aspects = _build_static_aspects(inputs)
    dynamic_aspects = _build_dynamic_aspects(inputs)
    return {
        "specification_id": "ASPICE_SWE3_COMBINED_001",
        "process": "SWE.3 - Detailed Design",
        "inputs": inputs,
        "static_aspects": static_aspects,
        "dynamic_aspects": dynamic_aspects,
        "compliance": {"base_practices": ["BP1", "BP2"], "generic_practices": ["GP 2.1.6", "GP 2.2.1", "GP 2.2.2"]},
    }



def _to_class_name(name: str) -> str:
    # Use word[:1].upper() + word[1:] to preserve existing internal casing (e.g. "InputHandler")
    # unlike .capitalize() which forces lowercase (e.g. "Inputhandler")
    words = re.split(r"[_\s]+", name.strip())
    return "".join(word[:1].upper() + word[1:] for word in words) or "Component"


def _to_snake_case(name: str) -> str:
    """Convert CamelCase or spaced words to snake_case."""
    # Insert underscore between lower+upper (e.g. inputHandler -> input_Handler)
    s1 = re.sub(r'(.)([A-Z][a-z]+)', r'\1_\2', name)
    # Insert underscore between anything+Upper (e.g. InputHandler -> Input_Handler)
    s2 = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', s1)
    # Lowercase and handle spaces/underscores
    return re.sub(r'[_\s]+', '_', s2).lower()


def _get_openai_client() -> Optional[OpenAI]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        return None
    global _OPENAI_CLIENT
    if _OPENAI_CLIENT is None:
        _OPENAI_CLIENT = OpenAI()
    return _OPENAI_CLIENT


def _generate_with_llm(prompt: str, max_tokens: int = 4000) -> Optional[str]:
    """Generate content using OpenAI LLM with a given prompt."""
    client = _get_openai_client()
    if client is None:
        _debug_log("ERROR: OpenAI API key not found. Cannot generate content.")
        _debug_log(f"Current OPENAI_API_KEY value: {os.getenv('OPENAI_API_KEY')}")
        return None
    
    try:
        _debug_log("Calling OpenAI LLM to generate content...")
        _debug_log(f"Available OPENAI_API_KEY: {bool(os.getenv('OPENAI_API_KEY'))}")
        response = client.chat.completions.create(
            model=_DEFAULT_CODEGEN_MODEL,
            temperature=0.7,
            max_tokens=max_tokens * 2,  # Double to allow for more complete JSON
            messages=[
                {
                    "role": "system",
                    "content": "You are an expert ASPICE SWE.3 design specification engineer. Generate detailed, compliant design specifications in valid JSON format only. CRITICAL: Return ONLY valid JSON with proper escaping. Ensure all strings are properly quoted and escaped. No markdown, no additional text. The JSON must be complete and valid. Escape all special characters inside strings."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
        )
        
        choices = getattr(response, "choices", [])
        if not choices:
            return None
        
        message = choices[0].message
        content = getattr(message, "content", None)
        if not content:
            return None
        
        # Handle list content (multimodal responses)
        if isinstance(content, list):
            content = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)
        
        # Strip code fences if present
        result = _strip_code_fences(str(content)).strip()
        _debug_log("SUCCESS: LLM content generated successfully")
        return result if result else None
        
    except Exception as exc:
        _debug_log(f"ERROR: LLM generation failed: {exc}")
        import traceback
        _debug_log(traceback.format_exc())
        return None


def _parse_json_response(json_str: str) -> dict[str, Any]:
    """Parse JSON response from LLM with error handling."""
    try:
        return json.loads(json_str)
    except json.JSONDecodeError as e:
        print(f"WARNING: Failed to parse JSON: {e}")
        _debug_log(f"JSON Parse Error: {e}")
        _debug_log(f"Trying to fix malformed JSON...")
        
        # Try to fix common issues
        fixed = json_str
        
        # Try to extract JSON from markdown code blocks
        import re
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', json_str, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except:
                pass
        
        # Try to extract JSON object from text
        json_match = re.search(r'\{[\s\S]*\}', json_str)
        if json_match:
            extracted = json_match.group(0)
            # Try to fix unterminated strings by closing them
            try:
                return json.loads(extracted)
            except json.JSONDecodeError:
                # Try to fix unterminated strings
                lines = extracted.split('\n')
                fixed_lines = []
                for line in lines:
                    # If line has an unterminated string, try to close it
                    if line.count('"') % 2 != 0 and ':' in line:
                        # Add closing quote before the comma or brace
                        line = line.replace(',', '",').replace('}', '"}')
                    fixed_lines.append(line)
                fixed = '\n'.join(fixed_lines)
                try:
                    return json.loads(fixed)
                except:
                    pass
        
        # Last resort: try to extract and return partial data
        try:
            # Try to get at least the structure
            partial = re.search(r'\{[\s\S]*?(\[|\{)', json_str)
            if partial:
                return {"error": f"Could not parse complete JSON: {str(e)}", "partial": True}
        except:
            pass
        
        return {"error": f"Could not parse JSON: {str(e)}", "raw_response": json_str[:500]}


def _strip_code_fences(text: str) -> str:
    if "```" not in text:
        return text
    matches = re.findall(r"```(?:python)?\s*(.*?)```", text, re.DOTALL)
    if matches:
        return "\n\n".join(match.strip() for match in matches if match.strip())
    return text


def _format_bullet_lines(values: list[str]) -> str:
    return "\n".join(f"- {item}" for item in values)


def _collect_component_requirements(comp_name: str, design_spec: dict[str, Any]) -> list[dict[str, Any]]:
    traceability = design_spec.get("inputs", {}).get("traceability", [])
    requirements = design_spec.get("inputs", {}).get("requirements", [])
    req_map = {req.get("id"): req for req in requirements}
    relevant: list[dict[str, Any]] = []
    for mapping in traceability:
        if mapping.get("component") == comp_name:
            req = req_map.get(mapping.get("requirement_id"))
            if req:
                relevant.append(req)
    return relevant


def _ensure_architecture_blocks(design_spec: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = design_spec.setdefault("inputs", {})
    blocks = inputs.get("architecture_blocks") or []
    if blocks:
        return blocks

    # Try to get from source_xml first (preserves IDs, allocatedRequirements, etc.)
    source_xml = design_spec.get("source_xml", {})
    if source_xml.get("architecture"):
        blocks = source_xml["architecture"]
        inputs["architecture_blocks"] = blocks
        return blocks

    # Fallback: derive from static_aspects.interfaces (loses some metadata)
    interfaces = design_spec.get("static_aspects", {}).get("interfaces", [])
    derived: dict[str, dict[str, Any]] = {}
    for iface in interfaces:
        component_name = iface.get("component") or iface.get("name") or "Component"
        entry = derived.setdefault(
            component_name,
            {
                "id": iface.get("component", component_name),
                "name": component_name,
                "interfaces": [],
            },
        )

        input_sig = iface.get("input")
        if input_sig:
            entry["interfaces"].append(f"input:{input_sig}")

        output_sig = iface.get("output")
        if output_sig:
            for segment in str(output_sig).split(","):
                segment = segment.strip()
                if segment:
                    entry["interfaces"].append(f"output:{segment}")

    blocks = list(derived.values())
    inputs["architecture_blocks"] = blocks
    return blocks


def _ensure_traceability(design_spec: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = design_spec.setdefault("inputs", {})
    traceability = inputs.get("traceability") or []
    if traceability:
        return traceability

    # Try to get from source_xml first (complete traceability data)
    source_xml = design_spec.get("source_xml", {})
    if source_xml.get("traceability"):
        traceability = source_xml["traceability"]
        inputs["traceability"] = traceability
        return traceability

    # Fallback: derive from dynamic_aspects.state_transitions (may miss some mappings)
    traceability_entries: list[dict[str, Any]] = []
    for transition in design_spec.get("dynamic_aspects", {}).get("state_transitions", []):
        req_id = transition.get("requirement_id")
        component = transition.get("component")
        if req_id and component:
            traceability_entries.append({"requirement_id": req_id, "component": component})

    inputs["traceability"] = traceability_entries
    return traceability_entries


def _ensure_requirements(design_spec: dict[str, Any]) -> list[dict[str, Any]]:
    inputs = design_spec.setdefault("inputs", {})
    requirements = inputs.get("requirements") or []
    if requirements:
        return requirements

    # Try to get from source_xml first (complete requirements with original text)
    source_xml = design_spec.get("source_xml", {})
    if source_xml.get("requirements"):
        requirements = source_xml["requirements"]
        inputs["requirements"] = requirements
        return requirements

    # Fallback: derive from dynamic_aspects (may create incomplete requirements)
    requirements_map: dict[str, dict[str, Any]] = {}
    dynamic = design_spec.get("dynamic_aspects", {})

    for transition in dynamic.get("state_transitions", []):
        req_id = transition.get("requirement_id")
        component = transition.get("component", "Component")
        if not req_id:
            continue
        entry = requirements_map.setdefault(
            req_id,
            {
                "id": req_id,
                "name": f"{component}Behaviour",
                "text": "",
                "type": "Functional",
            },
        )
        fragments: list[str] = []
        for step in transition.get("transitions", []):
            frm = step.get("from", "state")
            to = step.get("to", "state")
            trigger = step.get("trigger", "event")
            action = step.get("action", "action")
            fragments.append(
                f"Ensure {component} transitions {frm}->{to} when '{trigger}' occurs, performing '{action}'."
            )
        if fragments:
            description = " ".join(fragments)
            if entry["text"]:
                entry["text"] += " "
            entry["text"] += description

    for timing in dynamic.get("timing_specifications", []):
        req_id = timing.get("requirement_id")
        if not req_id:
            continue
        entry = requirements_map.setdefault(
            req_id,
            {
                "id": req_id,
                "name": f"{timing.get('constraint', 'Timing').capitalize()}Constraint",
                "text": "",
                "type": "Performance",
            },
        )
        snippet = f"Maintain {timing.get('constraint')} {timing.get('value')} with deadline {timing.get('deadline')}"
        source = timing.get("source")
        if source:
                snippet += f" (source: {source})"
        if entry["text"]:
            entry["text"] += " "
        entry["text"] += snippet

    requirements = list(requirements_map.values())
    inputs["requirements"] = requirements
    return requirements


def _normalize_design_spec(design_spec: dict[str, Any]) -> dict[str, Any]:
    _ensure_architecture_blocks(design_spec)
    _ensure_traceability(design_spec)
    _ensure_requirements(design_spec)
    return design_spec


def _collect_component_static_context(comp_name: str, design_spec: dict[str, Any]) -> dict[str, Any]:
    static_aspects = design_spec.get("static_aspects", {})
    interfaces = [
        iface
        for iface in static_aspects.get("interfaces", [])
        if iface.get("component") == comp_name
    ]
    return {
        "interfaces": interfaces,
        "data_types": static_aspects.get("data_types", []),
    }


def _collect_component_dynamic_context(comp_name: str, design_spec: dict[str, Any]) -> dict[str, Any]:
    dynamic_aspects = design_spec.get("dynamic_aspects", {})
    interactions = [
        interaction
        for interaction in dynamic_aspects.get("interactions", [])
        if comp_name in interaction.get("participants", [])
    ]
    state_transitions = [
        st
        for st in dynamic_aspects.get("state_transitions", [])
        if st.get("component") == comp_name
    ]

    return {
        "interactions": interactions,
        "state_transitions": state_transitions,
        "timing_specifications": dynamic_aspects.get("timing_specifications", []),
    }


def _format_state_transitions(transitions: list[dict[str, Any]]) -> list[str]:
    formatted: list[str] = []
    for entry in transitions:
        for transition in entry.get("transitions", []):
            formatted.append(
                f"{entry.get('component', 'Component')} transitions {transition.get('from')} -> {transition.get('to')} "
                f"on trigger '{transition.get('trigger')}' performing action '{transition.get('action')}'"
            )
    return formatted


def _format_interactions(interactions: list[dict[str, Any]]) -> list[str]:
    return [
        f"{interaction.get('name')} ({interaction.get('type')}) participants={', '.join(interaction.get('participants', []))}: {interaction.get('description')}"
        for interaction in interactions
    ]


def _generate_component_code_with_llm(comp: dict[str, Any], design_spec: dict[str, Any]) -> Optional[str]:
    client = _get_openai_client()
    if client is None:
        return None

    comp_name = comp.get("name", "Component")
    class_name = _to_class_name(comp_name)
    interfaces = comp.get("interfaces", [])
    methods = comp.get("methods", [])
    requirements = _collect_component_requirements(comp_name, design_spec)
    static_ctx = _collect_component_static_context(comp_name, design_spec)
    dynamic_ctx = _collect_component_dynamic_context(comp_name, design_spec)
    component_json = json.dumps(comp, indent=2, ensure_ascii=False)
    requirements_json = json.dumps(requirements, indent=2, ensure_ascii=False)
    traceability_json = json.dumps(
        [entry for entry in design_spec.get("inputs", {}).get("traceability", []) if entry.get("component") == comp_name],
        indent=2,
        ensure_ascii=False,
    )

    requirement_lines = [
        f"{req.get('id', 'N/A')} - {req.get('text', '').strip()}"
        for req in requirements
    ] or ['No explicit requirements supplied; provide robust validation and error messaging.']

    interface_lines = interfaces or ['No explicit interfaces defined.']
    static_interfaces = static_ctx.get("interfaces", [])
    interface_detail_lines = [
        f"Interface {entry.get('interface_name')} handles input {entry.get('input')} -> output {entry.get('output')}"
        for entry in static_interfaces
    ] or interface_lines
    data_type_lines = [
        f"{dtype.get('name')} range={dtype.get('range')} unit={dtype.get('unit')}"
        for dtype in static_ctx.get('data_types', [])
    ]

    interaction_lines = _format_interactions(dynamic_ctx.get("interactions", [])) or ['No specific interaction steps enumerated.']
    transition_lines = _format_state_transitions(dynamic_ctx.get("state_transitions", [])) or ['No explicit state transitions defined for this component.']
    timing_lines = [
        f"Requirement {entry.get('requirement_id')} imposes {entry.get('constraint')} {entry.get('value')} (deadline {entry.get('deadline')})"
        for entry in dynamic_ctx.get('timing_specifications', [])
    ] or ['No timing constraints beyond general system performance noted.']

    if methods:
        method_lines = [
            f"{m.get('name', 'operation')} (requirement {m.get('requirement_id', 'N/A')})"
            for m in methods
        ]
    else:
        method_lines = ['Define public methods that best fulfil the requirements.']

    prompt = f"""
You are generating production-ready Python 3.11 code for an automotive calculator system component.
Follow modern Python best practices, keep the implementation deterministic, and ensure the output would pass Ruff linting (PEP 8, imports sorted, no unused symbols).

Component metadata:
- Name: {comp_name}
- Identifier: {comp.get('id', '')}
- Expected class name: {class_name}

Interfaces:
{_format_bullet_lines(interface_detail_lines)}

Requirements:
{_format_bullet_lines(requirement_lines)}

Method expectations:
{_format_bullet_lines(method_lines)}

Design constraints from static aspects:
{_format_bullet_lines(data_type_lines)}

State behaviour and interactions:
{_format_bullet_lines(transition_lines)}

Sequence interactions to respect:
{_format_bullet_lines(interaction_lines)}

Timing constraints relevant to the component:
{_format_bullet_lines(timing_lines)}

Component definition (JSON excerpt):
{component_json}

Mapped requirements (JSON excerpt):
{requirements_json}

Traceability mappings (JSON excerpt):
{traceability_json}

CRITICAL REQUIREMENTS FOR FULL IMPLEMENTATION:
- Generate COMPLETE, FULLY-IMPLEMENTED code with actual business logic
- Every function/method MUST include a detailed docstring that explicitly references which requirements it satisfies
- Use format: "Satisfies requirements: [REQ-ID1, REQ-ID2]" in docstrings
- Example: "Satisfies requirements: FR-01, FR-02" for addition function
- Include requirement IDs from the requirements list above
- Generate AT LEAST 200+ lines of substantial, working code
- Include helper functions, validation logic, error handling, and complete method implementations

MANDATORY IMPLEMENTATION REQUIREMENTS:
- Implement concrete logic that satisfies the requirements; NO placeholder bodies or TODO comments
- Include comprehensive type hints and detailed docstrings for all functions/methods
- Design sensible helper functions, data classes, and validation utilities within the module
- Raise descriptive exceptions for invalid input and provide reusable validation helpers
- Keep the API surface intentional and cohesive around validation and error handling responsibilities
- Generate production-ready code that can be immediately used in a real application
- Do not include example usage, tests, or explanatory prose
- Output only the Python module contents with no surrounding markdown fences or commentary
- ALWAYS include requirement mapping in docstrings using the format above
- Ensure the generated code is substantial (200+ lines) with full business logic implementation

FAILURE TO GENERATE SUBSTANTIAL CODE WILL RESULT IN RETRY - ENSURE COMPLETE IMPLEMENTATION.
"""

    try:
        response = client.chat.completions.create(
            model=_DEFAULT_CODEGEN_MODEL,
            temperature=0.1,
            max_tokens=4000,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a senior Python engineer specializing in automotive software development. "
                        "You MUST generate complete, fully-implemented, production-ready Python modules with substantial business logic. "
                        "Never generate stub code or placeholders. Always include comprehensive error handling, validation, and detailed docstrings with requirement mapping."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
        )
    except Exception as exc:  # pragma: no cover - external dependency failure
        print(f"LLM code generation failed for {comp_name}: {exc}")
        return None

    choices = getattr(response, "choices", [])
    if not choices:
        return None

    message = choices[0].message
    content = getattr(message, "content", None)
    if not content:
        return None

    if isinstance(content, list):
        content = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in content)

    code = _strip_code_fences(str(content)).strip()
    return code or None


def _write_component_file(output_dir: Path, comp: dict[str, Any], design_spec: dict[str, Any]) -> str:
    file_stub = _to_snake_case(comp.get("name", "component"))
    file_path = output_dir / f"{file_stub}.py"

    code = None
    for attempt in range(5):
        print(f"LLM generation attempt {attempt + 1} for {comp.get('name', 'Component')}...")
        code = _generate_component_code_with_llm(comp, design_spec)
        if code and len(code.strip()) > 200:
            print(f"Successfully generated {len(code)} characters of code for {comp.get('name', 'Component')}")
            break
        print(f"LLM generation attempt {attempt + 1} failed or produced minimal code, retrying...")

    if not code or len(code.strip()) < 200:
        raise RuntimeError(
            f"LLM generation failed for {comp.get('name', 'Component')} after 5 attempts. "
            f"Generated only {len(code) if code else 0} characters. "
            "Please check API key and network connection."
        )

    file_path.write_text(code.rstrip() + "\n", encoding="utf-8")
    return str(file_path)



def _generate_detailed_design(xml_path: str) -> dict[str, Any]:
    inputs = _parse_sysml_xml(xml_path)
    spec = _build_design_spec(inputs)
    return {"success": True, "design_spec": spec}


def _generate_design_to_file(xml_path: str, out_path: str) -> dict[str, Any]:
    result = _generate_detailed_design(xml_path)
    spec = result.get("design_spec", {})
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    return {
        "status": "success",
        "out_path": str(target),
        "specification_id": spec.get("specification_id"),
    }


app = FastMCP(
    name="aspice-combined-server",
    version="0.1.0",
    instructions="Provide SWE.3 detailed design, code generation, and validation tools.",
)



@app.tool(
    name="generate_detailed_design",
    description="Generate a detailed design spec from a SysML XML file path.",
)
def generate_detailed_design(xml_path: str) -> dict[str, Any]:
    # Read XML content from file
    try:
        with open(xml_path, 'r', encoding='utf-8') as f:
            xml_content = f.read()
    except Exception as e:
        return {"success": False, "error": f"Failed to read XML file {xml_path}: {e}"}
    return _generate_detailed_design(xml_content)


@app.tool(
    name="generate_static_aspects",
    description="Extract static aspects, generate content with LLM, and return complete SWE.3 specifications.",
)
async def generate_static_aspects(xml_content: str) -> str:
    """
    Parses an XML string and uses an LLM to generate the static aspects
    (components, interfaces, data_types) of a detailed design specification.
    """
    _debug_log(f"STATIC tool called with content length: {len(xml_content)}")
    try:
        inputs = _parse_sysml_xml(xml_content)
        _debug_log(f"Successfully parsed XML content. Found {len(inputs.get('architecture_blocks', []))} blocks.")
        static_aspects_prompt = _build_static_aspects(inputs)
        
        # Get the LLM prompt
        llm_prompt = static_aspects_prompt.get("llm_prompt", "")
        
        # Call LLM to generate content at server side
        print("Generating static aspects with LLM at server side...", file=sys.stderr)
        generated_content = _generate_with_llm(llm_prompt, max_tokens=8000)
        
        if not generated_content:
            return json.dumps({
                "success": False,
                "error": "LLM generation failed. Please check OPENAI_API_KEY environment variable.",
            })
        
        # Debug: Show what was generated
        print(f"\n[MCP TOOL] LLM generated {len(generated_content)} characters", file=sys.stderr)
        print(f"[MCP TOOL] First 1000 chars of LLM response:\n{generated_content[:1000]}\n", file=sys.stderr)
        
        # Parse the generated JSON
        generated_data = _parse_json_response(generated_content)
        print(f"[MCP TOOL] Parsed data type: {type(generated_data)}", file=sys.stderr)
        if isinstance(generated_data, dict):
            print(f"[MCP TOOL] Parsed data keys: {list(generated_data.keys())}", file=sys.stderr)
            interfaces = generated_data.get("interfaces", [])
            data_types = generated_data.get("data_types", [])
            print(f"[MCP TOOL] interfaces: {len(interfaces)}, data_types: {len(data_types)}", file=sys.stderr)
        
        return json.dumps({
            "success": True,
            "static_aspects": generated_data,
        })
    except Exception as exc:
        print(f"ERROR in generate_static_aspects: {exc}", file=sys.stderr)
        return json.dumps({"success": False, "error": str(exc)})


@app.tool(
    name="generate_dynamic_aspects",
    description="Extract dynamic aspects, generate content with LLM, and return complete interactions, states, and timing specifications.",
)
async def generate_dynamic_aspects(xml_content: str) -> str:
    """
    Parses an XML string and uses an LLM to generate the dynamic aspects
    (interactions, state_machines, timing_specifications) of a detailed design specification.
    """
    _debug_log(f"DYNAMIC tool called with content length: {len(xml_content)}")
    try:
        inputs = _parse_sysml_xml(xml_content)
        dynamic_aspects_prompt = _build_dynamic_aspects(inputs)
        
        # Get the LLM prompt
        llm_prompt = dynamic_aspects_prompt.get("llm_prompt", "")
        
        # Call LLM to generate content at server side
        print("Generating dynamic aspects with LLM at server side...", file=sys.stderr)
        generated_content = _generate_with_llm(llm_prompt, max_tokens=8000)
        
        if not generated_content:
            return json.dumps({
                "success": False,
                "error": "LLM generation failed. Please check OPENAI_API_KEY environment variable.",
            })
        
        # Debug: Show what was generated
        print(f"\n[MCP TOOL] LLM generated {len(generated_content)} characters", file=sys.stderr)
        print(f"[MCP TOOL] First 1000 chars of LLM response:\n{generated_content[:1000]}\n", file=sys.stderr)
        
        # Parse the generated JSON
        generated_data = _parse_json_response(generated_content)
        print(f"[MCP TOOL] Parsed data type: {type(generated_data)}", file=sys.stderr)
        if isinstance(generated_data, dict):
            print(f"[MCP TOOL] Parsed data keys: {list(generated_data.keys())}", file=sys.stderr)
            # Filter out data_types from dynamic_aspects (they belong only in static_aspects)
            if "data_types" in generated_data:
                print(f"[MCP TOOL] WARNING: Removing 'data_types' from dynamic_aspects (should only be in static_aspects)", file=sys.stderr)
                generated_data.pop("data_types")
        
        return json.dumps({
            "success": True,
            "dynamic_aspects": generated_data,
        })
    except Exception as exc:
        print(f"ERROR in generate_dynamic_aspects: {exc}", file=sys.stderr)
        return json.dumps({"success": False, "error": str(exc)})


@app.tool(
    name="extract_source_xml",
    description="Extracts source requirements and architecture blocks directly from a SysML XML string so they can be included in the final design specification.",
)
async def extract_source_xml(xml_content: str) -> str:
    """
    Parses an XML string and returns the extracted model name, requirements, 
    architecture blocks, and traceability matrices as a JSON string.
    """
    _debug_log(f"EXTRACT_SOURCE tool called with content length: {len(xml_content)}")
    try:
        inputs = _parse_sysml_xml(xml_content)
        source_data = {
            "model_name": inputs.get("model_name"),
            "requirements": inputs.get("requirements", []),
            "architecture": inputs.get("architecture_blocks", []),
            "traceability": inputs.get("traceability", []),
        }
        return json.dumps({
            "success": True,
            "source_xml": source_data
        })
    except Exception as exc:
        print(f"ERROR in extract_source_xml: {exc}", file=sys.stderr)
        return json.dumps({"success": False, "error": str(exc)})


@app.tool(
    name="generate_design_to_file",
    description="Generate a detailed design spec from SysML XML and persist it to a JSON file.",
)
def generate_design_to_file(
    xml_path: str,
    out_path: str = "uc3_a2a_pipeline/out/detailed_design_spec.json",
) -> dict[str, Any]:
    return _generate_design_to_file(xml_path, out_path)


def _generate_code_units(design_spec: dict[str, Any], output_dir: str) -> dict[str, Any]:
    design_spec = _normalize_design_spec(design_spec)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    components = design_spec.get("inputs", {}).get("architecture_blocks", [])
    generated_files: list[str] = []
    traceability: dict[str, list[str]] = {}

    for comp in components:
        path = _write_component_file(out, comp, design_spec)
        generated_files.append(path)
        traceability[path] = [comp.get("id", comp.get("name", ""))]

    return {
        "status": "success",
        "generated_files": generated_files,
        "traceability": traceability,
    }


def _load_design_spec(design_spec_path: str) -> dict[str, Any]:
    spec_path = Path(design_spec_path)
    for encoding in ["utf-8", "utf-8-sig", "latin-1", "cp1252"]:
        try:
            content = spec_path.read_text(encoding=encoding)
            return json.loads(content)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise ValueError(f"Could not read design_spec file with any supported encoding: {design_spec_path}")


def _generate_code_from_file(
    design_spec_path: str,
    output_dir: str,
    validate: bool = False,
    store: bool = True,
) -> dict[str, Any]:
    try:
        design_spec = _load_design_spec(design_spec_path)
        print(f"Loaded design spec: {design_spec.get('specification_id', 'Unknown')}")
    except Exception as exc:
        return {"status": "error", "error": f"Failed to read design_spec: {exc}"}

    print("Generating code units...")
    generation = _generate_code_units(design_spec, output_dir)
    if generation.get("status") != "success":
        return generation

    files = generation.get("generated_files", [])
    print(f"Generated {len(files)} code files")

    results: dict[str, Any] = {
        "status": "success",
        "generated_files": files,
        "traceability": generation.get("traceability", {}),
    }

    if validate:
        print("Validating generated code with RUFF...")
        validations = [_validate_generated_code(path, auto_fix=True) for path in files]
        results["validation_results"] = validations
        results["all_validations_passed"] = all(v.get("validation_passed", False) for v in validations)

    if store:
        print("Storing metadata...")
        storages = [_store_generated_code(path) for path in files]
        results["storage_results"] = storages

    return results


def _validate_generated_code(
    file_path: str,
    auto_fix: bool = True,
    *,
    store_report: bool = False,
    report_path: str | None = None,
) -> dict[str, Any]:
    report: dict[str, Any]
    try:
        if auto_fix:
            try:
                fix_result = subprocess.run(
                    ["ruff", "check", file_path, "--fix", "--exit-zero"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if fix_result.returncode == 0:
                    print(f"Auto-fixed issues in {file_path}")
            except (FileNotFoundError, subprocess.TimeoutExpired):
                pass

        try:
            result = subprocess.run(
                ["ruff", "check", file_path, "--output-format=json", "--exit-zero"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            issues = json.loads(result.stdout) if result.stdout else []

            try:
                type_result = subprocess.run(
                    ["ruff", "check", file_path, "--select", "TCH", "--output-format=json", "--exit-zero"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                type_issues = json.loads(type_result.stdout) if type_result.stdout else []
                issues.extend(type_issues)
            except Exception:
                pass

            report = {
                "status": "success",
                "file_path": file_path,
                "issues_found": len(issues),
                "issues": issues,
                "validation_passed": len(issues) == 0,
            }
        except FileNotFoundError:
            try:
                with open(file_path, "r", encoding="utf-8") as handle:
                    code = handle.read()
                compile(code, file_path, "exec")
                report = {
                    "status": "success",
                    "file_path": file_path,
                    "issues_found": 0,
                    "validation_passed": True,
                    "message": "Syntax OK (no Ruff available)",
                }
            except SyntaxError as error:
                report = {
                    "status": "issues_found",
                    "file_path": file_path,
                    "issues_found": 1,
                    "validation_passed": False,
                    "issues": [
                        {
                            "rule": "syntax-error",
                            "message": str(error),
                            "line": error.lineno,
                        }
                    ],
                }
    except Exception as exc:
        report = {
            "status": "error",
            "file_path": file_path,
            "error": str(exc),
            "validation_passed": False,
        }

    if store_report or report_path:
        target_path = Path(report_path) if report_path else Path(file_path).with_suffix(Path(file_path).suffix + ".validation.json")
        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            report["report_file"] = str(target_path)
        except Exception as store_exc:
            report["report_file_error"] = str(store_exc)

    return report


def _store_generated_code(file_path: str) -> dict[str, Any]:
    try:
        path = Path(file_path)
        if not path.exists():
            return {"status": "error", "error": f"File not found: {file_path}"}
        content = path.read_text(encoding="utf-8")
        info = {
            "file_path": str(path),
            "file_name": path.name,
            "file_size_bytes": path.stat().st_size,
            "lines_count": len(content.splitlines()),
            "aspice_process": "SWE.3",
            "generated_by": "uc3_a2a_pipeline",
        }
        metadata_path = path.with_suffix(path.suffix + ".metadata.json")
        metadata_path.write_text(json.dumps(info, indent=2), encoding="utf-8")
        return {"status": "success", "file_path": str(path), "metadata_file": str(metadata_path), "storage_info": info}
    except Exception as exc:
        return {"status": "error", "file_path": file_path, "error": str(exc)}


@app.tool(
    name="store_generated_code",
    description="Store generated code metadata alongside the file.",
)
def store_generated_code(file_path: str) -> dict[str, Any]:
    return _store_generated_code(file_path)


@app.tool(
    name="validate_generated_code",
    description="Validate a generated Python file using Ruff (auto-fix optional).",
)
def validate_generated_code(
    file_path: str,
    auto_fix: bool = True,
    store_report: bool = False,
    report_path: str | None = None,
) -> dict[str, Any]:
    return _validate_generated_code(
        file_path,
        auto_fix,
        store_report=store_report,
        report_path=report_path,
    )


if __name__ == "__main__":
    print("Starting aspice-codegen-server (FastMCP stdio). Press Ctrl+C to exit.")
    app.run()
