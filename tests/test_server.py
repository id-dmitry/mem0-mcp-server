"""Tests for mem0 MCP SSE Server — targets 100% coverage."""

from __future__ import annotations

import json
import runpy
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx

import server as srv

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SERVER_PATH = str(Path(__file__).parent.parent / "server.py")
TEST_URL = "http://test-mem0"
TEST_USER = "testuser"


@pytest.fixture(autouse=True)
def patch_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Override module-level env vars for all tests."""
    monkeypatch.setattr(srv, "MEM0_API_URL", TEST_URL)
    monkeypatch.setattr(srv, "MEM0_USER_ID", TEST_USER)


# ---------------------------------------------------------------------------
# build_tools
# ---------------------------------------------------------------------------


def test_build_tools_returns_four_tools() -> None:
    tools = srv.build_tools()
    assert len(tools) == 4


def test_build_tools_names() -> None:
    names = {t.name for t in srv.build_tools()}
    assert names == {"add_memory", "search_memory", "get_memories", "delete_memory"}


def test_build_tools_add_memory_required() -> None:
    tools = {t.name: t for t in srv.build_tools()}
    assert tools["add_memory"].inputSchema["required"] == ["content"]


def test_build_tools_search_memory_required() -> None:
    tools = {t.name: t for t in srv.build_tools()}
    assert tools["search_memory"].inputSchema["required"] == ["query"]


def test_build_tools_get_memories_no_required() -> None:
    tools = {t.name: t for t in srv.build_tools()}
    assert "required" not in tools["get_memories"].inputSchema


def test_build_tools_delete_memory_required() -> None:
    tools = {t.name: t for t in srv.build_tools()}
    assert tools["delete_memory"].inputSchema["required"] == ["memory_id"]


# ---------------------------------------------------------------------------
# execute_tool — add_memory
# ---------------------------------------------------------------------------


@respx.mock
async def test_add_memory_success_default_user() -> None:
    respx.post(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json={}))

    result = await srv.execute_tool(
        "add_memory",
        {"content": "I like Python"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert len(result) == 1
    assert result[0].text == "Memory saved successfully."


@respx.mock
async def test_add_memory_custom_user_id() -> None:
    route = respx.post(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json={}))

    await srv.execute_tool(
        "add_memory",
        {"content": "test", "user_id": "other_user"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    sent = json.loads(route.calls[0].request.content)
    assert sent["user_id"] == "other_user"


@respx.mock
async def test_add_memory_with_metadata() -> None:
    route = respx.post(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json={}))

    await srv.execute_tool(
        "add_memory",
        {"content": "test", "metadata": {"category": "preference"}},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    sent = json.loads(route.calls[0].request.content)
    assert sent["metadata"] == {"category": "preference"}


# ---------------------------------------------------------------------------
# execute_tool — search_memory
# ---------------------------------------------------------------------------


@respx.mock
async def test_search_memory_with_results() -> None:
    payload = {"results": [{"id": "abc", "memory": "I like cats"}, {"id": "xyz", "memory": "Favorite color green"}]}
    respx.post(f"{TEST_URL}/memories/search").mock(return_value=httpx.Response(200, json=payload))

    result = await srv.execute_tool(
        "search_memory",
        {"query": "favorite things"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "Found memories:" in result[0].text
    assert "[abc] I like cats" in result[0].text
    assert "[xyz] Favorite color green" in result[0].text


@respx.mock
async def test_search_memory_empty_results() -> None:
    respx.post(f"{TEST_URL}/memories/search").mock(return_value=httpx.Response(200, json={"results": []}))

    result = await srv.execute_tool(
        "search_memory",
        {"query": "nothing here"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert result[0].text == "No relevant memories found."


@respx.mock
async def test_search_memory_custom_limit() -> None:
    route = respx.post(f"{TEST_URL}/memories/search").mock(return_value=httpx.Response(200, json={"results": []}))

    await srv.execute_tool(
        "search_memory",
        {"query": "test", "limit": 5},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    sent = json.loads(route.calls[0].request.content)
    assert sent["limit"] == 5


# ---------------------------------------------------------------------------
# execute_tool — get_memories
# ---------------------------------------------------------------------------


@respx.mock
async def test_get_memories_with_results() -> None:
    payload = {"results": [{"id": "m1", "memory": "Prefers dark mode"}, {"id": "m2", "memory": "Uses Python"}]}
    respx.get(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json=payload))

    result = await srv.execute_tool(
        "get_memories",
        {},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "All memories:" in result[0].text
    assert "[m1] Prefers dark mode" in result[0].text
    assert "[m2] Uses Python" in result[0].text


@respx.mock
async def test_get_memories_empty() -> None:
    respx.get(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json={"results": []}))

    result = await srv.execute_tool(
        "get_memories",
        {},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert result[0].text == "No memories stored."


# ---------------------------------------------------------------------------
# execute_tool — delete_memory
# ---------------------------------------------------------------------------


@respx.mock
async def test_delete_memory_success() -> None:
    respx.delete(f"{TEST_URL}/memories/mem-123").mock(return_value=httpx.Response(200, json={}))

    result = await srv.execute_tool(
        "delete_memory",
        {"memory_id": "mem-123"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "mem-123" in result[0].text
    assert "deleted" in result[0].text


# ---------------------------------------------------------------------------
# execute_tool — unknown tool
# ---------------------------------------------------------------------------


@respx.mock
async def test_unknown_tool() -> None:
    result = await srv.execute_tool(
        "nonexistent_tool",
        {},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "Unknown tool: nonexistent_tool" in result[0].text


# ---------------------------------------------------------------------------
# execute_tool — error handling
# ---------------------------------------------------------------------------


@respx.mock
async def test_http_status_error() -> None:
    respx.post(f"{TEST_URL}/memories").mock(return_value=httpx.Response(500, text="Internal Server Error"))

    result = await srv.execute_tool(
        "add_memory",
        {"content": "test"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "mem0 API error 500" in result[0].text


@respx.mock
async def test_request_error() -> None:
    respx.post(f"{TEST_URL}/memories").mock(side_effect=httpx.ConnectError("Connection refused"))

    result = await srv.execute_tool(
        "add_memory",
        {"content": "test"},
        mem0_url=TEST_URL,
        default_user_id=TEST_USER,
    )

    assert "Cannot connect to mem0" in result[0].text


# ---------------------------------------------------------------------------
# health endpoint
# ---------------------------------------------------------------------------


@respx.mock
async def test_health_mem0_ok() -> None:
    respx.get(f"{TEST_URL}/health").mock(return_value=httpx.Response(200, json={"status": "ok"}))

    mock_request = MagicMock()
    response = await srv.health(mock_request)
    data = json.loads(response.body)

    assert data["status"] == "ok"
    assert data["mem0"] == "ok"
    assert data["mem0_url"] == TEST_URL


@respx.mock
async def test_health_mem0_error_status() -> None:
    respx.get(f"{TEST_URL}/health").mock(return_value=httpx.Response(503))

    mock_request = MagicMock()
    response = await srv.health(mock_request)
    data = json.loads(response.body)

    assert data["mem0"] == "error"


@respx.mock
async def test_health_mem0_unreachable() -> None:
    respx.get(f"{TEST_URL}/health").mock(side_effect=httpx.ConnectError("refused"))

    mock_request = MagicMock()
    response = await srv.health(mock_request)
    data = json.loads(response.body)

    assert data["mem0"] == "unreachable"


# ---------------------------------------------------------------------------
# handle_sse
# ---------------------------------------------------------------------------


async def test_handle_sse(monkeypatch: pytest.MonkeyPatch) -> None:
    mock_read = AsyncMock()
    mock_write = AsyncMock()

    @asynccontextmanager
    async def fake_connect_sse(scope: object, receive: object, send: object):
        yield (mock_read, mock_write)

    monkeypatch.setattr(srv.sse, "connect_sse", fake_connect_sse)

    mock_run = AsyncMock()
    monkeypatch.setattr(srv.mcp, "run", mock_run)

    mock_request = MagicMock()
    mock_request.scope = {"type": "http"}
    mock_request.receive = AsyncMock()
    mock_request._send = AsyncMock()

    await srv.handle_sse(mock_request)

    mock_run.assert_called_once_with(mock_read, mock_write, srv.mcp.create_initialization_options())


# ---------------------------------------------------------------------------
# MCP handler wrappers (_list_tools, _call_tool)
# ---------------------------------------------------------------------------


async def test_list_tools_handler() -> None:
    tools = await srv._list_tools()
    assert len(tools) == 4


@respx.mock
async def test_call_tool_handler() -> None:
    respx.post(f"{TEST_URL}/memories").mock(return_value=httpx.Response(200, json={}))
    result = await srv._call_tool("add_memory", {"content": "test"})
    assert result[0].text == "Memory saved successfully."


# ---------------------------------------------------------------------------
# __main__ entry point
# ---------------------------------------------------------------------------


def test_main_entry_point(monkeypatch: pytest.MonkeyPatch) -> None:
    from starlette.applications import Starlette

    mock_run = MagicMock()
    monkeypatch.setattr("uvicorn.run", mock_run)

    runpy.run_path(SERVER_PATH, run_name="__main__")

    mock_run.assert_called_once()
    args, kwargs = mock_run.call_args
    assert isinstance(args[0], Starlette)
    assert kwargs == {"host": "0.0.0.0", "port": srv.PORT, "log_level": "info"}
