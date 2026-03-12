from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from any_agent.callbacks import Callback, get_default_callbacks

try:
    import mlflow
    MLFLOW_AVAILABLE = True
except Exception:  # pragma: no cover - best-effort dependency
    mlflow = None
    MLFLOW_AVAILABLE = False

MLFLOW_TRACKING_URI = os.getenv("MLFLOW_TRACKING_URI")
MLFLOW_EXPERIMENT_NAME = os.getenv("MLFLOW_EXPERIMENT_NAME", "uc3_agents")
MODEL_PRICING_JSON = os.getenv("MODEL_PRICING_JSON")
MODEL_PRICING_USD_PER_1K_PROMPT = os.getenv("MODEL_PRICING_USD_PER_1K_PROMPT")
MODEL_PRICING_USD_PER_1K_COMPLETION = os.getenv("MODEL_PRICING_USD_PER_1K_COMPLETION")

CODE_FILE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".scss", ".json", ".yml", ".yaml", ".md", ".txt"
}

_LAST_AGENT_USAGE: Dict[str, Dict[str, int]] = {}
_ACTIVE_RUNS: Dict[str, str] = {}


def ensure_log_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def append_jsonl(path: str, record: dict) -> None:
    ensure_log_dir(str(Path(path).parent))
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=True) + "\n")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: str, payload: object) -> None:
    ensure_log_dir(str(Path(path).parent))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=True, indent=2)


def init_mlflow() -> None:
    if not MLFLOW_AVAILABLE:
        return
    if MLFLOW_TRACKING_URI:
        mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
    mlflow.set_experiment(MLFLOW_EXPERIMENT_NAME)


def _get_or_create_run_id(run_name: str | None = None) -> str | None:
    if not MLFLOW_AVAILABLE:
        return None
    init_mlflow()
    env_run_id = os.getenv("MLFLOW_RUN_ID")
    if env_run_id:
        return env_run_id

    resolved_name = run_name or os.getenv("MLFLOW_RUN_NAME") or "uc3_agents_session"
    if resolved_name in _ACTIVE_RUNS:
        return _ACTIVE_RUNS[resolved_name]

    if run_name is None and mlflow.active_run() is not None:
        return mlflow.active_run().info.run_id

    with mlflow.start_run(run_name=resolved_name) as run:
        _ACTIVE_RUNS[resolved_name] = run.info.run_id
    return _ACTIVE_RUNS[resolved_name]


def _load_pricing_for_model(model: str | None) -> Tuple[float, float]:
    """Return (prompt_rate, completion_rate) in USD per 1K tokens."""
    if MODEL_PRICING_JSON:
        try:
            data = json.loads(MODEL_PRICING_JSON)
            if isinstance(data, dict) and model and model in data:
                entry = data.get(model, {})
                prompt_rate = float(entry.get("prompt", 0.0))
                completion_rate = float(entry.get("completion", 0.0))
                return prompt_rate, completion_rate
        except Exception:
            pass

    prompt_rate = float(MODEL_PRICING_USD_PER_1K_PROMPT or 0.0)
    completion_rate = float(MODEL_PRICING_USD_PER_1K_COMPLETION or 0.0)
    return prompt_rate, completion_rate


def _compute_costs(usage: Dict[str, int], model: str | None) -> Dict[str, float]:
    prompt_rate, completion_rate = _load_pricing_for_model(model)
    if prompt_rate == 0.0 and completion_rate == 0.0:
        return {}
    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)
    cost_prompt = (prompt_tokens / 1000.0) * prompt_rate
    cost_completion = (completion_tokens / 1000.0) * completion_rate
    return {
        "cost_prompt_usd": cost_prompt,
        "cost_completion_usd": cost_completion,
        "cost_total_usd": cost_prompt + cost_completion,
    }


def log_mlflow_tokens(
    usage: Dict[str, int],
    context: Dict[str, str] | None = None,
    run_name: str | None = None,
) -> None:
    if not (MLFLOW_AVAILABLE and usage):
        return
    run_id = _get_or_create_run_id(run_name=run_name)
    if not run_id:
        return
    with mlflow.start_run(run_id=run_id):
        if context:
            for key, value in context.items():
                mlflow.set_tag(key, value)
        mlflow.log_metric("input_tokens", usage.get("prompt_tokens", 0))
        mlflow.log_metric("output_tokens", usage.get("completion_tokens", 0))
        mlflow.log_metric("total_tokens", usage.get("total_tokens", 0))
        model = context.get("model") if context else None
        costs = _compute_costs(usage, model)
        for key, value in costs.items():
            mlflow.log_metric(key, value)


