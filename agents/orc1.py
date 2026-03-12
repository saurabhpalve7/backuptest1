from __future__ import annotations

import argparse
import json
import hashlib
import os
import pathlib
import re
import subprocess
import time
import sys

import anyio
from any_agent import AnyAgent
from any_agent.config import AgentConfig, AgentFramework
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from any_agent.tools.a2a import a2a_tool_async
from any_agent.tracing.attributes import GenAI
from any_agent.tracing.agent_trace import AgentTrace
from a2a.types import TaskState
from any_agent.serving.a2a.envelope import _DefaultBody, _create_a2a_envelope

# Add project root to path
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from utils import config
from utils.logging_config import setup_logger


# =====================================================
# CONFIG
# =====================================================

RECOMMENDER_URL = "http://localhost:8000/recommendation_agent"
IMPLEMENTER_URL = "http://localhost:8001/implementer_agent"

ORC1_PORT = config.ORC1_PORT
ORC1_ENDPOINT = "/orc1"

MAX_ITERS = 5

PIPELINE_DIR = pathlib.Path(config.PROJECT_ROOT) / "uc3_a2a_pipeline"
OUT_DIR = PIPELINE_DIR / "out"

REC_FILE = OUT_DIR / "recommendation.md"
STATE_FILE = OUT_DIR / "implemented_fixes.json"

APP_FILE = OUT_DIR / "app.py"

logger = setup_logger(
    "orc1",
    log_file=os.path.join(config.LOG_DIR, "orc1.log"),
    level=config.LOG_LEVEL,
)

# =====================================================
# STATE MANAGEMENT
# =====================================================

def load_state():
    if not STATE_FILE.exists():
        return set()

    try:
        return set(json.loads(STATE_FILE.read_text()))
    except Exception:
        return set()


def save_state(state):
    STATE_FILE.write_text(json.dumps(list(state), indent=2))


def make_signature(file: str, instruction: str) -> str:
    raw = f"{file.strip()}::{instruction.strip()}"
    return hashlib.sha1(raw.encode()).hexdigest()


# =====================================================
# TESTERS
# =====================================================

def _rewrite_out_imports() -> int:
    """
    Deterministically replace `from out.` imports inside out/ with local imports.
    Returns number of files modified.
    """
    updated = 0
    for path in OUT_DIR.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8")
        except Exception:
            continue
        new = text.replace("from out.", "from ")
        if new != text:
            try:
                path.write_text(new, encoding="utf-8")
                updated += 1
            except Exception:
                continue
    return updated

def run_pytest():
    try:
        tests_dir = OUT_DIR / "tests"
        r = subprocess.run(
            ["pytest", str(tests_dir)],
            capture_output=True,
            text=True,
            timeout=120,
            cwd=config.PROJECT_ROOT,
        )

        return {
            "status": "pass" if r.returncode == 0 else "fail",
            "stdout": r.stdout,
            "stderr": r.stderr,
        }

    except Exception as e:
        return {"status": "fail", "stderr": str(e)}


