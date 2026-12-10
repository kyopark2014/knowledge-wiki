# use-knowledge-wiki MCP

Knowledge Wiki용 Streamable-HTTP MCP (Skills over MCP + MCP Apps).

## Tools

| Tool | Kind | Description |
|------|------|-------------|
| `wiki_health` | tool | storage health |
| `wiki_distill` | tool | extract→resolve→analyze→organize (needs host API) |
| `wiki_tree` / `wiki_list` / `wiki_read` / `wiki_search` / `wiki_grep` / `wiki_graph` | apps | read + `ui://knowledge-wiki/viewer.html` |

Skill: `skill://my-knowledge-wiki/SKILL.md`

## Local run

```bash
cd MCP/use-knowledge-wiki
# optional: talk to FastAPI for distill
export KNOWLEDGE_WIKI_API_URL=http://127.0.0.1:8501
export SESSION_STORAGE_DIR=../../application/.session_storage
export PORT=8011
python mcp_server_use_knowledge_wiki.py
```

Host `application/config.json`:

```json
"use_knowledge_wiki_local": true,
"use_knowledge_wiki_mcp_url": "http://127.0.0.1:8011/mcp"
```

Then enable **use-knowledge-wiki** in the MCP settings panel.

## AgentCore Runtime deploy

```bash
# from knowledge-wiki root
python installer.py --use-knowledge-wiki-only

# or
cd MCP/use-knowledge-wiki && python installer.py
```

Uninstall:

```bash
python uninstaller.py --use-knowledge-wiki-only
# or
cd MCP/use-knowledge-wiki && python uninstaller.py --yes
```

Runtime env uses `KNOWLEDGE_WIKI_API_URL` from `application/config.json` key
`knowledge_wiki_api_url` (fallback: `sharing_url`). Set a **publicly reachable**
FastAPI base URL before deploy so distill/HTTP reads work from AgentCore.
Installer mirrors `use_knowledge_wiki_mcp_*` into `application/config.json`
and sets `use_knowledge_wiki_local: false`.

## Modes

1. **S3** (AgentCore): set `S3_BUCKET` → pull `{user}/knowledge-wiki/` into a local cache, then `wiki_query`
2. **HTTP** (optional): `KNOWLEDGE_WIKI_API_URL` → host `/api/knowledge-wiki/*` (distill)
3. **Filesystem**: `{SESSION_STORAGE_DIR}/{user}/knowledge-wiki/wiki/` when no S3 bucket

Local host distill/sync publishes the full tree to
`s3://{bucket}/{user}/knowledge-wiki/`. Runtime MCP does **not** need a public FastAPI.

Default `actor_id` fallback: `kyopark2014@gmail.com` (pass login id such as `ksdyb`)