def log_mlflow_artifact(
    file_path: str,
    artifact_path: str | None = None,
    context: Dict[str, str] | None = None,
    run_name: str | None = None,
) -> None:
    if not MLFLOW_AVAILABLE:
        return
    if not file_path or not Path(file_path).exists():
        return
    run_id = _get_or_create_run_id(run_name=run_name)
    if not run_id:
        return
    with mlflow.start_run(run_id=run_id):
        if context:
            for key, value in context.items():
                mlflow.set_tag(key, value)
        mlflow.log_artifact(str(file_path), artifact_path=artifact_path)


def log_mlflow_performance(
    duration_ms: float,
    status: str,
    context: Dict[str, str] | None = None,
    run_name: str | None = None,
) -> None:
    if not MLFLOW_AVAILABLE:
        return
    run_id = _get_or_create_run_id(run_name=run_name)
    if not run_id:
        return
    with mlflow.start_run(run_id=run_id):
        if context:
            for key, value in context.items():
                mlflow.set_tag(key, value)
        mlflow.log_metric("duration_ms", float(duration_ms))
        mlflow.log_metric("duration_s", float(duration_ms) / 1000.0)
        mlflow.log_metric("success", 1.0 if status == "success" else 0.0)


def extract_code_blocks(text: str) -> List[str]:
    if not text:
        return []
    matches = re.findall(r"```(?:[a-zA-Z0-9_+-]+)?\n(.*?)```", text, flags=re.DOTALL)
    return [m.strip() for m in matches if m.strip()]


def collect_generated_files(base_dir: str, since_ts: float) -> Dict[str, str]:
    base_path = Path(base_dir)
    if not base_path.exists():
        return {}
    collected: Dict[str, str] = {}
    for path in base_path.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() not in CODE_FILE_EXTENSIONS:
            continue
        try:
            if path.stat().st_mtime < since_ts:
                continue
            collected[str(path)] = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
    return collected


def get_last_usage(agent_name: str) -> Dict[str, int] | None:
    return _LAST_AGENT_USAGE.get(agent_name)


def _extract_usage(response: Any) -> Dict[str, int] | None:
    usage = getattr(response, "usage", None)
    if usage is None:
        return None
    if isinstance(usage, dict):
        prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens") or 0
        completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens") or 0
        total_tokens = usage.get("total_tokens") or (prompt_tokens + completion_tokens)
        return {
            "prompt_tokens": int(prompt_tokens),
            "completion_tokens": int(completion_tokens),
            "total_tokens": int(total_tokens),
        }
    prompt_tokens = getattr(usage, "prompt_tokens", None) or getattr(usage, "input_tokens", 0)
    completion_tokens = getattr(usage, "completion_tokens", None) or getattr(usage, "output_tokens", 0)
    total_tokens = getattr(usage, "total_tokens", None)
    if total_tokens is None:
        total_tokens = int(prompt_tokens) + int(completion_tokens)
    return {
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "total_tokens": int(total_tokens),
    }


def _extract_usage_from_trace(trace: Any) -> Dict[str, int] | None:
    if trace is None:
        return None
    try:
        tokens = trace.tokens
        return {
            "prompt_tokens": int(tokens.input_tokens),
            "completion_tokens": int(tokens.output_tokens),
            "total_tokens": int(tokens.total_tokens),
        }
    except Exception:
        return None


class AgentUsageCallback(Callback):
    def __init__(self, agent_name: str, conversation_log_path: str) -> None:
        self.agent_name = agent_name
        self.conversation_log_path = conversation_log_path

    def after_llm_call(self, context, *args, **kwargs):  # type: ignore[override]
        response = args[0] if args else None
        if response is None:
            return context
        usage = _extract_usage(response)
        usage_fallback = False
        if usage is None:
            trace = getattr(context, "trace", None)
            usage = _extract_usage_from_trace(trace)
            usage_fallback = usage is not None
        if usage:
            _LAST_AGENT_USAGE[self.agent_name] = usage
        model = getattr(response, "model", None) or (kwargs.get("model") if isinstance(kwargs, dict) else None)
        if model is None:
            model = getattr(context, "model", None)
            if model is None and isinstance(context, dict):
                model = context.get("model")
        record = {
            "event": "llm_call_success",
            "timestamp": utc_now_iso(),
            "agent": self.agent_name,
            "model": model,
            "usage": usage,
            "usage_fallback": usage_fallback,
        }
        append_jsonl(self.conversation_log_path, record)
        if usage:
            log_mlflow_tokens(
                usage,
                context={"model": str(model or ""), "agent": self.agent_name},
                run_name=self.agent_name,
            )
        latency_ms = (
            getattr(response, "response_ms", None)
            or getattr(response, "latency_ms", None)
            or getattr(response, "latency", None)
        )
        if latency_ms is not None:
            try:
                log_mlflow_performance(
                    float(latency_ms),
                    status="success",
                    context={"model": str(model or ""), "agent": self.agent_name, "scope": "llm"},
                    run_name=self.agent_name,
                )
            except Exception:
                pass
        return context


