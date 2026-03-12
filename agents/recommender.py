from __future__ import annotations

import argparse
import os
from typing import Tuple

import anyio
import litellm
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

from any_agent import AnyAgent, AgentConfig
from any_agent.tools.a2a import a2a_tool_async
from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig


# =====================================================
# CONFIG
# =====================================================
from utils import config
from utils.mlflow_utils import build_agent_callbacks
DEFAULT_TIMEOUT = 300.0
DEFAULT_MODEL = config.DEFAULT_MODEL_ID
DEFAULT_PROMPT = "Analyze codebase and write recommendations."
DEFAULT_PORT = 8000

load_dotenv()
litellm.drop_params = True

api_key = os.getenv("OPENAI_API_KEY")
workspace_folder = os.path.join(config.PROJECT_ROOT, "uc3_a2a_pipeline")
CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "recommender_conversations.jsonl")


# =====================================================
# SAFE OUTPUT MODEL (VERY RELAXED)
# =====================================================

class RecommendationOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str = "ok"
    message: str = "recommendation written"


# =====================================================
# AGENT CREATION
# =====================================================

async def run_recommender(
    prompt: str,
    model_id: str = DEFAULT_MODEL,
    port: int = DEFAULT_PORT,
) -> Tuple[AnyAgent, A2AServingConfig]:

    mcp_context7 = MCPStdio(
        command="npx",
        args=["-y", "@upstash/context7-mcp@latest"],
        tools=["resolve_library_id", "query_docs"],
        client_session_timeout_seconds=1200,
    )

    read_write = MCPStdio(
        command="npx",
        args=[
            "-y",
            "@modelcontextprotocol/server-filesystem",
            workspace_folder,
        ],
        tools=[
            "list_directory",
            "list_allowed_directories",
            "read_text_file",
            "write_file",
            "create_directory",
            "directory_tree",
            "read_multiple_files",
        ],
        client_session_timeout_seconds=1200,
    )

    sequential_thinking = MCPStdio(
        command="npx",
        args=[
            "-y",
            "@modelcontextprotocol/server-sequential-thinking",
            workspace_folder,
        ],
        client_session_timeout_seconds=1200,
    )

    # =====================================================
    # NEW STABLE INSTRUCTIONS
    # =====================================================

    out_dir = os.path.join(workspace_folder, "out")

    instructions = f"""
You are a code analysis agent.

Your job:

1. Analyze ONLY Python files under:

{out_dir}

2. Detect issues preventing:
   - tests passing
   - streamlit UI responsiveness
   - runnable architecture

IMPORTANT:

DO NOT output JSON.

Instead:

WRITE your recommendations into this file:

out/recommendation.md

FORMAT:

# Recommendation Report

## Quality Score
<number 0-100>

## Summary
<short summary>

## Fixes

### Fix 1
File:
Action:
Reason:
Instruction:

RULES:
- NEVER output markdown as response.
- ONLY write file using write_file tool.
- After writing file, simply respond:

{{"status":"ok","message":"recommendation written"}}

When analyzing fixes:

IMPORT STYLE (MANDATORY): FLAT IMPORTS ONLY
- All recommendations MUST standardize imports in out/ to use flat (non-relative) imports.
    - Allowed: "from arithmetic_engine import ArithmeticEngine", "from models import Operator".
    - Forbidden: any relative imports ("from .x import y", "from ..x import y").
    - Forbidden: any repository-qualified imports from out/ ("from uc3_a2a_pipeline.out.x import y", "from out.x import y").

- If you find relative imports like "from .x import y" in out/, you MUST emit a Fix block with explicit file + instruction to replace them with flat imports.
- If you find "from uc3_a2a_pipeline.out" or "from out." imports in out/, you MUST emit a Fix block with explicit file + instruction to replace them with flat imports.
- Always include at least one concrete Fix block for any import issue you detect.
"""
    

    config = AgentConfig(
        model_id=model_id,
        instructions=instructions,
        description="stable recommendation agent",
        name="recommendation_agent",
        api_key=api_key,
        output_type=RecommendationOutput,   # VERY SAFE MODEL
        callbacks=build_agent_callbacks("recommendation_agent", CONVERSATION_LOG_PATH),
        tools=[mcp_context7, read_write, sequential_thinking],
    )

    agent = await AnyAgent.create_async(
        agent_framework="smolagents",
        agent_config=config,
    )

    serving = A2AServingConfig(
        port=port,
        endpoint="/recommendation_agent",
    )

    return agent, serving


# =====================================================
# ARG PARSER
# =====================================================

def build_parser():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--server", action="store_true")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    return parser


# =====================================================
# MAIN
# =====================================================

async def main(
    port: int = DEFAULT_PORT,
    model: str = DEFAULT_MODEL,
    run_server: bool = True,
    prompt: str = DEFAULT_PROMPT,
    timeout: float = DEFAULT_TIMEOUT,
):

    agent = None
    handle = None

    try:
        agent, cfg = await run_recommender(
            prompt=prompt,
            model_id=model,
            port=port,
        )

        handle = await agent.serve_async(cfg)

        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        print(f"Recommendation agent listening at {url}")

        if not run_server:

            call_recommender = await a2a_tool_async(
                url=url,
                toolname="call_recommender",
                http_kwargs={"timeout": 1200.0},
            )

            response = await call_recommender(prompt)
            print(response)
            return

        await anyio.sleep_forever()

    except KeyboardInterrupt:
        pass

    finally:
        if handle:
            await handle.shutdown()

        if agent:
            for client in agent._mcp_clients:
                await client.disconnect()


# =====================================================
# ENTRYPOINT
# =====================================================

if __name__ == "__main__":
    parser = build_parser()
    args = parser.parse_args()

    anyio.run(
        main,
        args.port,
        args.model,
        args.server,
        args.prompt,
        args.timeout,
    )