def run_ui_smoke():
    """
    Safe Streamlit smoke test that avoids zombie processes.
    """

    try:
        proc = subprocess.Popen(
            [
                "streamlit",
                "run",
                str(APP_FILE),
                "--server.headless",
                "true",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=config.PROJECT_ROOT,
        )

        time.sleep(5)

        proc.terminate()
        proc.wait(timeout=5)

        return {"status": "pass"}

    except Exception as e:
        return {"status": "fail", "stderr": str(e)}


# =====================================================
# PARSE recommendation.md
# =====================================================

def parse_recommendation():

    if not REC_FILE.exists():
        logger.info("recommendation.md not found")
        return []

    text = REC_FILE.read_text(encoding="utf-8", errors="ignore")

    fixes = []

    pattern = r"###\s*Fix\s*#?\s*\d+.*?(?=###\s*Fix\s*#?\s*\d+|$)"
    matches = re.finditer(pattern, text, re.DOTALL)

    for m in matches:

        block = m.group(0)

        file_match = re.search(r"File:\s*(.*)", block)
        instruction_match = re.search(
            r"Instruction:\s*(.*)",
            block,
            re.DOTALL,
        )

        if not (file_match and instruction_match):
            continue

        fixes.append(
            {
                "file": file_match.group(1).strip(),
                "action": "edit",
                "instruction": instruction_match.group(1).strip(),
            }
        )

    logger.info("Parsed %s fixes", len(fixes))
    return fixes


# =====================================================
# MAIN LOOP
# =====================================================

async def run_orc1_loop(max_iters: int = MAX_ITERS) -> dict:

    start_time = time.time()

    logger.info("Connecting agents")

    recommender = await a2a_tool_async(
        RECOMMENDER_URL,
        toolname="recommendation_agent",
        http_kwargs={"timeout": 1200},
    )

    implementer = await a2a_tool_async(
        IMPLEMENTER_URL,
        toolname="implementer_agent",
        http_kwargs={"timeout": 1200},
    )

    logger.info("Agents connected")

    applied = load_state()

    applied_fixes = 0
    previous_errors = None
    progress_stalls = 0

    last_py = None
    last_ui = None

    final_status = "max_iters"
    iterations_run = 0

    for i in range(max_iters):

        iterations_run += 1

        logger.info("ITERATION %s", i)

        last_py = run_pytest()
        last_ui = run_ui_smoke()

        if last_py["status"] == "pass" and last_ui["status"] == "pass":

            final_status = "passed"
            logger.info("All tests passed")
            break

        current_errors = (
            last_py.get("stderr"),
            last_ui.get("stderr"),
        )

        if current_errors == previous_errors:
            progress_stalls += 1
            logger.info("No progress detected (%s)", progress_stalls)
        else:
            progress_stalls = 0

        previous_errors = current_errors

        # Deterministic guardrail: fix `from out.` imports if present
        updated_files = _rewrite_out_imports()
        if updated_files:
            logger.info("Rewrote imports in %s file(s)", updated_files)
            continue

        debug_payload = json.dumps(
            {"pytest": last_py, "ui": last_ui},
            indent=2,
        )

        logger.info("Calling recommender")

        await recommender(debug_payload)

        await anyio.sleep(0.5)

        fixes = parse_recommendation()

        if not fixes:

            final_status = "no_fixes"
            logger.info("No fixes produced")
            if progress_stalls >= 2:
                break
            continue

        new_fixes = []

        for f in fixes:

            sig = make_signature(
                f["file"],
                f["instruction"],
            )

            if sig not in applied:

                new_fixes.append(f)
                applied.add(sig)

        if not new_fixes:

            final_status = "no_new_fixes"
            logger.info("No new fixes")
            if progress_stalls >= 2:
                break
            continue

        payload = {
            "quality_score": 0,
            "done": False,
            "summary": "incremental fixes",
            "fixes": new_fixes,
        }

        logger.info("Applying %s fixes", len(new_fixes))

        await implementer(json.dumps(payload))

        applied_fixes += len(new_fixes)

        save_state(applied)

    elapsed_ms = (time.time() - start_time) * 1000

    result = {
        "status": final_status,
        "iterations_run": iterations_run,
        "applied_fixes": applied_fixes,
        "pytest": last_py,
        "ui_smoke": last_ui,
        "elapsed_ms": elapsed_ms,
    }

    logger.info("Finished with status: %s", final_status)

    return result


# =====================================================
# DETERMINISTIC ORC1 AGENT
# =====================================================

class DeterministicOrc1Agent(AnyAgent):

    def __init__(self, config: AgentConfig):

        super().__init__(config)
        self.clients = {}

    @property
    def framework(self) -> AgentFramework:
        return AgentFramework.TINYAGENT

    async def _load_agent(self):

        self._tools = []

    async def _run_async(self, prompt: str = "", **kwargs):

        max_iters = kwargs.get("max_iters", MAX_ITERS)

        result = await run_orc1_loop(max_iters=max_iters)

        return json.dumps(result, indent=2)

    async def run_async(self, prompt: str, **kwargs):
        result_json = await self._run_async(prompt, **kwargs)

        trace = AgentTrace()
        with self._tracer.start_as_current_span("call_llm") as span:
            span.set_attribute(GenAI.OPERATION_NAME, "call_llm")
            span.set_attribute(
                GenAI.INPUT_MESSAGES,
                json.dumps([{"role": "user", "content": prompt or ""}]),
            )
            span.set_attribute(GenAI.OUTPUT, result_json)
        trace.add_span(span)

        output_type = self.config.output_type
        if output_type is None:
            output_type = _create_a2a_envelope(_DefaultBody)
        try:
            envelope = output_type(
                task_status=TaskState.completed,
                data={"result": result_json},
            )
        except Exception:
            envelope = output_type(
                task_status=TaskState.completed,
                data=result_json,
            )

        trace.final_output = envelope
        return trace

    async def update_output_type_async(self, output_type):

        self.config.output_type = output_type

    async def call_model(self, **kwargs):

        raise RuntimeError(
            "DeterministicOrc1Agent does not call an LLM"
        )


# =====================================================
# MAIN SERVER
# =====================================================

async def main(run_server=True, port=ORC1_PORT, max_iters=MAX_ITERS):

    agent = DeterministicOrc1Agent(
        AgentConfig(
            name="orc1",
            description="Deterministic ORC1 loop executor",
            instructions="Execute ORC1 loop",
            model_id="deterministic/orc1",
        )
    )

    await agent._load_agent()

    cfg = A2AServingConfig(
        port=port,
        endpoint=ORC1_ENDPOINT,
    )

    handle = await agent.serve_async(cfg)

    logger.info(
        "ORC1 listening at http://localhost:%s%s",
        port,
        ORC1_ENDPOINT,
    )

    if not run_server:
        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        call_orc1 = await a2a_tool_async(
            url=url,
            toolname="call_orc1",
            http_kwargs={"timeout": 1200.0},
        )
        response = await call_orc1(json.dumps({"max_iters": max_iters}))
        print(response)
        await handle.shutdown()

    else:

        try:
            await anyio.sleep_forever()

        except KeyboardInterrupt:

            pass

        finally:

            await handle.shutdown()


# =====================================================
# CLI ENTRY
# =====================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--server",
        action="store_true",
        help="Run as server",
    )

    parser.add_argument(
        "--run",
        action="store_true",
        help="Run once via client call (like coder client mode)",
    )

    parser.add_argument(
        "--port",
        type=int,
        default=ORC1_PORT,
    )

    parser.add_argument(
        "--max-iters",
        type=int,
        default=MAX_ITERS,
    )

    args = parser.parse_args()

    run_server = args.server or not args.run

    try:

        anyio.run(
            main,
            run_server,
            args.port,
            args.max_iters,
        )

    except KeyboardInterrupt:

        pass
