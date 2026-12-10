"""Read-only query helpers over the distilled wiki (for MCP / API)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from knowledge_wiki import wiki_fs
from knowledge_wiki.paths import wiki_dir

_WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


def _root(user_id: str | None) -> Path:
    return wiki_fs.ensure_graph_layout(user_id)


def tree(user_id: str | None) -> dict[str, Any]:
    root = _root(user_id)

    def walk(dir_path: Path) -> dict[str, Any]:
        children: list[dict[str, Any]] = []
        for child in sorted(dir_path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if child.name.startswith("."):
                continue
            rel = wiki_fs.wiki_rel(root, child)
            if child.is_dir():
                children.append(
                    {"type": "folder", "path": rel, "name": child.name, "children": walk(child)["children"]}
                )
            elif child.suffix.lower() == ".md":
                children.append(
                    {
                        "type": "file",
                        "path": rel,
                        "name": child.name,
                        "bytes": child.stat().st_size,
                    }
                )
        return {"type": "folder", "path": wiki_fs.wiki_rel(root, dir_path) if dir_path != root else "", "children": children}

    payload = walk(root)
    payload["path"] = ""
    payload["name"] = "wiki"
    return payload


def list_files(
    user_id: str | None, *, prefix: str = "", ext: str = "md"
) -> dict[str, Any]:
    root = _root(user_id)
    base = wiki_fs.safe_wiki_path(root, prefix) if prefix else root
    if not base.exists():
        return {"files": [], "prefix": prefix}
    files: list[dict[str, Any]] = []
    paths = base.rglob("*") if base.is_dir() else []
    for path in sorted(paths):
        if not path.is_file():
            continue
        if ext and ext != "*" and path.suffix.lower().lstrip(".") != ext.lstrip("."):
            continue
        rel = wiki_fs.wiki_rel(root, path)
        files.append(
            {
                "path": rel,
                "name": path.name,
                "bytes": path.stat().st_size,
                "type": "file",
            }
        )
    return {"files": files, "prefix": prefix, "count": len(files)}


def read(
    user_id: str | None, path: str, *, max_chars: int = 200_000
) -> dict[str, Any]:
    root = _root(user_id)
    target = wiki_fs.safe_wiki_path(root, path)
    if not target.is_file():
        raise FileNotFoundError(f"Not found: {path}")
    text = wiki_fs.read_text(target)
    truncated = False
    if len(text) > max_chars:
        text = text[:max_chars]
        truncated = True
    links = wiki_fs.extract_wikilinks(text)
    return {
        "path": wiki_fs.wiki_rel(root, target),
        "name": target.name,
        "content": text,
        "bytes": target.stat().st_size,
        "truncated": truncated,
        "wikilinks": links,
    }


def search(
    user_id: str | None, query: str, *, limit: int = 30
) -> dict[str, Any]:
    root = _root(user_id)
    q = (query or "").strip().lower()
    if not q:
        return {"hits": [], "query": query}
    hits: list[dict[str, Any]] = []
    for path in wiki_fs.list_md_files(root):
        text = wiki_fs.read_text(path)
        low = text.lower()
        if q not in low and q not in path.name.lower():
            continue
        idx = low.find(q)
        start = max(0, idx - 80) if idx >= 0 else 0
        snippet = text[start : start + 200].replace("\n", " ")
        hits.append(
            {
                "path": wiki_fs.wiki_rel(root, path),
                "name": path.name,
                "snippet": snippet,
            }
        )
        if len(hits) >= limit:
            break
    return {"hits": hits, "query": query, "count": len(hits)}


def grep(
    user_id: str | None, pattern: str, *, limit: int = 50
) -> dict[str, Any]:
    root = _root(user_id)
    try:
        rx = re.compile(pattern or "", re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"Invalid regex: {exc}") from exc
    matches: list[dict[str, Any]] = []
    for path in wiki_fs.list_md_files(root):
        for i, line in enumerate(wiki_fs.read_text(path).splitlines(), start=1):
            if rx.search(line):
                matches.append(
                    {
                        "path": wiki_fs.wiki_rel(root, path),
                        "line": i,
                        "text": line[:300],
                    }
                )
                if len(matches) >= limit:
                    return {"matches": matches, "pattern": pattern, "count": len(matches)}
    return {"matches": matches, "pattern": pattern, "count": len(matches)}


def graph(user_id: str | None, *, limit: int = 200) -> dict[str, Any]:
    root = _root(user_id)
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, str]] = []
    for path in wiki_fs.list_md_files(root):
        rel = wiki_fs.wiki_rel(root, path)
        slug = path.stem
        nodes[slug] = {"id": slug, "path": rel, "name": path.name}
        for target in wiki_fs.extract_wikilinks(wiki_fs.read_text(path)):
            t = target.split("|")[0].strip()
            if not t:
                continue
            edges.append({"from": slug, "to": t, "from_path": rel})
            nodes.setdefault(t, {"id": t, "path": f"entities/{t}.md", "name": t})
            if len(edges) >= limit:
                break
        if len(edges) >= limit:
            break
    return {"nodes": list(nodes.values()), "edges": edges[:limit]}


def health(user_id: str | None) -> dict[str, Any]:
    root = wiki_dir(user_id)
    return {
        "ok": True,
        "wiki_dir": str(root),
        "exists": root.is_dir(),
        "source_count": len(wiki_fs.source_documents(root)) if root.is_dir() else 0,
        "entity_count": len(list((root / "entities").glob("*.md")))
        if (root / "entities").is_dir()
        else 0,
    }