class AgentConversationCallback(Callback):
    def __init__(self, agent_name: str, conversation_log_path: str) -> None:
        self.agent_name = agent_name
        self.conversation_log_path = conversation_log_path

    def after_agent_invocation(self, context, *args, **kwargs):  # type: ignore[override]
        trace = getattr(context, "trace", None)
        if trace is None:
            return context
        usage = None
        try:
            tokens = trace.tokens
            usage = {
                "prompt_tokens": int(tokens.input_tokens),
                "completion_tokens": int(tokens.output_tokens),
                "total_tokens": int(tokens.total_tokens),
            }
        except Exception:
            usage = None
        try:
            messages = trace.spans_to_messages()
        except Exception:
            messages = []
        record = {
            "event": "conversation",
            "timestamp": utc_now_iso(),
            "agent": self.agent_name,
            "messages": [m.model_dump() if hasattr(m, "model_dump") else m for m in messages],
            "final_output": trace.final_output,
        }
        append_jsonl(self.conversation_log_path, record)
        if usage and not _LAST_AGENT_USAGE.get(self.agent_name):
            _LAST_AGENT_USAGE[self.agent_name] = usage
            log_mlflow_tokens(
                usage,
                context={"agent": self.agent_name},
                run_name=self.agent_name,
            )
        log_mlflow_artifact(
            self.conversation_log_path,
            artifact_path="conversations",
            context={"agent": self.agent_name, "event": "conversation"},
            run_name=self.agent_name,
        )
        return context


def build_agent_callbacks(agent_name: str, conversation_log_path: str) -> List[Callback]:
    callbacks = get_default_callbacks()
    callbacks.append(AgentUsageCallback(agent_name, conversation_log_path))
    callbacks.append(AgentConversationCallback(agent_name, conversation_log_path))
    return callbacks


def log_task_event(
    agent_name: str,
    conversation_log_path: str,
    status: str,
    prompt: str,
    response: str | None = None,
    error: str | None = None,
    usage: Dict[str, int] | None = None,
    code_blocks: List[str] | None = None,
    generated_files: Dict[str, str] | None = None,
    extra: Dict[str, str] | None = None,
) -> None:
    record = {
        "event": "task",
        "timestamp": utc_now_iso(),
        "agent": agent_name,
        "prompt": prompt,
        "status": status,
        "response": response,
        "error": error,
        "usage": usage,
        "code_blocks": code_blocks,
        "generated_files": generated_files,
        "extra": extra,
    }
    append_jsonl(conversation_log_path, record)

    # Persist task-level artifacts for MLflow visibility.
    ts_safe = record["timestamp"].replace(":", "").replace("+", "Z")
    base_dir = Path(conversation_log_path).parent
    if code_blocks:
        code_blocks_path = base_dir / "artifacts" / "code_blocks" / f"{agent_name}_{ts_safe}.json"
        write_json(
            str(code_blocks_path),
            {
                "agent": agent_name,
                "timestamp": record["timestamp"],
                "status": status,
                "prompt": prompt,
                "code_blocks": code_blocks,
            },
        )
        log_mlflow_artifact(
            str(code_blocks_path),
            artifact_path="code_blocks",
            context={"agent": agent_name, "event": "code_blocks"},
            run_name=agent_name,
        )
    if generated_files:
        generated_files_path = base_dir / "artifacts" / "generated_files" / f"{agent_name}_{ts_safe}.json"
        write_json(
            str(generated_files_path),
            {
                "agent": agent_name,
                "timestamp": record["timestamp"],
                "status": status,
                "prompt": prompt,
                "generated_files": generated_files,
            },
        )
        log_mlflow_artifact(
            str(generated_files_path),
            artifact_path="generated_files",
            context={"agent": agent_name, "event": "generated_files"},
            run_name=agent_name,
        )
