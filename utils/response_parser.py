"""Unified response parsing utilities for agent responses."""
import json
import ast
import re
from typing import Any, Optional


def extract_json_from_response(response: Any) -> Optional[dict]:
    """
    Recursively extract JSON dictionary from nested agent responses.
    
    Handles various response formats:
    - Direct dict
    - JSON string
    - Python literal string
    - Nested in 'message', 'result', or 'data' keys
    - Wrapped in code blocks (```json ... ```)
    
    Args:
        response: Agent response in any format
        
    Returns:
        Extracted dict or None if parsing fails
    """
    # Handle None
    if response is None:
        return None
    
    # Handle sets (convert to list first)
    if isinstance(response, set):
        if not response:
            return None
        return extract_json_from_response(list(response)[0])
    
    # Handle objects with message attribute
    if hasattr(response, 'message'):
        return extract_json_from_response(response.message)
    
    # Direct dict - check if it's already the target format
    if isinstance(response, dict):
        # If it's wrapped in a 'result' key (happens with dynamic_aspects in smolagents)
        if 'result' in response and len(response) == 1:
            extracted = response['result']
            if isinstance(extracted, str):
                try:
                    # Attempt to parse the string result as JSON
                    parsed = json.loads(extracted)
                    extracted = parsed
                except (json.JSONDecodeError, ValueError):
                    pass
            # Recursively process the extracted content
            return extract_json_from_response(extracted)

        # If it looks like a validation response, return it
        if "validation_report" in response or "corrected_design_spec" in response:
            return response
        
        # Otherwise, try to extract from common wrapper keys
        for key in ["message", "result", "data"]:
            if key in response:
                extracted = extract_json_from_response(response[key])
                if extracted:
                    return extracted
        
        # If no wrapper found, return the dict itself
        return response
    
    # Handle lists/tuples
    if isinstance(response, (list, tuple)):
        if len(response) > 0:
            return extract_json_from_response(response[0])
        return None
    
    # Handle strings
    if isinstance(response, str):
        cleaned = response.strip()
        
        # Remove markdown code blocks
        if "```" in cleaned:
            cleaned = re.sub(r'```[a-zA-Z]*\n', '', cleaned)
            cleaned = re.sub(r'\n```', '', cleaned)
            cleaned = cleaned.strip()
        
        # Remove quotes
        cleaned = cleaned.strip('"').strip("'")
        
        # Try JSON parsing first (most common)
        if cleaned.startswith('{') or cleaned.startswith('['):
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, (dict, list)):
                    return extract_json_from_response(parsed)
            except (json.JSONDecodeError, ValueError):
                pass  # Try next method
            
            # Try Python literal eval as fallback
            try:
                parsed = ast.literal_eval(cleaned)
                if isinstance(parsed, (dict, list, tuple)):
                    return extract_json_from_response(parsed)
            except (ValueError, SyntaxError):
                pass  # Parsing failed
        
        # If it's just a plain string (e.g., file path), return None
        return None
    
    # Fallback: convert to string
    return None


def extract_path_from_response(response: Any) -> Optional[str]:
    """
    Extract a file path string from agent response.
    
    Args:
        response: Agent response
        
    Returns:
        Extracted path string or None
    """
    # Handle sets
    if isinstance(response, set):
        if not response:
            return None
        return extract_path_from_response(list(response)[0])
    
    # Handle objects with message attribute
    if hasattr(response, 'message'):
        return extract_path_from_response(response.message)
    
    # Handle dicts - look for path in common keys
    if isinstance(response, dict):
        for key in ["result", "message", "path", "file_path"]:
            if key in response:
                extracted = extract_path_from_response(response[key])
                if extracted:
                    return extracted
        return None
    
    # Handle strings
    if isinstance(response, str):
        cleaned = response.strip().strip('"').strip("'")
        
        # Try to parse as JSON first
        if cleaned.startswith('{') and cleaned.endswith('}'):
            try:
                parsed = json.loads(cleaned)
                return extract_path_from_response(parsed)
            except (json.JSONDecodeError, ValueError):
                pass
            
            try:
                parsed = ast.literal_eval(cleaned)
                return extract_path_from_response(parsed)
            except (ValueError, SyntaxError):
                pass
        
        # If it looks like a path, return it
        if '/' in cleaned or '\\' in cleaned or cleaned.endswith('.json'):
            return cleaned
        
        return cleaned
    
    # Fallback
    return str(response) if response else None
