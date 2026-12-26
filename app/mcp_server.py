"""MCP server exposing read-only Package Health Radar investigation tools.

Run with `python -m app.mcp_server`; the server uses stdio for MCP clients.
"""

from __future__ import annotations

import re
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.agent import _repo_tools
from app.main import fetch_json

mcp = FastMCP("Package Health Radar")


def _get_tools(repository: str):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("Repository must use owner/name format.")
    invoke, _ = _repo_tools(repository, fetch_json)
    return invoke


@mcp.tool()
def inspect_repository(repository: str) -> dict[str, Any]:
    """Return archived status, latest push date, issue count, recent releases and commits."""
    return _get_tools(repository)("inspect_repository", {})


@mcp.tool()
def search_repository_issues(repository: str, query: str, limit: int = 5) -> dict[str, Any]:
    """Search public issues in one repository and return source-linked excerpts."""
    return _get_tools(repository)("search_issues", {"query": query, "limit": limit})


@mcp.tool()
def read_public_issue(repository: str, issue_number: int) -> dict[str, Any]:
    """Read a public issue and recent comments as source-linked text."""
    return _get_tools(repository)("read_issue_thread", {"issue_number": issue_number})


if __name__ == "__main__":
    mcp.run()
