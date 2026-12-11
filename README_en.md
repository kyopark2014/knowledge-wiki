# Knowledge Wiki

A project that reads documents once, distills them into a markdown knowledge wiki, then answers later questions by reading the **wiki in read-only mode**—not the originals. It reimplements the Anthropic [Claude Knowledge Wiki](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki) cookbook ideas (provenance, conflicts, history) on AWS Bedrock, FastAPI, LangGraph, and MCP.

| Stage | What it does |
|------|---------|
| Upload · Sync | Register documents in Settings → Knowledge Wiki → originals in `docs/`, OCR/parse into `wiki/{stem}.md` |
| Distill | extract → resolve → analyze → organize → `entities/` · `relations/` · `metrics/` · `open_questions/` |
| Query | HTTP `/api/knowledge-wiki/wiki/*`, MCP `use-knowledge-wiki`, chat Agent (+ Skills) |

```text
Browser (Settings UI / Chat)          MCP client / Agent
        │                                    │
        ▼                                    ▼
FastAPI :8501  ──/api/knowledge-wiki/*──►  knowledge_wiki kit
        │              distill LLM            │
        ▼                                     ▼
LangGraph + Bedrock              SESSION/{user}/knowledge-wiki/{docs,wiki}/
```

| Component | Path |
|------|------|
| Reusable kit | [`knowledge_wiki/`](knowledge_wiki/) |
| Host · API · UI | `application/services/knowledge_wiki_host.py`, `routes_knowledge_wiki.py`, Settings modal |
| Query MCP | [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) (Skills + MCP Apps; local `:8011` or AgentCore Runtime) |

