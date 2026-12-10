"""Streamable-HTTP MCP server for Knowledge Wiki (use-knowledge-wiki).

Read tools + MCP Apps UI + Skills over MCP. Distill triggers host API when
``KNOWLEDGE_WIKI_API_URL`` is set; otherwise filesystem kit mode for local reads.
"""

from __future__ import annotations

import logging
import sys

import wiki_client as wiki
from mcp.server.mcpserver import MCPServer
from wiki_apps import apps
from wiki_skills import skills

logging.basicConfig(
    level=logging.INFO,
    format="%(filename)s:%(lineno)d | %(message)s",
    handlers=[logging.StreamHandler(sys.stderr)],
)
logger = logging.getLogger("use-knowledge-wiki-mcp")

INSTRUCTIONS = """\
You query a Knowledge Wiki: documents uploaded to docs/, converted to wiki/
markdown, then distilled into entities/relations/metrics/open_questions.

actor_id is the per-user wiki owner (login id such as ksdyb). Pass the host-
provided actor_id unchanged. Only when omitted do tools fall back to
kyopark2014@gmail.com. Do not substitute the vault Google email.

Critical rules:
1. Paths are wiki-relative, e.g. entities/acme.md, _index.md, sources/note.md
2. Always start with wiki_tree / wiki_list or read _index.md ("Where to start")
3. Prefer wiki_search / wiki_grep before reading large files
4. Cite facts with [source | as-of]; report CONFLICT both sides
5. If a page is missing, say so — do not invent wiki content
6. Use wiki_distill only when the user asks to rebuild/distill the knowledge wiki
"""

try:
    mcp = MCPServer(
        name="use-knowledge-wiki",
        instructions=INSTRUCTIONS,
        extensions=[apps, skills],
    )
    logger.info("MCP server initialized (apps + skills)")
except Exception as e:
    logger.info("Error: %s", e)
    raise


def _require_actor(actor_id: str = "") -> str:
    return wiki.resolve_actor_id(actor_id)


def _ok(payload) -> str:
    return wiki.to_json(payload if isinstance(payload, dict) else {"data": payload})


def _err(exc: Exception) -> str:
    logger.error("%s", exc)
    return wiki.to_json({"ok": False, "error": str(exc)})


@mcp.tool()
def wiki_health(actor_id: str = wiki.DEFAULT_ACTOR_ID) -> str:
    """Check Knowledge Wiki storage health for actor_id."""
    try:
        uid = _require_actor(actor_id)
        return _ok(wiki.call("health", actor_id=uid))
    except Exception as e:
        return _err(e)


@mcp.tool()
def wiki_distill(
    actor_id: str = wiki.DEFAULT_ACTOR_ID,
    resolve_limit: int = 10,
    max_concurrency: int = 2,
) -> str:
    """
    Run extract → resolve → analyze → organize distill on the user's wiki sources.

    Requires KNOWLEDGE_WIKI_API_URL pointing at the FastAPI host (Bedrock LLM).
    """
    try:
        uid = _require_actor(actor_id)
        return _ok(
            wiki.call(
                "distill",
                actor_id=uid,
                resolve_limit=resolve_limit,
                max_concurrency=max_concurrency,
            )
        )
    except Exception as e:
        return _err(e)


if __name__ == "__main__":
    port = int((__import__("os").environ.get("PORT") or "8000").strip() or "8000")
    mcp.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=port,
        stateless_http=True,
    )
