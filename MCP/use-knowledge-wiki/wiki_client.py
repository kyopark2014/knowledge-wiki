"""Knowledge Wiki client for MCP (filesystem kit or FastAPI HTTP).

Modes:
  1. ``KNOWLEDGE_WIKI_API_URL`` set → HTTP to host ``/api/knowledge-wiki/*``
     (cookie or ``X-Actor-Id``; local bypass when loopback).
  2. Else filesystem via ``knowledge_wiki`` kit + ``SESSION_STORAGE_DIR``.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

logger = logging.getLogger("use-knowledge-wiki-mcp")

# Workspace rule default vault/wiki account
DEFAULT_ACTOR_ID = (
    os.environ.get("KNOWLEDGE_WIKI_DEFAULT_ACTOR_ID")
    or os.environ.get("USE_VAULT_DEFAULT_ACTOR_ID")
    or "kyopark2014@gmail.com"
).strip()

_KIT_CONFIGURED = False


def resolve_actor_id(actor_id: str = "") -> str:
    """Resolve wiki owner id.

    Knowledge Wiki is per login user (session folder), so keep non-empty
    local ids like ``ksdyb``. Only fall back to DEFAULT when omitted.
    """
    raw = (actor_id or "").strip()
    return raw or DEFAULT_ACTOR_ID


def to_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def api_base_url() -> str | None:
    url = (os.environ.get("KNOWLEDGE_WIKI_API_URL") or "").strip().rstrip("/")
    return url or None


def _ensure_kit() -> None:
    global _KIT_CONFIGURED
    if _KIT_CONFIGURED:
        return
    # Dev: MCP/use-knowledge-wiki → repo root; Runtime image: /app/knowledge_wiki
    here = Path(__file__).resolve().parent
    repo_root = here
    for candidate in (here, *list(here.parents)[:3]):
        if (candidate / "knowledge_wiki").is_dir():
            repo_root = candidate
            break
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    from knowledge_wiki import configure
    from knowledge_wiki.backend import CallableBackend

    session_root_env = (
        os.environ.get("SESSION_STORAGE_DIR")
        or str(repo_root / "application" / ".session_storage")
    )

    def user_segment(user_id: str | None) -> str:
        raw = (user_id or "default").strip()
        if "@" in raw:
            raw = raw.split("@", 1)[0]
        safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in raw)
        return safe or "default"

    def session_root(user_id: str | None) -> Path:
        return Path(session_root_env) / user_segment(user_id)

    settings: dict[str, dict[str, Any]] = {}

    def read_settings(user_id: str | None) -> dict[str, Any]:
        return dict(settings.get(user_segment(user_id), {}))

    def write_settings(user_id: str | None, data: dict[str, Any]) -> None:
        settings[user_segment(user_id)] = dict(data)

    configure(
        CallableBackend(
            user_segment_fn=user_segment,
            session_root_fn=session_root,
            s3_bucket_fn=lambda: None,
            bedrock_region_fn=lambda: os.environ.get("AWS_REGION") or "us-west-2",
            sharing_url_fn=lambda: None,
            content_type_fn=lambda _n: "text/markdown",
            read_settings_fn=read_settings,
            write_settings_fn=write_settings,
            s3_put_fn=lambda **_kw: None,
            s3_delete_fn=lambda _k: None,
        )
    )
    _KIT_CONFIGURED = True
    logger.info("knowledge_wiki kit configured for MCP (session=%s)", session_root_env)


def _http_request(
    method: str,
    path: str,
    *,
    user_id: str,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> Any:
    base = api_base_url()
    if not base:
        raise RuntimeError("KNOWLEDGE_WIKI_API_URL is not set")
    qs = urllib.parse.urlencode({k: v for k, v in (query or {}).items() if v is not None})
    url = f"{base}{path}"
    if qs:
        url = f"{url}?{qs}"
    data = None
    headers = {
        "Accept": "application/json",
        "X-Actor-Id": user_id,
        # Local FastAPI session bypass helpers vary; also send plain cookie-ish header.
        "X-User-Id": user_id,
    }
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc


def call(
    op: str,
    *,
    actor_id: str = "",
    **kwargs: Any,
) -> Any:
    """Dispatch wiki operation via HTTP API or local kit."""
    uid = resolve_actor_id(actor_id)
    base = api_base_url()
    if base:
        if op == "health":
            return _http_request("GET", "/api/knowledge-wiki/wiki/health", user_id=uid)
        if op == "tree":
            return _http_request("GET", "/api/knowledge-wiki/wiki/tree", user_id=uid)
        if op == "list":
            return _http_request(
                "GET",
                "/api/knowledge-wiki/wiki/list",
                user_id=uid,
                query={"prefix": kwargs.get("prefix") or "", "ext": kwargs.get("ext") or "md"},
            )
        if op == "read":
            return _http_request(
                "GET",
                "/api/knowledge-wiki/wiki/read",
                user_id=uid,
                query={"path": kwargs.get("path") or ""},
            )
        if op == "search":
            return _http_request(
                "GET",
                "/api/knowledge-wiki/wiki/search",
                user_id=uid,
                query={"q": kwargs.get("query") or "", "limit": kwargs.get("limit") or 30},
            )
        if op == "grep":
            return _http_request(
                "GET",
                "/api/knowledge-wiki/wiki/grep",
                user_id=uid,
                query={
                    "pattern": kwargs.get("pattern") or "",
                    "limit": kwargs.get("limit") or 50,
                },
            )
        if op == "graph":
            return _http_request(
                "GET",
                "/api/knowledge-wiki/wiki/graph",
                user_id=uid,
                query={"limit": kwargs.get("limit") or 200},
            )
        if op == "distill":
            _http_request(
                "POST",
                "/api/knowledge-wiki/distill",
                user_id=uid,
                body={
                    "filenames": kwargs.get("filenames"),
                    "resolve_limit": kwargs.get("resolve_limit") or 10,
                    "max_concurrency": kwargs.get("max_concurrency") or 2,
                },
            )
            # Host runs distill in background; poll until ready/error.
            deadline = time.time() + float(
                os.environ.get("KNOWLEDGE_WIKI_DISTILL_TIMEOUT_SEC") or 1800
            )
            last: dict[str, Any] = {}
            while time.time() < deadline:
                last = _http_request(
                    "GET",
                    "/api/knowledge-wiki/distill/status",
                    user_id=uid,
                )
                status = (last.get("status") or "").strip()
                if status in ("ready", "error", "idle"):
                    if status == "error":
                        raise RuntimeError(
                            last.get("error") or last.get("message") or "distill failed"
                        )
                    return last.get("result") or last
                time.sleep(1.5)
            raise TimeoutError(
                f"distill timed out; last={last.get('phase')} {last.get('message')}"
            )
        raise ValueError(f"Unknown op: {op}")

    _ensure_kit()
    from knowledge_wiki import wiki_query
    from knowledge_wiki.distill import distill

    if op == "health":
        return wiki_query.health(uid)
    if op == "tree":
        return wiki_query.tree(uid)
    if op == "list":
        return wiki_query.list_files(
            uid, prefix=kwargs.get("prefix") or "", ext=kwargs.get("ext") or "md"
        )
    if op == "read":
        return wiki_query.read(uid, kwargs.get("path") or "")
    if op == "search":
        return wiki_query.search(
            uid, kwargs.get("query") or "", limit=int(kwargs.get("limit") or 30)
        )
    if op == "grep":
        return wiki_query.grep(
            uid, kwargs.get("pattern") or "", limit=int(kwargs.get("limit") or 50)
        )
    if op == "graph":
        return wiki_query.graph(uid, limit=int(kwargs.get("limit") or 200))
    if op == "distill":
        # Distill needs an LLM; filesystem MCP mode uses optional host callback.
        llm = kwargs.get("llm")
        if llm is None:
            raise RuntimeError(
                "distill requires KNOWLEDGE_WIKI_API_URL (host Bedrock) "
                "or an injected llm callable"
            )
        result = distill(
            uid,
            llm=llm,
            filenames=kwargs.get("filenames"),
            resolve_limit=int(kwargs.get("resolve_limit") or 10),
            max_concurrency=int(kwargs.get("max_concurrency") or 2),
        )
        return {
            "ok": True,
            "wiki_dir": str(result.wiki_dir),
            "batches": result.batches,
            "documents_filed": result.documents_filed,
            "resolved": result.resolved,
            "failures": result.failures,
            "pages": list(result.pages.keys()),
            "changes": result.changes,
        }
    raise ValueError(f"Unknown op: {op}")
