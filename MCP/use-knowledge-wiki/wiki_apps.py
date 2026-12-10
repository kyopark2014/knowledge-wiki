"""MCP Apps (interactive UI) for use-knowledge-wiki."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any

import wiki_client as wiki
from mcp.server.apps import Apps
from mcp.types import CallToolResult, TextContent

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("use-knowledge-wiki-apps")

VIEW_URI = "ui://knowledge-wiki/viewer.html"
_HTML_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "ui", "dist", "wiki-viewer.html"
)

apps = Apps()


def _load_html() -> str:
    if not os.path.isfile(_HTML_PATH):
        raise FileNotFoundError(
            f"{_HTML_PATH} is missing; commit a minimal ui/dist/wiki-viewer.html"
        )
    with open(_HTML_PATH, "r", encoding="utf-8") as f:
        return f.read()


def _require_actor(actor_id: str = "") -> str:
    return wiki.resolve_actor_id(actor_id)


def _result(kind: str, payload: Any, text: str | None = None) -> CallToolResult:
    body = payload if isinstance(payload, dict) else {"data": payload}
    enriched = {"ok": True, "kind": kind, **body}
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=text if text is not None else wiki.to_json(enriched),
            )
        ],
        structured_content=enriched,
    )


def _error(exc: Exception) -> CallToolResult:
    logger.error("%s", exc)
    return CallToolResult(
        content=[TextContent(type="text", text=wiki.to_json({"ok": False, "error": str(exc)}))],
        structured_content={"ok": False, "error": str(exc)},
    )


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_tree(actor_id: str = wiki.DEFAULT_ACTOR_ID) -> CallToolResult:
    """Return the Knowledge Wiki file tree (entities/relations/sources/…)."""
    try:
        uid = _require_actor(actor_id)
        return _result("tree", wiki.call("tree", actor_id=uid))
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_list(
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    prefix: str = "",
    ext: str = "md",
) -> CallToolResult:
    """List wiki markdown files under a prefix (e.g. entities, sources)."""
    try:
        uid = _require_actor(actor_id)
        return _result(
            "list", wiki.call("list", actor_id=uid, prefix=prefix, ext=ext)
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_read(
    path: str,
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
) -> CallToolResult:
    """Read a wiki page by relative path (e.g. entities/acme.md, _index.md)."""
    try:
        uid = _require_actor(actor_id)
        payload = wiki.call("read", actor_id=uid, path=path)
        return _result("note", payload, text=wiki.to_json({"ok": True, "kind": "note", **payload}))
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_search(
    query: str,
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    limit: int = 30,
) -> CallToolResult:
    """Full-text search across Knowledge Wiki markdown pages."""
    try:
        uid = _require_actor(actor_id)
        return _result(
            "search",
            wiki.call("search", actor_id=uid, query=query, limit=limit),
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_grep(
    pattern: str,
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    limit: int = 50,
) -> CallToolResult:
    """Regex grep over Knowledge Wiki pages."""
    try:
        uid = _require_actor(actor_id)
        return _result(
            "grep",
            wiki.call("grep", actor_id=uid, pattern=pattern, limit=limit),
        )
    except Exception as e:
        return _error(e)


@apps.tool(resource_uri=VIEW_URI, meta={"ui/resourceUri": VIEW_URI})
def wiki_graph(
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    limit: int = 200,
) -> CallToolResult:
    """Return wikilink graph nodes/edges from the distilled wiki."""
    try:
        uid = _require_actor(actor_id)
        return _result("graph", wiki.call("graph", actor_id=uid, limit=limit))
    except Exception as e:
        return _error(e)


apps.add_html_resource(
    VIEW_URI,
    _load_html(),
    title="Knowledge Wiki viewer",
    description="Browse distilled wiki pages, search hits, and wikilink graph",
    prefers_border=False,
)
