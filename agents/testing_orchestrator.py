from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

# Add project root to path so 'utils' and other top-level packages import correctly
sys.path.insert(0, str(Path(__file__).parent.parent))

from any_agent import AnyAgent, AgentConfig
from any_agent.serving.a2a.config_a2a import A2AServingConfig

from utils.logging_config import setup_logger
from utils import config

logger = setup_logger(
    "testing-orchestrator",
    log_file=os.path.join(config.LOG_DIR, "testing_orchestrator.log"),
    level=config.LOG_LEVEL,
)


def _get_latest_test_dir(tests_root: Path) -> Path | None:
    if not tests_root.exists():
        return None
    candidates: list[tuple[float, Path]] = []
    for root, dirs, _ in os.walk(tests_root):
        root_p = Path(root)
        if root_p.name.startswith("run_"):
            try:
                if any(f.startswith("test_") and f.endswith(".py") for f in os.listdir(root)):
                    candidates.append((root_p.stat().st_mtime, root_p))
            except OSError:
                pass
    return sorted(candidates, key=lambda x: x[0], reverse=True)[0][1] if candidates else None


async def orchestrate_testing_phase(max_retries: int = 3) -> str:
    """Run the SWE.4 Testing loop (Generator ↔ Tester) until clean or retries exhausted.

    Behavior:
      - Cycle 1: Run Generator (which auto-runs Tester)
      - Cycle >1: Run Generator in reflection mode, then run Tester
      - Stops early when no 'test_feedback.json' remains in latest run

    Returns a human-readable summary including the latest results path.
    """
    repo_root = Path(__file__).parent.parent.resolve()
    tests_root = repo_root / "tests"

    # Import here to avoid import cost when doing health checks
    from agents import test_case_generator as _gen

    last_results_path: Path | None = None
    last_feedback_path: Path | None = None
    last_return_code: int = 0

    for cycle in range(1, int(max_retries) + 1):
        logger.info(f"=== Testing Cycle {cycle}/{max_retries} ===")

        # Ensure the generator sees the cycle number
        os.environ["PIPELINE_CYCLE"] = str(cycle)

        # 1) Run Generator (async)
        try:
            await _gen.main(None, config.DEFAULT_MODEL_ID)
        except SystemExit as e:
            # In case subprocess within generator exits the interpreter
            logger.warning(f"Generator triggered SystemExit: {e}")
        except Exception as e:
            logger.error(f"Generator failed: {e}", exc_info=True)
            raise RuntimeError(f"Generator failed: {e}") from e

        # 2) On reflection cycles, execute Tester explicitly
        if cycle > 1:
            logger.info("Running Tester after reflection...")
            env = os.environ.copy()
            try:
                proc = subprocess.run(
                    [sys.executable, str(repo_root / "agents" / "tester.py")],
                    cwd=str(repo_root),
                    env=env,
                    capture_output=True,
                    text=True,
                )
                last_return_code = proc.returncode
                if proc.stdout:
                    logger.debug(proc.stdout[-2000:])
                if proc.stderr:
                    logger.debug(proc.stderr[-2000:])
            except Exception as e:
                logger.error(f"Tester failed to run: {e}", exc_info=True)
                raise RuntimeError(f"Tester failed to run: {e}") from e

        # 3) Check latest results + feedback
        latest_dir = _get_latest_test_dir(tests_root)
        if not latest_dir:
            raise RuntimeError("No test directory was created under tests/.")

        last_results_path = latest_dir / "results.md"
        last_feedback_path = latest_dir / "test_feedback.json"

        if not last_feedback_path.exists():
            logger.info(f"Pipeline clean. Results: {last_results_path}")
            return (
                "Testing pipeline complete.\n"
                f"  Cycles:            {cycle}\n"
                f"  Results markdown:  {last_results_path}\n"
                f"  Status:            0 Test Errors (clean)"
            )

        logger.info("Feedback detected — continuing loop if retries remain...")

    # If we reach here, retries exhausted and feedback still present
    unresolved = 0
    try:
        with open(last_feedback_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        unresolved = sum(len(v) for v in data.values())
    except Exception:
        unresolved = -1

    return (
        "Testing pipeline concluded with unresolved Test Errors.\n"
        f"  Cycles:            {max_retries}\n"
        f"  Results markdown:  {last_results_path}\n"
        f"  Remaining errors:  {unresolved if unresolved >= 0 else 'Multiple'}\n"
        f"  Feedback file:     {last_feedback_path}"
    )


async def health_check() -> dict:
    """Return basic liveness info for Testing Orchestrator."""
    return {"status": "healthy", "service": "testing-orchestrator", "version": "1.0.0"}


async def main() -> None:
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            logger.warning("OPENAI_API_KEY not found in environment")

        agent = await AnyAgent.create_async(
            agent_framework="tinyagent",
            agent_config=AgentConfig(
                name="testing-orchestrator",
                description="Orchestrates SWE.4 black-box test generation and execution with reflection",
                instructions=(
                    "You are the Testing Orchestrator.\n"
                    "Your ONLY job is to call `orchestrate_testing_phase` when asked.\n"
                    "Return the summary message from that tool."
                ),
                model_id=config.DEFAULT_MODEL_ID,
                api_key=api_key,
                tools=[orchestrate_testing_phase, health_check],
            ),
        )

        cfg = A2AServingConfig(port=config.TESTING_ORCHESTRATOR_PORT, endpoint="/orchestrate-testing")
        handle = await agent.serve_async(cfg)

        logger.info(
            f"Testing Orchestrator listening at http://localhost:{config.TESTING_ORCHESTRATOR_PORT}/orchestrate-testing"
        )

        try:
            await asyncio.Future()  # run forever
        except asyncio.CancelledError:
            logger.info("Shutting down Testing Orchestrator")
        finally:
            await handle.shutdown()

    except Exception as e:
        logger.critical(f"Failed to start Testing Orchestrator: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Testing Orchestrator stopped by user")
