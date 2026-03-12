from __future__ import annotations

import argparse
import os
from typing import Tuple

import anyio
import litellm
from dotenv import load_dotenv

from any_agent import AnyAgent, AgentConfig
from any_agent.tools.a2a import a2a_tool_async
from any_agent.config import MCPStdio
from any_agent.serving.a2a.config_a2a import A2AServingConfig
from utils import config
from utils.mlflow_utils import build_agent_callbacks

# =====================================================
# CONFIG
# =====================================================

DEFAULT_TIMEOUT = 300.0
DEFAULT_MODEL = config.DEFAULT_MODEL_ID
DEFAULT_PROMPT = "Apply given fixes."
DEFAULT_PORT = 8001

load_dotenv()
litellm.drop_params = True

api_key = os.getenv("OPENAI_API_KEY")

workspace_folder = os.path.join(config.PROJECT_ROOT, "uc3_a2a_pipeline")
CONVERSATION_LOG_DIR = os.path.join(config.LOG_DIR, "conversations")
CONVERSATION_LOG_PATH = os.path.join(CONVERSATION_LOG_DIR, "implementer_conversations.jsonl")


# =====================================================
# IMPLEMENTER AGENT
# =====================================================

async def run_implementer(
    prompt: str,
    model_id: str = DEFAULT_MODEL,
    port: int = DEFAULT_PORT,
) -> Tuple[AnyAgent, A2AServingConfig]:

    # ---------- Context7 ----------
    mcp_context7 = MCPStdio(
        command="npx",
        args=["-y", "@upstash/context7-mcp@latest"],
        tools=["resolve_library_id", "query_docs"],
        client_session_timeout_seconds=1200,
    )

    # ---------- Filesystem ----------
    read_write = MCPStdio(
        command="npx",
        args=[
            "-y",
            "@modelcontextprotocol/server-filesystem",
            workspace_folder,
        ],
        tools=[
            "list_directory",
            "read_text_file",
            "write_file",
            "edit_file",
            "create_directory",
            "directory_tree",
            "read_multiple_files",
        ],
        client_session_timeout_seconds=1200,
    )

    # ---------- Sequential thinking ----------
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
    # PATCH MODE INSTRUCTIONS (CRITICAL)
    # =====================================================

    instructions = """
You are a STRICT patch implementation agent.

CORE RULES:

1. INPUT contains fixes[].
2. APPLY ONLY fixes listed.
3. DO NOT redesign architecture.
4. DO NOT refactor unrelated code.
5. DO NOT rewrite entire files unless required.

PATCH MODE:

- Open file.
- Apply minimal edit.
- Preserve all existing logic.
- Keep imports stable.

IMPORTANT:

- Never re-apply previously fixed logic.
- Never change UI layout unless explicitly requested.
- Never add new features.

Execution Contract:
DO NOT use relative imports requiring package execution.
Use absolute imports only.

OUTPUT:

Return short summary of applied fixes.
"""

    config = AgentConfig(
        model_id=model_id,
        instructions=instructions,
        description="strict patch implementer",
        name="implementer_agent",
        api_key=api_key,
        output_type=None,
        callbacks=build_agent_callbacks("implementer_agent", CONVERSATION_LOG_PATH),
        tools=[mcp_context7, read_write, sequential_thinking],
    )

    agent = await AnyAgent.create_async(
        agent_framework="smolagents",
        agent_config=config,
    )

    serving = A2AServingConfig(
        port=port,
        endpoint="/implementer_agent",
    )

    return agent, serving


# =====================================================
# ARG PARSER
# =====================================================

def build_parser():
    parser = argparse.ArgumentParser(description="Implementer agent")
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
        agent, cfg = await run_implementer(
            prompt=prompt,
            model_id=model,
            port=port,
        )

        handle = await agent.serve_async(cfg)

        url = f"http://{cfg.host}:{handle.port}{cfg.endpoint}"
        print(f"Implementer agent listening at {url}")

        if not run_server:

            call_implementer = await a2a_tool_async(
                url=url,
                toolname="call_implementer",
                http_kwargs={"timeout": 1200.0},
            )

            print("Sending prompt...")
            response = await call_implementer(prompt)

            print("Implementation Output:")
            print(response)
            return

        await anyio.sleep_forever()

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
