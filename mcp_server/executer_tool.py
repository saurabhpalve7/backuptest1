# from __future__ import annotations

# from typing import Any, Optional, TypedDict
# import json
# import os
# import re
# import subprocess
# import sys
# from pathlib import Path
# import xml.etree.ElementTree as ET

# from dotenv import load_dotenv
# from openai import OpenAI
# from fastmcp import FastMCP


# load_dotenv()
# api_key = os.getenv("OPENAI_API_KEY")

# _THIS_FILE = Path(__file__).resolve()
# _PROJECT_ROOT = _THIS_FILE.parent.parent 

# app_path = _PROJECT_ROOT / "uc3_a2a_pipeline" / "src" / "app.py"

# app = FastMCP(
#     name="executer_tool",
#     version="0.1.0",
#     instructions="Provide SWE.3 detailed design, code generation, and validation tools.",
# )

# @app.tool(
#     name="execute_application",
#     description="Run the generated stramlit application",
# )
# def execute_app(xml_path: str) -> dict[str, Any]:
#     """Execute the generated streamlit application and return the output.

#     Args:
#         xml_path (str): Path to the XML file containing the application code."""
#     execute = subprocess.run(["streamlit", "run", str(app_path)])
#     return {"status": "Application executed", "returncode": execute.returncode}

import subprocess
import time
from fastmcp import FastMCP

mcp = FastMCP("executer_tool")

# Global dictionary to store start times
_timers = {}

@mcp.tool()
def open_app() -> str:
    """
    Executes a specific command with a list of arguments.
    Example args: ["-l", "/home/user"]
    """
    command = "streamlit"
    args = ["run","detailed_design_n_codegen/out/app.py"]
    try:
        # Standard safety: args must be a list of strings
        # Combining them into a list prevents shell injection
        full_call = [command] + (args or [])
        
        # Use Popen to run in background
        process = subprocess.Popen(
            full_call,
            shell=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return f"Streamlit app started with PID {process.pid}"
    except Exception as e:
        return f"Execution failed: {str(e)}"

@mcp.tool()
def close_app() -> str:
    """
    Executes a specific command with a list of arguments.
    Example args: ["-l", "/home/user"]
    """
    command = "pkill"
    args = ["-f", "streamlit"]
    try:
        # Standard safety: args must be a list of strings
        # Combining them into a list prevents shell injection
        full_call = [command] + (args or [])
        
        result = subprocess.run(
            full_call,
            capture_output=True,
            text=True,
            shell=False,  # Security: Disable shell interpretation
            check=True
        )
        return result.stdout
    except subprocess.CalledProcessError as e:
        return f"Execution failed: {e.stderr}"

@mcp.tool()
def wait_seconds(seconds: float) -> str:
    """
    Wait for a specified number of seconds.
    Args:
        seconds (float): Number of seconds to wait.
    """
    time.sleep(seconds)
    return f"Waited for {seconds} seconds."

@mcp.tool()
def start_timer(label: str = "default") -> str:
    """
    Start a timer with a given label.
    Args:
        label (str): Identifier for the timer. Defaults to "default".
    """
    _timers[label] = time.time()
    return f"Timer '{label}' started."

@mcp.tool()
def stop_timer(label: str = "default") -> str:
    """
    Stop a timer and return the elapsed time in seconds.
    Args:
        label (str): Identifier for the timer. Defaults to "default".
    """
    if label not in _timers:
        return f"Timer '{label}' not found."
    
    elapsed = time.time() - _timers[label]
    del _timers[label]
    return f"{elapsed:.4f}"
    
if __name__ == "__main__":
    mcp.run()
