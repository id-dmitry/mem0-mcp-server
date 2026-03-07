#!/usr/bin/env python3
"""mem0 MCP SSE Server — wraps mem0 REST API for use with any MCP client."""

from __future__ import annotations

import os
from typing import Any

import httpx
import uvicorn
from mcp.server import Server
from mcp.server.sse import SseServerTransport
from mcp.types import TextContent, Tool
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

MEM0_API_URL: str = os.environ.get("MEM0_API_URL", "http://mem0:8080").rstrip("/")
MEM0_USER_ID: str = os.environ.get("MEM0_USER_ID", "user")
PORT: int = int(os.environ.get("PORT", "8000"))


def build_tools() -> list[Tool]:
    """Return the list of MCP tools exposed by this server."""
    return [
        Tool(
            name="add_memory",
            description=(
                "Save information to long-term memory. "
                "Use when user says 'remember', 'save', 'note' or shares important facts/preferences."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "Text content to remember"},
                    "user_id": {"type": "string", "description": "User ID (overrides default)"},
                    "metadata": {
                        "type": "object",
                        "description": 'Optional metadata, e.g. {"category": "preference"}. '
                        "Categories: preference, project, decision, note, server, task",
                    },
                },
                "required": ["content"],
            },
        ),
        Tool(
            name="search_memory",
            description="Search memories by semantic similarity. Use at session start or when context is needed.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Natural language search query"},
                    "user_id": {"type": "string", "description": "User ID (overrides default)"},
                    "limit": {"type": "integer", "description": "Max number of results (default: 10)"},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="get_memories",
            description="Get all stored memories for a user.",
            inputSchema={
                "type": "object",
                "properties": {
                    "user_id": {"type": "string", "description": "User ID (overrides default)"},
                },
            },
        ),
        Tool(
            name="delete_memory",
            description="Delete a specific memory by its ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "memory_id": {"type": "string", "description": "Memory ID to delete"},
                },
                "required": ["memory_id"],
            },
        ),
    ]


async def execute_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    mem0_url: str,
    default_user_id: str,
) -> list[TextContent]:
    """Execute a named tool against the mem0 REST API."""
    uid: str = arguments.get("user_id") or default_user_id

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            if name == "add_memory":
                resp = await client.post(
                    f"{mem0_url}/memories",
                    json={
                        "messages": arguments["content"],
                        "user_id": uid,
                        "metadata": arguments.get("metadata"),
                    },
                )
                resp.raise_for_status()
                return [TextContent(type="text", text="Memory saved successfully.")]

            elif name == "search_memory":
                resp = await client.post(
                    f"{mem0_url}/memories/search",
                    json={
                        "query": arguments["query"],
                        "user_id": uid,
                        "limit": arguments.get("limit", 10),
                    },
                )
                resp.raise_for_status()
                results: list[dict[str, Any]] = resp.json().get("results", [])
                if not results:
                    return [TextContent(type="text", text="No relevant memories found.")]
                lines = [f"- [{r['id']}] {r['memory']}" for r in results]
                return [TextContent(type="text", text="Found memories:\n" + "\n".join(lines))]

            elif name == "get_memories":
                resp = await client.get(
                    f"{mem0_url}/memories",
                    params={"user_id": uid},
                )
                resp.raise_for_status()
                results = resp.json().get("results", [])
                if not results:
                    return [TextContent(type="text", text="No memories stored.")]
                lines = [f"- [{r['id']}] {r['memory']}" for r in results]
                return [TextContent(type="text", text="All memories:\n" + "\n".join(lines))]

            elif name == "delete_memory":
                resp = await client.delete(
                    f"{mem0_url}/memories/{arguments['memory_id']}",
                )
                resp.raise_for_status()
                return [TextContent(type="text", text=f"Memory {arguments['memory_id']} deleted.")]

            else:
                return [TextContent(type="text", text=f"Unknown tool: {name}")]

        except httpx.HTTPStatusError as e:
            return [TextContent(type="text", text=f"mem0 API error {e.response.status_code}: {e.response.text}")]
        except httpx.RequestError as e:
            return [TextContent(type="text", text=f"Cannot connect to mem0 at {mem0_url}: {e}")]


# --------------------------------------------------------------------------- #
# MCP server + Starlette app wiring                                            #
# --------------------------------------------------------------------------- #

mcp = Server("mem0-mcp")
sse = SseServerTransport("/messages/")


@mcp.list_tools()
async def _list_tools() -> list[Tool]:
    return build_tools()


@mcp.call_tool()
async def _call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    return await execute_tool(
        name,
        arguments,
        mem0_url=MEM0_API_URL,
        default_user_id=MEM0_USER_ID,
    )


async def handle_sse(scope: dict, receive: Any, send: Any) -> None:
    """Raw ASGI handler — mounted via Mount to bypass Starlette's response wrapping."""
    async with sse.connect_sse(scope, receive, send) as streams:
        await mcp.run(streams[0], streams[1], mcp.create_initialization_options())


async def health(request: Request) -> JSONResponse:
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.get(f"{MEM0_API_URL}/health")
            mem0_status = "ok" if resp.status_code == 200 else "error"
        except Exception:
            mem0_status = "unreachable"
    return JSONResponse({"status": "ok", "mem0": mem0_status, "mem0_url": MEM0_API_URL})


_starlette = Starlette(
    routes=[
        Mount("/sse", app=handle_sse),
        Route("/health", endpoint=health),
        Mount("/sse/messages/", app=sse.handle_post_message),
    ],
)
_starlette.router.redirect_slashes = False


class _NormalizeSSEPath:
    """Rewrite /sse → /sse/ so clients that strip trailing slashes still connect."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") == "http" and scope.get("path") == "/sse":
            scope = {**scope, "path": "/sse/", "raw_path": b"/sse/"}
        await self.app(scope, receive, send)


app = _NormalizeSSEPath(_starlette)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")
