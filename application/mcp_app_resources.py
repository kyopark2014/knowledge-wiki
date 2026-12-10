"""`ui://` resources for MCP Apps, read by the web host (GET /api/mcp-apps/resource).

Sources, per server:
  korea-weather  read from the korea-weather MCP runtime (SigV4, ECS task role)
  use-vault      read from the use-vault MCP runtime (SigV4)
  excalidraw     read from mcp.excalidraw.com (public Streamable HTTP, no auth)
"""

from __future__ import annotations

import logging
import time
from typing import Any

from application import mcp_apps_host

logger = logging.getLogger("mcp_app_resources")

# Keep short so use-vault UI updates show up quickly after MCP redeploy.
CACHE_TTL_SECONDS = 30

MIME = "text/html;profile=mcp-app"

# Remote servers: only these URI prefixes may be read through the host.
# korea-weather accepts the current prefix plus the legacy kma-short-term URI
# still served by some deployed MCP images.
_REMOTE_URI_PREFIX = {
    "use-vault": "ui://vault/",
    "use-knowledge-wiki": "ui://knowledge-wiki/",
    "korea-weather": ("ui://korea-weather/", "ui://kma-short-term/"),
    "excalidraw": "ui://excalidraw/",
}

_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


async def _read_remote(server: str, uri: str, user_id: str | None) -> dict[str, Any]:
    prefixes = _REMOTE_URI_PREFIX[server]
    if isinstance(prefixes, str):
        prefixes = (prefixes,)
    if not any(uri.startswith(p) for p in prefixes):
        raise ValueError(f"{server} resource not allowed: {uri}")
    async with mcp_apps_host.remote_session(server, user_id) as session:
        result = await session.read_resource(uri)
    content = result.contents[0]
    text = getattr(content, "text", None)
    if not isinstance(text, str) or not text:
        raise ValueError(f"{server} resource has no HTML: {uri}")
    dumped = content.model_dump(by_alias=True, exclude_none=True, mode="json")
    ui = ((dumped.get("_meta") or {}).get("ui")) or {}
    meta: dict[str, Any] = {"csp": ui.get("csp") or {}}
    if isinstance(ui.get("prefersBorder"), bool):
        meta["prefersBorder"] = ui["prefersBorder"]
    return {"html": text, "mimeType": dumped.get("mimeType") or MIME, "meta": meta}


async def read(server_name: str, uri: str, user_id: str | None) -> dict[str, Any]:
    """Return ``{html, mimeType, meta:{csp, prefersBorder}}`` for a UI resource."""
    server = mcp_apps_host.normalize_server(server_name)
    uri = (uri or "").strip()
    if not uri.startswith("ui://"):
        raise ValueError("Only ui:// resources can be read")

    key = (server, uri)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]

    if server in _REMOTE_URI_PREFIX:
        resource = await _read_remote(server, uri, user_id)
    else:
        raise ValueError(f"No UI resources are served for server: {server_name!r}")

    _cache[key] = (time.time(), resource)
    return resource