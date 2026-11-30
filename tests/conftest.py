import json

import pytest
from mcp import Client

from issue_triage_mcp import Settings, build_server
from issue_triage_mcp.github import FakeGitHub, Issue

LABELS = ["bug", "enhancement", "question", "duplicate", "needs-info", "priority: high"]


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def github():
    return FakeGitHub(
        issues=[
            Issue(1, "Crash when syncing large files", "Segfault on files over 2GB."),
            Issue(7, "App crashes on large file upload", "Crash syncing a 4GB video file."),
            Issue(9, "Typo in README", "Fixed long ago.", state="closed"),
        ],
        labels=LABELS,
    )


@pytest.fixture
def call(github):
    """Call a tool the way a client would: through the protocol, on an in-memory transport.

    Returns the CallToolResult. Settings fields can be overridden per call, and the
    server is kept between calls with the same settings so per-process state is tested.
    """
    servers = {}

    async def _call(name, args=None, **overrides):
        key = tuple(sorted(overrides.items()))
        if key not in servers:
            servers[key] = build_server(github, Settings(repo="octo/demo", **overrides))
        async with Client(servers[key]) as client:
            return await client.call_tool(name, args or {})

    return _call


def data(result):
    """The value a tool returned. Lists arrive wrapped as {"result": [...]}."""
    assert not result.is_error, result.content[0].text
    if result.structured_content is not None:
        return result.structured_content["result"]
    return json.loads(result.content[0].text)


def error(result) -> str:
    assert result.is_error, "expected an error result"
    return result.content[0].text
