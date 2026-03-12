from __future__ import annotations

import json
import os
import argparse
from typing import Dict, Any

import anyio
import litellm
from any_agent import AnyAgent, AgentConfig
from dotenv import load_dotenv
from utils import config as _cfg

DEFAULT_MODEL = _cfg.DEFAULT_MODEL_ID
load_dotenv()
litellm.drop_params = True
api_key = os.getenv("OPENAI_API_KEY")

def read_file(filepath: str) -> str:
    """Read the contents of a file given its absolute or relative path."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Error reading {filepath}: {str(e)}"

def list_directory(directory: str) -> str:
    """List the contents of a directory to find relevant source files."""
    try:
        return "\n".join(os.listdir(directory))
    except Exception as e:
        return f"Error listing {directory}: {str(e)}"

async def create_semantic_mapping_agent(model_id: str = DEFAULT_MODEL) -> AnyAgent:
    config = AgentConfig(
        model_id=model_id,
        instructions=(
            "You are a Semantic Mapping analysis agent acting as a bridge between a Detailed Design JSON and Python source code.\n"
            "Your task is to use your tools to read the design file and the source code, and build a perfect 'Enriched Payload' for a downstream Test Generator.\n\n"
            "CRITICAL RULES:\n"
            "1. You MUST use 'read_file' to read the detailed design JSON to find the target component's requirements and design contract (interfaces/inputs/outputs/preconditions/postconditions/error_handling).\n"
            "2. You MUST use 'list_directory' and 'read_file' to search the source_code_dir to find the component's implementation and any DTO models (e.g., in models.py).\n"
            "3. Extract the precise Python method names and signatures that implement the component's design.\n"
            "4. Extract the exact schemas for any DTO/Pydantic models required by those methods, so the test generator knows exactly what fields to use.\n"
            "5. Output EXACTLY AND ONLY a raw JSON object with the following schema:\n"
            "{\n"
            "  \"component_name\": \"...\",\n"
            "  \"requirements\": [ {\"id\": \"REQ-1\", \"description\": \"...\"} ],\n"
            "  \"design_contract\": {\n"
            "    \"description\": \"...\",\n"
            "    \"preconditions\": \"...\",\n"
            "    \"postconditions\": \"...\",\n"
            "    \"error_handling\": \"...\"\n"
            "  },\n"
            "  \"methods_to_test\": [\"method_1\", \"method_2\"],\n"
            "  \"signatures\": {\n"
            "     \"method_1\": {\"signature\": \"(self, arg1: str) -> None\", \"is_property\": false}\n"
            "  },\n"
            "  \"models_required\": {\n"
            "     \"ModelName\": {\"fields\": {\"field_name\": \"type\"}, \"rules\": \"keyword arguments only\"}\n"
            "  }\n"
            "}\n"
            "6. IMPORTANT: If a mapped item is decorated with `@property` in the python class, set `is_property: true` and DO NOT add implicit parenthesis to the name. This is critical for downstream testing.\n"
            "7. DO NOT output any markdown formatting (no ```json). Just the raw parsable JSON object.\n"
        ),
        description="Semantic mapping agent to map designs to Python methods and DTOs",
        name="semantic_mapping_agent",
        api_key=api_key,
        tools=[read_file, list_directory]
    )
    return await AnyAgent.create_async(agent_framework="tinyagent", agent_config=config)

async def resolve_methods_for_component(
    agent: AnyAgent,
    component_name: str,
    design_file_path: str,
    source_code_dir: str
) -> Dict[str, Any]:
    """
    Uses an LLM agent to read the design and source code, returning an Enriched Payload.
    """
    prompt = (
        f"Component Name: {component_name}\n\n"
        f"Detailed Design JSON Path: {design_file_path}\n"
        f"Source Code Directory: {source_code_dir}\n\n"
        "Please use your tools to analyze the design and source, and output the required Enriched Payload JSON."
    )
    
    trace = await agent.run_async(prompt)
    output = getattr(trace, "final_output", "{}")
    
    try:
        # Clean up any potential markdown wrap if the LLM disobeys
        clean_out = str(output).strip()
        if clean_out.startswith("```json"):
            clean_out = clean_out[7:]
        if clean_out.startswith("```"):
            clean_out = clean_out[3:]
        if clean_out.endswith("```"):
            clean_out = clean_out[:-3]
        clean_out = clean_out.strip()
            
        mapping = json.loads(clean_out)
        if isinstance(mapping, dict):
            return mapping
        return {}
    except Exception as e:
        print(f"Failed to parse Semantic Agent output for {component_name}: {output}\nError: {e}")
        return {}

async def reflect_methods_for_component(
    agent: AnyAgent,
    component_name: str,
    design_file_path: str,
    source_code_dir: str,
    previous_payload: dict,
    tracebacks: list
) -> Dict[str, Any]:
    """
    Uses an LLM agent to review tracebacks and the old payload, returning a corrected Enriched Payload.
    """
    prompt = (
        f"Component Name: {component_name}\n\n"
        f"Detailed Design JSON Path: {design_file_path}\n"
        f"Source Code Directory: {source_code_dir}\n\n"
        f"PREVIOUS PAYLOAD THAT FAILED:\n{json.dumps(previous_payload, indent=2)}\n\n"
        f"TEST CRASH TRACEBACKS:\n"
        f"{json.dumps(tracebacks, indent=2)}\n\n"
        "Your previous Enriched Payload led to the test crashes listed above. Review the source code again using your tools. "
        "Pay special attention to Pydantic models, variable types, and property vs method definitions that might have caused the errors. "
        "Output the FIXED and CORRECTED Enriched Payload JSON following the exact same schema. Do not output markdown, just the JSON object."
    )
    
    trace = await agent.run_async(prompt)
    output = getattr(trace, "final_output", "{}")
    
    try:
        clean_out = str(output).strip()
        if clean_out.startswith("```json"):
            clean_out = clean_out[7:]
        if clean_out.startswith("```"):
            clean_out = clean_out[3:]
        if clean_out.endswith("```"):
            clean_out = clean_out[:-3]
        clean_out = clean_out.strip()
            
        mapping = json.loads(clean_out)
        if isinstance(mapping, dict):
            return mapping
        print(f"[WARNING] Reflected Semantic Agent output was not a dictionary, returning previous payload.")
        return previous_payload
    except Exception as e:
        print(f"[WARNING] Failed to parse reflected Semantic Agent output for {component_name}: {output}\nError: {e}")
        return previous_payload