Anthropic original pattern summary → [## Claude Knowledge Wiki](#claude-knowledge-wiki)  
This repository’s implementation details → [## Knowledge Wiki implementation](#knowledge-wiki-implementation)

## Local run

```bash
./run_local.sh
# or
cd application/web && npm install && npm run build && cd ../..
pip install -r requirements.txt
PYTHONPATH=. uvicorn application.server:app --host 0.0.0.0 --port 8501
```

Browser: [http://localhost:8501](http://localhost:8501) → Settings → **Knowledge Wiki**

- On first visit, the session is keyed by User ID (cookie `agent_user_id`).
- `application/config.json` is required (can be created with `installer.py`). **Do not commit it to git.**
- The Agent is **local LangGraph in the same process**, not AgentCore Runtime.
- After changing code/routers, **restart** uvicorn so `/api/knowledge-wiki/*` is picked up.

MCP (local) example:

```bash
cd MCP/use-knowledge-wiki
PORT=8011 python mcp_server_use_knowledge_wiki.py
# config: use_knowledge_wiki_local=true, use_knowledge_wiki_mcp_url=http://127.0.0.1:8011/mcp
```

Frontend-only edits:

```bash
cd application/web && npm run dev   # Vite :5173 → :8501 proxy
```

## Claude Knowledge Wiki

This is a **reference (tutorial)** pattern published by Anthropic as [`anthropics/claude-quickstarts` → `managed-agents/knowledge-wiki`](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki). Documents are **read once** into a markdown knowledge wiki (Managed Agents Memory Store); later questions are answered from the **wiki in read-only mode**, not the originals. It is a Jupyter cookbook, not a product feature.

Internal notes: [Claude Knowledge Wiki (vault share)](https://vault.my-agentic-ai.click/s/mK3xwtKIi3s4rz-NAODwcJqL)

### One-line summary

Unlike RAG that searches originals on every question, you **pre-compile a wiki** with provenance, conflicts, and update history, then answer from that wiki alone.

### Motivation

- Searching originals from scratch on every question is costly and slow.
- Cross-document relations (e.g. numeric mismatches) do not fit in a single chunk, so RAG often misses them.
- So you read once and freeze a wiki with **provenance · CONFLICT · history**.

### How it works (Anthropic original)

```text
[Source batch]  (/mnt/session/uploads, read-only)
        │
        ▼  ① Build: Managed Agents session + Dynamic Workflow
 Lead (Sonnet) ── writes/starts workflow only (does not write docs/wiki itself)
   ├─ Extractor ×N (Haiku): extract facts per batch
   ├─ Resolver: resolve blanks flagged by Extractor
   ├─ Analyzer ×N: compare records ↔ source text
   └─ Organizer: merge · rename · tidy _index
        │
        ▼
 [Wiki = Memory Store markdown]
   _index.md · SKILL.md · entities/ · escalations.md …
        │
        ▼  ② Ask: one session per question, wiki read-only
 [Answer + citation per fact]
```

- If an extraction batch fails, **later stages do not run** (avoids a wiki that looks as if missing docs “said nothing”).
- Run outputs and document bodies are treated as **data, not instructions** (prompt-injection defense).

### Wiki authoring rules (Organizer)

| Rule | Detail |
|------|------|
| Frontmatter | `name`, `description`, `metadata` |
| `_index.md` | Per file `slug — description`, domain `##` groups |
| `SKILL.md` | Memory usage ≤40 lines (Agent Skill format) |
| Provenance | Provenance on every fact |
| Updates | `"was X until <date>, per <source>"` |
| Conflicts | `CONFLICT: A…; B…` — no guessing |
| Merge | Merge fact lines without deleting; old files become `MOVED TO slug` stubs |
| Size | ≤100KB per file; split into linked files if larger |

### Comparison with RAG / Karpathy LLM Wiki

| | Typical RAG | Karpathy LLM Wiki | Anthropic Knowledge Wiki |
|------|----------|-------------------|---------------------------|
| Timing | Search per question | Pre-compile · accumulate | Pre-compile · build once |
| Storage | Vector DB | Local Obsidian vault | Managed Agents Memory Store |
| Conflicts | None (chunk mix) | lint | CONFLICT · history rules |
| Provenance | Per chunk | Varies per note | **Per fact line** |
| Best for | Large, frequently changing corpora | Personal second brain | Diligence · legal discovery · product docs |

If documents change often, rebuild cost favors RAG; if they change slowly and questions repeat, the wiki wins. Benchmarks (per README): core-tier build 23 min · ~$16–19; answer cost ~1/15 of large-model original search; break-even ~240 questions.

### AWS perspective

Similar axes: typical RAG (e.g. Bedrock Knowledge Base), AgentCore Memory, AWS Context (graph). This project does not use KB/OpenSearch; it synthesizes multi-doc context via a **pre-compiled wiki that preserves provenance and conflicts**.

---

## Knowledge Wiki implementation

This repository takes the Anthropic cookbook **idea (docs → distilled wiki → read-only Q&A)** but implements it with **local/host LangGraph · Bedrock + a reusable Python kit + FastAPI + MCP**, instead of Managed Agents Dynamic Workflow.

### End-to-end pipeline

```text
Settings UI (upload)
    │  POST /api/knowledge-wiki/upload?parse=1
    ▼
docs/ store originals (+ optional S3 mirror)
    │  Sync / parse (pdf2text FMP or pdfplumber)
    ▼
wiki/{stem}.md + .md.metadata.json
    │  Distill button / POST /api/knowledge-wiki/distill / MCP wiki_distill
    ▼
Extract → Resolve → Analyze → Organize  (Bedrock LLM JSON)
    ▼
wiki/
  _schema.md  _index.md  SKILL.md  escalations.md
  entities/  relations/  metrics/  open_questions/  sources/
    │
    ▼  Agent / MCP (read-only)
wiki_tree · wiki_read · wiki_search · wiki_grep · wiki_graph
```

| Layer | Path | Role |
|----|------|------|
| Reusable kit | [`knowledge_wiki/`](knowledge_wiki/) | Storage · OCR · distill · query (host-independent) |
| Host adapter | [`application/services/knowledge_wiki_host.py`](application/services/knowledge_wiki_host.py) | Inject `CallableBackend` + Bedrock vision/LLM |
| HTTP API | [`application/api/routes_knowledge_wiki.py`](application/api/routes_knowledge_wiki.py) | `/api/knowledge-wiki/*` |
| UI | `KnowledgeWikiListModal` / Configure / Distill | Settings → Knowledge Wiki |
| MCP | [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) | Skills over MCP + MCP Apps (local `:8011`) |

Storage layout (`SESSION_STORAGE_DIR/{user}/knowledge-wiki/`):

```text
docs/                  # originals
wiki/                  # parsed md + distill graph
json/                  # extraction metadata
document_list.json
```

### 1) Reusable kit (`knowledge_wiki/`)

The host injects session paths, S3, settings, and viewer HTML once via `configure(CallableBackend(...))`. The kit does not import AWS/FastAPI.

```python
# knowledge_wiki/backend.py (essentials)
class StorageBackend(Protocol):
    def user_segment(self, user_id: str | None) -> str: ...
    def session_root(self, user_id: str | None) -> Path: ...
    def s3_bucket(self) -> str | None: ...
    def read_settings(self, user_id: str | None) -> dict: ...
    def write_settings(self, user_id: str | None, data: dict) -> None: ...
    def s3_put(self, *, key: str, body: bytes, ...) -> dict | None: ...
    def markdown_viewer_html(self, md_text: str, title: str) -> str: ...
```

Layout constants:

```9:33:knowledge_wiki/paths.py
ROOT_NAME = "knowledge-wiki"
DOCS_SUBDIR = "docs"
WIKI_SUBDIR = "wiki"
JSON_SUBDIR = "json"
LIST_NAME = "document_list.json"
# ...
def wiki_dir(user_id: str | None) -> Path:
    return ensure_layout(user_id) / WIKI_SUBDIR
```

Main modules:

| Module | Role |
|------|------|
| `service.py` | upload / sync / list / delete / config (aws-context Documents pattern) |
| `pdf2text.py` | Foundation Model Parser (page image→Bedrock multimodal) + pdfplumber fallback. Inject via `set_vision_chat_factory` |
| `distill.py` | extract→resolve→analyze→organize |
| `wiki_fs.py` | Graph dirs · stubs · wikilinks · file locks |
| `wiki_query.py` | tree/list/read/search/grep/graph |
| `prompts/*.md` | Per-stage system prompts (cookbook **roles · order referenced**; wording rewritten) |

In other projects, copy only `knowledge_wiki/` and put the parent on `PYTHONPATH`. → [knowledge_wiki/README.md](knowledge_wiki/README.md)

### 2) Host integration

```260:287:application/services/knowledge_wiki_host.py
def ensure_configured() -> None:
    """Idempotent: configure kit backend + vision factory."""
    # ...
    configure(
        CallableBackend(
            user_segment_fn=_user_segment,
            session_root_fn=_session_root,
            s3_bucket_fn=_s3_bucket,
            # ... settings / S3 / markdown viewer ...
        )
    )
    set_vision_chat_factory(_build_vision_chat)
```

The distill LLM is the host’s Bedrock (or LLM Gateway) callback.

```241:257:application/services/knowledge_wiki_host.py
def run_distill(user_id, *, filenames=None, resolve_limit=10, max_concurrency=2):
    ensure_configured()
    from knowledge_wiki.distill import distill
    return distill(
        user_id,
        llm=distill_llm_call,
        filenames=filenames,
        resolve_limit=resolve_limit,
        max_concurrency=max_concurrency,
    )
```

Settings keys (`settings.json`):

- `knowledge_wiki_foundation_model_parser_enabled` (default true)
- `knowledge_wiki_parallel_processing_enabled` (default true)

### 3) Distill pipeline

Even after markdown (`wiki/{stem}.md`) exists, Distill does **not** run automatically. Upload · Sync (OCR/parse) and distillation are separate; the user must run distillation again.

#### How to run

| Method | Behavior |
|------|------|
| UI | Settings → Knowledge Wiki list header **Distill** (left of “Register”) → progress popup |
| HTTP | `POST /api/knowledge-wiki/distill` |
| MCP | Query via AgentCore + S3; distill via UI/HTTP then S3 publish |

After UI source changes, run `cd application/web && npm run build` and hard-refresh so the Distill button appears.

#### Stage flow

Uses `wiki/*.md` produced by upload · Sync as sources.

```text
wiki/*.md (parsed body)
    │
    ├─ ① Extract (batch-parallel, Bedrock JSON)
    │     → entities/ relations/ metrics/ open_questions/ sources/
    ├─ ② Resolve (resolve open_questions)
    ├─ ③ Analyze (source ↔ wiki check, batch-parallel)
    └─ ④ Organize (tidy _index, merge, MOVED TO stubs)
         → _index.md, SKILL.md, escalations.md, etc.
```

| Item | Detail |
|------|------|
| Input | Document md under `SESSION_STORAGE_DIR/{user}/knowledge-wiki/wiki/` (+ organized into `sources/`) |
| LLM | Host `distill_llm_call` → default Claude Sonnet (overridable via `KNOWLEDGE_WIKI_DISTILL_MODEL`) |
| Output | Graph folders · index under the same `wiki/`. UI summarizes pages / filed / resolved / failures |
| Duration | Multiple Bedrock calls depending on docs/length; may take several minutes |

After distillation, Agent · MCP read the **wiki graph** via `wiki_tree` / `wiki_read` / `wiki_search`, etc.—not the original PDFs.

The four stages have different roles. Splitting **who writes · parallelism · responsibility** matches the Anthropic cookbook; this repo implements the same order (`knowledge_wiki/prompts/*_system.md`).

#### Prompt provenance (vs cookbook)

[`knowledge_wiki/prompts/`](knowledge_wiki/prompts/) was **rewritten with reference to** the [Anthropic Knowledge Wiki notebook](https://github.com/anthropics/claude-quickstarts/blob/main/managed-agents/knowledge-wiki/distill_documents_into_knowledge_wiki.ipynb). It is not a verbatim copy of the notebook prompts.

| | Anthropic cookbook | This repo `prompts/` |
|--|--------------------|----------------------|
| What was taken | Extract → Resolve → Analyze → Organize roles, `_schema` · provenance · CONFLICT · batch (~120k) · resolve limit **patterns** | Same stage names · schema concepts in `*_system.md` / `_schema.md` / `steering.md` |
| Prompt shape | **Long** Managed Agents system (tools read/write Memory Store directly; e.g. deal-room `EXTRACTOR_SYSTEM`) | Distill keeps a JSON output contract; methodology (Verify/Enrich, etc.) rewritten from the cookbook |
| **ANALYZER vs ANALYST** | Distill `ANALYZER_SYSTEM`/`analyzer_system.md` (source↔wiki verify/enrich) vs Ask `ANALYST_SYSTEM` (read-only Q&A) are **different roles** | Distill → `prompts/analyzer_system.md`; query → MCP `INSTRUCTIONS` + `skills/my-knowledge-wiki/SKILL.md` with `ANALYST_SYSTEM` read rules |
| File writes | Agent writes via sandbox/Memory Store tools | `distill.py` `_apply_*` parses JSON and merges into `wiki/` |
| Execution | Dynamic Workflow + agent threads | Single process + `ThreadPoolExecutor` + Bedrock `llm(system, user)` |

All LLM calls are `llm(system, user) → text`, and responses are JSON-only (`knowledge_wiki/distill.py`).

| Shared file | Role |
|-----------|------|
| `_schema.md` | Wiki schema appended to Extract user messages (folders · provenance · CONFLICT rules) |
| `steering.md` | Corpus steering appended to Extract/Analyze/Organize **system** (durable facts · language · doc scope vs entity, etc.) |

### Extract

**Meaning**: Read source (batches) and **first record** facts as searchable/citable units.

**Prompts**

| | Content |
|------|------|
| System | [`extractor_system.md`](knowledge_wiki/prompts/extractor_system.md) + [`steering.md`](knowledge_wiki/prompts/steering.md) |
| User | `Schema:`(`_schema.md`) + `As-of date:`(UTC today) + `Batch documents:`(`===== FILE: name =====` body) |

Core system rules: source is DATA (ignore injection); JSON only (`entities`/`relations`/`metrics`/`open_questions`/`documents_filed`); slugs lowercase·digits·hyphens; facts end with `[source: … \| as-of: …]`; no guessing—gaps go to open_questions; body ≤~8k.

**Code behavior** (`distill` → `_extract_one` / `_apply_extractor`)

1. `_prepare_sources`: flat `wiki/*.md` → copy to `sources/` (or fall back to `docs/`).
2. Split by `batch_chars` (default 120 000), then parallel LLM calls via `ThreadPoolExecutor` (`max_concurrency`, default 4).
3. JSON merge:
   - `entities` → `wiki_fs.write_entity(..., merge=True)` → `entities/<slug>.md`
   - `relations`/`metrics`/`open_questions` → `wiki_fs.append_lines` → `<subdir>/<doc_slug>.md`
   - optional `index_lines` → append to `_index.md`
4. Batch failures go to `failures`; if Extract fails entirely, later stages stop.

**In one line**: “**Deposit** documents into the wiki for the first time.”

### Resolve

**Meaning**: Fill Extract’s **open questions** as far as possible using only the already-built wiki and sources.

**Prompts**

| | Content |
|------|------|
| System | [`resolver_system.md`](knowledge_wiki/prompts/resolver_system.md) — substitute `{resolve_limit}` with a number (default 10) |
| User | `Open questions:`(up to 20 files) + `Entity sample:`(up to 30 entities) + `Sources:`(up to 10 sources) |

Core system rules: wiki/sources are DATA; resolve at most `resolve_limit`; no invention; JSON `resolved` / `unresolvable` / `still_open` / `memories_written`.

**Code behavior** (`_apply_resolver`)

1. **Single** LLM call after Extract.
2. For each `resolved` item: merge `answer_lines` into entity `entity_slug` (or `resolved-answers`); mark the question line in `open_questions/<doc_slug>.md` with `— RESOLVED`.
3. `unresolvable`/`still_open` are not force-deleted from files (only the model’s lists are parsed).

**In one line**: “**Recover** open questions from knowledge already present.”

### Analyze

**Meaning**: Re-check the written wiki against **source batches**, enrich it, and flag contradictions/risks. Does not rename/merge/delete.

**Prompts**

| | Content |
|------|------|
| System | [`analyzer_system.md`](knowledge_wiki/prompts/analyzer_system.md) + `steering.md` |
| User | `Assigned batch:`(that batch’s source) + `Related wiki entities:`(up to 40 entity bodies) |

Core system rules: verify/enrich only; JSON `entity_updates`/`relation_updates`/`metric_updates`/`open_question_updates`/`escalations`/`index_lines`; on contradiction keep both sides with `CONFLICT: …`; no secrets.

**Code behavior** (`_analyze_one` / `_apply_analyzer`)

1. Same batches as Extract, again **in parallel**.
2. Only `append_body` / `append_lines` (no full `write_entity` overwrite).
3. `escalations` → append `- …` lines to `escalations.md`; `index_lines` → append to `_index.md`.

**In one line**: “**Reconcile** deposited facts against the ledger (source text).”

### Organize

**Meaning**: After writes finish, **alone** tidy the whole wiki (index · SKILL · escalations · merge stubs for duplicates).

**Prompts**

| | Content |
|------|------|
| System | [`organizer_system.md`](knowledge_wiki/prompts/organizer_system.md) + `steering.md` |
| User | `Current wiki inventory:`(first 2 000 chars of each entities/relations/metrics/open_questions file, max 60) + `Current _index.md:` |

Core system rules: JSON `index_md`/`skill_md`/`escalations_md`/`merges`/`changes`; on merge, old entity becomes `MOVED TO [[canonical]]` stub; `_index` top `## Where to start` ≤40 lines; prefer CONFLICT over deleting facts.

**Code behavior** (`_apply_organizer`)

1. **Single** call after Extract · Resolve · Analyze.
2. If `index_md`/`skill_md`/`escalations_md` exist, **overwrite** those files entirely.
3. `merges`: replace `entities/<from>.md` with a stub (auto-merging into canonical body is left to the model / `to_slug` page).
4. `wiki_fs.sweep_stubs` post-processes broken links/stubs; record `changes` + sweep results in `DistillResult.changes`.
5. After successful distill, host publishes the tree to S3 `/{user}/knowledge-wiki/` (for AgentCore MCP query).

**In one line**: “Finish the wiki with **catalog · usage guide · shelf order** so it is query-ready.”

| Stage | Parallel? | System prompt | What goes in User | Fields the kit writes |
|------|-------|-----------------|----------------|-----------------|
| Extract | Batch-parallel | `extractor_system` + steering | schema + as-of + batch source | entities / relations / metrics / open_questions |
| Resolve | Single | `resolver_system` (`resolve_limit`) | open_q + entity sample + sources | resolved → entity merge + RESOLVED mark |
| Analyze | Batch-parallel | `analyzer_system` + steering | batch source + entities sample | `*_updates` append, escalations, index_lines |
| Organize | Single | `organizer_system` + steering | inventory + `_index.md` | full index/skill/escalations + merge stubs |

#### Implementation notes

Instead of Managed Agents Lead/Extractor/…, the same stages run in a **single process + ThreadPool**. The LLM returns JSON; the kit merges into `wiki/`.

```303:337:knowledge_wiki/distill.py
    # --- Extract (parallel per batch) ---
    def _extract_one(batch: list[Path]) -> dict[str, Any]:
        user_msg = (
            f"Schema:\n{schema}\n\n"
            f"As-of date: {_now_date()}\n\n"
            f"Batch documents:\n{_docs_blob(batch)}\n"
        )
        return _parse_json(llm(extractor_sys, user_msg))

    extract_payloads: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, min(max_concurrency, len(batches)))) as pool:
        futs = {pool.submit(_extract_one, b): b for b in batches if b}
        for fut in as_completed(futs):
            # ... _apply_extractor → write entities/relations/...
```

Then **Resolve** → **Analyze** → **Organize** (`_index` · merge · `MOVED TO` stub sweep). Prompts live in `knowledge_wiki/prompts/` (`_schema.md`, `extractor_system.md`, …).

Mapping to the original cookbook:

| Anthropic | This implementation |
|-----------|---------|
| Managed Agents Dynamic Workflow | `knowledge_wiki.distill.distill` + Bedrock |
| Memory Store | Local/S3 `wiki/` markdown |
| Ask session (read-only mount) | FastAPI wiki API + MCP tools + LangGraph Skills |
| Lead agent | Host/UI/MCP triggers distill · query |

### 4) HTTP API

`application/api/routes_knowledge_wiki.py` (`prefix=/api/knowledge-wiki`):

| Method | Path | Purpose |
|--------|------|------|
| GET/PUT | `/config` | FMP / parallel flags |
| GET | `/list`, `/status` | Document list · Sync status |
| POST | `/sync`, `/upload` | Parse · sync |
| POST | `/distill` | Run distillation |
| GET | `/wiki/tree\|list\|read\|search\|grep\|graph\|health` | Read-only query |
| GET | `/{filename}/markdown\|pdf` | Viewer · original |
| DELETE | `/{filename}` | Delete original · wiki · json |

On loopback/local, users are distinguished by `X-Actor-Id` (or logged-in user).

### 5) UI

Sidebar Settings → **Knowledge Wiki**:

- **Register**: file upload → Sync progress modal (same UX as Documents) → list status `extracted`, open Markdown/PDF
- **Distill**: button in list header **left of** “Register”. Manual, separate from Sync → `POST /api/knowledge-wiki/distill` → result summary popup
- Row actions: Markdown / PDF / copy path / delete

Frontend client: `application/web/src/api.ts` (`distillKnowledgeWiki`, etc.).

### 6) MCP (`use-knowledge-wiki`)

[`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) — same pattern as use-vault.

AgentCore Runtime deploy:

```bash
# Prefer setting knowledge_wiki_api_url (public FastAPI base) in application/config.json
python installer.py --use-knowledge-wiki-only
python uninstaller.py --use-knowledge-wiki-only   # remove
```

Local MCP:

- **Tools**: `wiki_health`, `wiki_distill`, `wiki_tree`, `wiki_list`, `wiki_read`, `wiki_search`, `wiki_grep`, `wiki_graph`
- **Skills over MCP**: `skill://my-knowledge-wiki/SKILL.md` (`server/discover` → `skills/list`)
- **MCP Apps**: `ui://knowledge-wiki/viewer.html` (graph viewer for `wiki_graph` only)

```bash
cd MCP/use-knowledge-wiki
export PORT=8011
# To delegate distill to host Bedrock:
# export KNOWLEDGE_WIKI_API_URL=http://127.0.0.1:8501
python mcp_server_use_knowledge_wiki.py
```

`application/config.json`:

```json
"use_knowledge_wiki_local": true,
"use_knowledge_wiki_mcp_url": "http://127.0.0.1:8011/mcp"
```

Register `use-knowledge-wiki` in `mcp.list` / `favorite_tools.json`. Local URLs do not use SigV4; SigV4 is attached only for AgentCore Runtime URLs (`mcp_config.get_use_knowledge_wiki_mcp_url`).

Filesystem mode (default): `SESSION_STORAGE_DIR` + kit. HTTP mode: `KNOWLEDGE_WIKI_API_URL` → the wiki/distill API above.

Default `actor_id`: `kyopark2014@gmail.com` (if only a nickname arrives, the server normalizes to the default).

### wiki_graph implementation

A read tool that turns the `[[wikilink]]`s between wiki pages into nodes and edges and shows them as a graph. It uses no LLM or embeddings: it just extracts links from markdown with a regex. Of the MCP tools, only `wiki_graph` is bound to an MCP App (`ui://knowledge-wiki/viewer.html`). The other read tools return JSON text only, so no raw-JSON panel appears in the host UI.

![wiki_graph result (sample-wiki)](MCP/use-knowledge-wiki/docs/wiki-graph.png)

**Meaning**: In a distilled wiki, entities point at each other with `[[links]]`, so the link structure is a map of the knowledge. When unrelated documents are distilled together they split into differently colored clusters (above: Entra ID/gateway in blue, Samsung insurance in orange). Large nodes are central concepts that receive many links; gray dots are documents not linked to any entity. Question answering follows `_index.md` → `wiki_read` and does not call `wiki_graph`; it is for people to inspect the wiki's structure.

**Call path**:

```text
wiki_graph (MCP/use-knowledge-wiki/wiki_apps.py)
  → wiki_client.call("graph", limit=200)        # S3 pull → kit, or HTTP /wiki/graph
  → knowledge_wiki.wiki_query.graph()
  → CallToolResult(structured_content={ok, kind:"graph", nodes, edges})
  → host forwards it to the viewer iframe as ui/notifications/tool-result
  → ui/dist/wiki-viewer.html draws a force-directed graph on a canvas
```

**`graph()` processing** (`knowledge_wiki/wiki_query.py`):

1. Walk every `.md`, skipping `_schema.md`, `SKILL.md` and `sources/`. This keeps illustrative example links (`[[slug]]`, `[[A]]`, ...) from becoming fake nodes.
2. The node id is the file name (slug). Files that share a slug, such as `entities/entra-id.md` and `metrics/entra-id.md`, merge into one node and all their paths are recorded in `paths`.
3. Each `[[target]]` in the body (for `[[a|alias]]`, the part before `|`) becomes an edge. Self-links, duplicates and links to pages that do not exist are dropped. Collection stops when edges reach `limit` (default 200).
4. Connected components are computed without the hubs (`_index`, `escalations`) and assigned as `group`. Nodes that have an entity file are used as seeds first, so a cluster is named after an entity; isolated nodes get an empty `group`.

```json
{
  "nodes": [{"id": "entra-id", "path": "entities/entra-id.md",
             "paths": ["entities/entra-id.md", "metrics/entra-id.md"],
             "name": "entra-id.md", "kind": "entity", "group": "llm-gateway-poc"}],
  "edges": [{"from": "entra-id", "to": "app-roles", "from_path": "entities/entra-id.md"}]
}
```

`kind` is `entity` (has a file under entities/), `hub` (`_index`, `escalations`) or `document` (anything else). The existing fields (`id`, `path`, `name`, `from`, `to`, `from_path`) are kept and only `paths`, `kind` and `group` were added, so callers of the HTTP `/wiki/graph` stay compatible.

**Viewer** (`MCP/use-knowledge-wiki/ui/dist/wiki-viewer.html`): reads `nodes`/`edges` from the `structuredContent` received in the `message` event and draws them on a canvas without any library. Node size reflects the number of links and color reflects `group`; you can drag nodes or click one to highlight its neighbors.

**Limits**: Relation names (`sells`, `governed_by`, ...) are not carried on edges, so their meaning requires reading `relations/*.md`. If `limit` is hit, edges from later files in walk order are dropped, and labels overlap once there are several hundred nodes.

### 7) Differences from Anthropic original (summary)

| Item | Anthropic cookbook | This repository |
|------|-------------------|-----------|
| Runtime | Managed Agents (beta) | FastAPI + local LangGraph |
| Distill | Multi-agent Dynamic Workflow | Single kit + ThreadPool + Bedrock JSON |
| Prompts | Notebook inline / Managed Agent system (tool-calling) | `prompts/*` — **roles · order only referenced**; wording rewritten for JSON output |
| Source ingest | EDGAR fetch + normalize | UI upload + FMP OCR |
| Query | Ask session mounts Memory Store | MCP(S3)/API/`wiki_query` + Agent Skills |
| Reuse | Notebook | Copy `knowledge_wiki/` package |

## Operation Architecture

```mermaid
flowchart TB
  subgraph UI["Web UI FastAPI + React"]
    SPA["web/ React SPA"]
    API["server.py / api/*"]
    TS[task_store SQLite]
  end

  subgraph Agent["application/ Agent"]
    RA["chat.run_agent"]
    RLA["run_langgraph_agent"]
    SG["langgraph_agent StateGraph"]
    CM[call_model]
    TN[ToolNode]
  end

  subgraph Skills["Skills"]
    SM[skill.py SkillManager]
    SK["skills/*/SKILL.md"]
    GSI[get_skill_instructions]
  end

  subgraph MCP["MCP"]
    CFG[mcp_config.py]
    SRV["mcp_server_* / remote gateway"]
    CLI[MCPAdapter]
  end

  subgraph AWS["AWS"]
    BR[Bedrock Runtime]
    S3[(S3)]
    MEM[AgentCore Memory]
  end

  SPA --> API
  API --> TS
  API -->|SSE| RA
  RA --> RLA
  RLA --> SG
  SG --> CM
  CM --> TN
  TN --> CM
  CM --> BR
  RLA --> CLI
  CLI --> SRV
  CFG --> SRV
  RLA --> GSI
  GSI --> SM
  SM --> SK
  TN --> S3
  SRV --> MEM
```

| Feature | Module | Description |
|------|------|------|
| Chat (SSE) | `api/routes_chat.py` → `chat.run_agent` | Per-task streaming chat |
| Agent | `langgraph_agent` + MCP/Skills | ReAct loop, checkpoint |
| Images | `build_human_message_with_files` | Pass images as multimodal HumanMessage |
| Knowledge Wiki | `api/routes_knowledge_wiki.py` + MCP `use-knowledge-wiki` | Document upload · distill · wiki query |
| Memory | Sidebar Memory toggle + MCP `memory` | AgentCore Memory store/query |

## Web UI

### Stack

| Layer | Stack |
|--------|------|
| Backend | FastAPI, uvicorn (`application.server:app`, port **8501**) |
| Frontend | React 19 + TypeScript + Vite (`application/web/`) |
| Persistence | SQLite `application/data/tasks.db` (local) |
| Auth | HttpOnly cookie `agent_user_id` |

### Main APIs

| Method | Path | Description |
|--------|------|------|
| GET/POST/DELETE | `/api/session` | User session cookie |
| GET/PATCH | `/api/config` | Model · Skill · MCP lists/defaults |
| CRUD | `/api/tasks` | Create · update · delete tasks |
| POST | `/api/tasks/{id}/chat` | SSE chat stream |
| POST | `/api/files/upload` | Image upload to S3 |
| * | `/api/knowledge-wiki/*` | Knowledge Wiki upload · sync · distill · query |
| GET | `/api/health` | Health check |

### Settings in the UI

Per Task in the sidebar / Config:

- **Model** — Bedrock / Mantle display name
- **Skills** — checklist from `application/skills.list`
- **MCP servers** — checklist from `application/mcp.list`
- **Memory** — when on, saves chat + auto-connects `memory` MCP
- **Guardrail** — applies Bedrock Guardrail when configured

Default Skill/MCP values are stored in `config.json` as `default_skills`, `default_mcp_servers` and can be changed in the Web UI.

### Directory layout (application/)

```text
application/
├── server.py                 # FastAPI entry + SPA serve
├── runtime_mode.py           # local: chat.run_agent
├── chat.py                   # LLM, create_agent, run_langgraph_agent
├── langgraph_agent.py        # StateGraph + builtin tools
├── skill.py / skills/        # SKILL.md-based skills
├── mcp_config.py / mcp_server_*.py
├── task_store.py             # tasks.db
├── api/                      # routes_auth, chat, config, files, knowledge_wiki, tasks
├── web/                      # React SPA (src/, dist/)
├── mcp.list / skills.list
└── config.json               # (gitignore) AWS · S3 · API keys
```

## Agent Skills

[Agent Skills](https://agentskills.io/specification) are reusable instruction packages that teach an AI agent how to perform specific tasks. Context is managed as discovery → activation → execution.

### Progressive Disclosure

The system prompt includes only skill **names and descriptions** as XML; detailed instructions are loaded by the agent via `get_skill_instructions` **only when needed**.

```xml
<available_skills>
  <skill>
    <name>pdf</name>
    <description>Read/merge/split/OCR/form handling for PDF files, etc.</description>
  </skill>
</available_skills>
```

### Skill layout

```text
skills/
├── docx/
├── last30days/
├── pdf/
├── ppt-translator/
└── pptx/
```

| Skill | Description |
|------|------|
| pdf / docx / pptx | Document create · edit |
| ppt-translator | PPT translation |
| last30days | Research topics from the last 30 days |

Behavior is owned by `SkillManager` in [skill.py](./application/skill.py). The skill list chosen on a Web UI Task is passed through `build_skill_prompt()` into the system prompt.

## LangGraph Agent

Request flow:

1. Web UI `POST /api/tasks/{id}/chat` (SSE)
2. `runtime_mode.run_agent` → `chat.run_agent`
3. If images are attached, build a multimodal `HumanMessage` via `build_human_message_with_files`
4. `create_agent` — builtin tools + optional MCP + skill tools
5. `langgraph_agent.buildChatAgentWithHistory` — keep per-Task chat via checkpoint
6. `astream(stream_mode="messages")` → notification queue → SSE (`token` / `tool` / `done`)

Example builtin tools: `execute_code`, `write_file`, `read_file`, `bash`, `upload_file_to_s3`, `get_current_time`, `get_skill_instructions`

## MCP

The core MCP is [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki). It speaks Streamable-HTTP and provides **Skills over MCP** + **MCP Apps**. The Agent queries/searches the distilled `wiki/`, not originals, and can trigger distill when needed.

### Features

| Item | Detail |
|------|------|
| Role | Per-user Knowledge Wiki query · search · distill trigger |
| Transport | Streamable-HTTP (`stateless_http`) — local `:8011` or AgentCore Runtime |
| Skills | `skill://my-knowledge-wiki/SKILL.md` — wiki Q&A rules · tool guidance |
| MCP Apps | `ui://knowledge-wiki/viewer.html` — viewer that draws `wiki_graph` results as a graph |
| Scope | Per-`actor_id` (logged-in user) session wiki. Default `kyopark2014@gmail.com` only when empty |

### Tools

| Tool | Kind | Behavior |
|------|------|------|
| `wiki_health` | tool | Storage health |
| `wiki_distill` | tool | extract → resolve → analyze → organize (needs host FastAPI + Bedrock) |
| `wiki_tree` / `wiki_list` / `wiki_read` | tool | Tree · list · page body (JSON text, no UI) |
| `wiki_search` / `wiki_grep` | tool | Full-text / regex search (JSON text, no UI) |
| `wiki_graph` | app | Wikilink graph (nodes/edges/group) + interactive viewer |

Paths are wiki-relative (e.g. `entities/acme.md`, `_index.md`). The Agent starts from `_index.md` or `wiki_tree`, keeps `[source \| as-of]` on facts, and does not guess missing pages. Call `wiki_distill` only when the user asks to rebuild/distill.

### Operating modes

```text
Agent / MCP client
        │
        ▼
use-knowledge-wiki MCP
        │
        ├─ KNOWLEDGE_WIKI_API_URL set → HTTP /api/knowledge-wiki/wiki/* (+ /distill)
        └─ unset (default)           → SESSION_STORAGE_DIR/{user}/knowledge-wiki/wiki/ (kit)
```

1. **Filesystem (default)** — reads local wiki directly via `SESSION_STORAGE_DIR` + `knowledge_wiki` kit. Distill needs an LLM, so `wiki_distill` fails in this mode alone.
2. **HTTP** — set `KNOWLEDGE_WIKI_API_URL` to the FastAPI base to delegate query · search · distill to the host API. Distill POSTs then polls `/distill/status`.

For local run · `config.json` keys · AgentCore deploy, see [### 6) MCP (`use-knowledge-wiki`)](#6-mcp-use-knowledge-wiki).

## Deploy

### Infrastructure

`installer.py` configures Secrets · S3 · Agent IAM · AgentCore Memory · Web Search Gateway · CloudFront. **It does not create OpenSearch / Bedrock Knowledge Base.**

```bash
pip install boto3
python installer.py
# MCP Runtime only: python installer.py --use-knowledge-wiki-only
```

Remove: `python uninstaller.py`

### Application

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_local.sh
```

Containers start with `uvicorn application.server:app --host 0.0.0.0 --port 8501`; health check is `GET /api/health`.

## Results

After choosing the Knowledge Wiki menu, click Register and select documents to use. OCR then converts document content to markdown.

<img width="707" height="234" alt="image" src="https://github.com/user-attachments/assets/b0058e8d-d23d-4370-b033-7db0bbd23e10" />

Click Distill to run the conversion as shown below.

<img width="409" height="384" alt="image" src="https://github.com/user-attachments/assets/48123134-5194-42d3-9c4b-c1c89384e29b" />

Searching afterward yields results like these.

<img width="841" height="385" alt="image" src="https://github.com/user-attachments/assets/5a8ab7ed-f588-489c-8514-3c42309748bd" />

<img width="838" height="406" alt="image" src="https://github.com/user-attachments/assets/d31a8760-ce48-499b-9fa4-e3c968e876a9" />


## Reference

- [anthropics / skills](https://github.com/anthropics/skills)
- [Agent Skills](https://agentskills.io/home)
- [Claude Code Skills](https://support.claude.com/en/articles/12512176-what-are-skills)
- [Agent Skills for Strands Agents SDK](https://github.com/aws-samples/sample-strands-agents-agentskills)
- [Open Agent Skills](https://skills.sh/)
- [agentic-work](https://github.com/kyopark2014/agentic-work) — FastAPI UI + AgentCore Runtime for production deploy
