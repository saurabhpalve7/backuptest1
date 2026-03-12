"""Centralized configuration management."""
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()


# Model Configuration
DEFAULT_MODEL_ID = os.getenv("DEFAULT_MODEL_ID", "openai/gpt-5.4-2026-03-05")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "16384"))


# Timeout Configuration (in seconds)
DESIGN_PHASE_TIMEOUT = float(os.getenv("DESIGN_PHASE_TIMEOUT", "600"))  # 10 minutes
ARCHITECT_PHASE_TIMEOUT = float(os.getenv("ARCHITECT_PHASE_TIMEOUT", "600"))  # 10 minutes
CODING_PHASE_TIMEOUT = float(os.getenv("CODING_PHASE_TIMEOUT", "1200"))  # 20 minutes
VALIDATION_PHASE_TIMEOUT = float(os.getenv("VALIDATION_PHASE_TIMEOUT", "600"))  # 10 minutes
TRACEABILITY_PHASE_TIMEOUT = float(os.getenv("TRACEABILITY_PHASE_TIMEOUT", "1200"))  # 20 minutes
FULL_PIPELINE_TIMEOUT = float(os.getenv("FULL_PIPELINE_TIMEOUT", "3600"))  # 1 hour

# Port Configuration
DESIGN_AGENT_PORT = int(os.getenv("DESIGN_AGENT_PORT", "7118"))
ARCHITECT_AGENT_PORT = int(os.getenv("ARCHITECT_AGENT_PORT", "7102"))
VALIDATION_AGENT_PORT = int(os.getenv("VALIDATION_AGENT_PORT", "7103"))
CODEGEN_AGENT_PORT = int(os.getenv("CODEGEN_AGENT_PORT", "7104"))
DESIGN_ORCHESTRATOR_PORT = int(os.getenv("DESIGN_ORCHESTRATOR_PORT", "7106"))
MAIN_ORCHESTRATOR_PORT = int(os.getenv("MAIN_ORCHESTRATOR_PORT", "7108"))
IMPLEMENTATION_ORCHESTRATOR_PORT = int(os.getenv("IMPLEMENTATION_ORCHESTRATOR_PORT", "7109"))
CODER_ORCHESTRATOR_PORT = IMPLEMENTATION_ORCHESTRATOR_PORT  # alias
CODER_VALIDATE_PORT = int(os.getenv("CODER_VALIDATE_PORT", "7110"))
ORC1_PORT = int(os.getenv("ORC1_PORT", "7111"))
TRACE_LLM_AGENT_PORT = int(os.getenv("TRACE_LLM_AGENT_PORT", "7117"))
TESTING_ORCHESTRATOR_PORT = int(os.getenv("TESTING_ORCHESTRATOR_PORT", "7119"))

# URL Configuration
DESIGN_AGENT_URL = os.getenv("DESIGN_AGENT_URL", f"http://localhost:{DESIGN_AGENT_PORT}/design")
ARCHITECT_AGENT_URL = os.getenv("ARCHITECT_AGENT_URL", f"http://localhost:{ARCHITECT_AGENT_PORT}/architect")
VALIDATION_AGENT_URL = os.getenv("VALIDATION_AGENT_URL", f"http://localhost:{VALIDATION_AGENT_PORT}/validate")
CODEGEN_AGENT_URL = os.getenv("CODEGEN_AGENT_URL", f"http://localhost:{CODEGEN_AGENT_PORT}/codegen")
TRACE_LLM_AGENT_URL = os.getenv("TRACE_LLM_AGENT_URL", f"http://localhost:{TRACE_LLM_AGENT_PORT}/trace_llm")
DESIGN_ORCHESTRATOR_URL = os.getenv("DESIGN_ORCHESTRATOR_URL", f"http://localhost:{DESIGN_ORCHESTRATOR_PORT}/orchestrate-design")
IMPLEMENTATION_ORCHESTRATOR_URL = os.getenv("IMPLEMENTATION_ORCHESTRATOR_URL", f"http://localhost:{IMPLEMENTATION_ORCHESTRATOR_PORT}/orchestrate-implementation")
CODER_ORCHESTRATOR_URL = IMPLEMENTATION_ORCHESTRATOR_URL  # alias
CODER_VALIDATE_URL = os.getenv("CODER_VALIDATE_URL", f"http://localhost:{CODER_VALIDATE_PORT}/coder-validate")
ORC1_URL = os.getenv("ORC1_URL", f"http://localhost:{ORC1_PORT}/orc1")
TESTING_ORCHESTRATOR_URL = os.getenv("TESTING_ORCHESTRATOR_URL", f"http://localhost:{TESTING_ORCHESTRATOR_PORT}/orchestrate-testing")

# Path Configuration
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "uc3_a2a_pipeline", "out")
SOURCE_DIR = os.path.join(PROJECT_ROOT, "uc3_a2a_pipeline", "src")
VALIDATION_RULES_PATH = os.path.join(PROJECT_ROOT, "validation_rules", "aspice_swe3_rules.json")

# Allowed base directories for input validation (security)
ALLOWED_INPUT_DIRS = [
    PROJECT_ROOT,
]

# Logging Configuration
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
LOG_DIR = os.path.join(PROJECT_ROOT, "logs")
