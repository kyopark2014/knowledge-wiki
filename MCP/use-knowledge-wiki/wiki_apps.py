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
def wiki_graph(
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    limit: int = 200,
) -> CallToolResult:
    """Return the wikilink graph (nodes/edges/groups) and render it as an interactive graph."""
    try:
        uid = _require_actor(actor_id)
        return _result("graph", wiki.call("graph", actor_id=uid, limit=limit))
    except Exception as e:
        return _error(e)


apps.add_html_resource(
    VIEW_URI,
    _load_html(),
    title="Knowledge Wiki graph",
    description="Interactive wikilink graph of the distilled wiki",
    prefers_border=False,
)
