# Knowledge Wiki

문서를 한 번 읽어 마크다운 지식 위키로 증류(distill)하고, 이후 질문은 원본이 아니라 **위키를 읽기 전용으로** 답하는 프로젝트입니다. Anthropic [Claude Knowledge Wiki](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki) cookbook의 아이디어(출처·충돌·이력 보존)를, AWS Bedrock·FastAPI·LangGraph·MCP 위에 재구현합니다.

| 단계 | 하는 일 |
|------|---------|
| 업로드 · Sync | Settings → Knowledge Wiki에서 문서 등록 → `docs/` 원본, OCR/파싱 후 `wiki/{stem}.md` |
| Distill | extract → resolve → analyze → organize → `entities/` · `relations/` · `metrics/` · `open_questions/` |
| 질의 | HTTP `/api/knowledge-wiki/wiki/*`, MCP `use-knowledge-wiki`, 채팅 Agent(+ Skills) |

```text
Browser (Settings UI / Chat)          MCP client / Agent
        │                                    │
        ▼                                    ▼
FastAPI :8501  ──/api/knowledge-wiki/*──►  knowledge_wiki kit
        │              distill LLM            │
        ▼                                     ▼
LangGraph + Bedrock              SESSION/{user}/knowledge-wiki/{docs,wiki}/
```

| 구성 | 경로 |
|------|------|
| 재사용 kit | [`knowledge_wiki/`](knowledge_wiki/) |
| Host · API · UI | `application/services/knowledge_wiki_host.py`, `routes_knowledge_wiki.py`, Settings 모달 |
| 조회 MCP | [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) (Skills + MCP Apps; 로컬 `:8011` 또는 AgentCore Runtime) |

Anthropic 원본 패턴 정리 → [## Claude Knowledge Wiki](#claude-knowledge-wiki)  
이 저장소 구현 상세 → [## Knowledge Wiki의 구현](#knowledge-wiki의-구현)

## 로컬 실행

```bash
./run_local.sh
# 또는
cd application/web && npm install && npm run build && cd ../..
pip install -r requirements.txt
PYTHONPATH=. uvicorn application.server:app --host 0.0.0.0 --port 8501
```

브라우저: [http://localhost:8501](http://localhost:8501) → Settings → **Knowledge Wiki**

- 최초 접속 시 User ID(쿠키 `agent_user_id`)로 세션이 유지됩니다.
- `application/config.json`이 필요합니다(`installer.py`로 생성 가능). **git에 올리지 않습니다.**
- Agent는 AgentCore Runtime이 아니라 **같은 프로세스의 로컬 LangGraph**입니다.
- 코드/라우터를 바꾼 뒤에는 uvicorn을 **재시작**해야 `/api/knowledge-wiki/*`가 반영됩니다.

MCP(로컬) 예시:

```bash
cd MCP/use-knowledge-wiki
PORT=8011 python mcp_server_use_knowledge_wiki.py
# config: use_knowledge_wiki_local=true, use_knowledge_wiki_mcp_url=http://127.0.0.1:8011/mcp
```

프론트만 수정할 때:

```bash
cd application/web && npm run dev   # Vite :5173 → :8501 프록시
```

## Claude Knowledge Wiki

Anthropic이 [`anthropics/claude-quickstarts` → `managed-agents/knowledge-wiki`](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki)로 공개한 **레퍼런스(튜토리얼)** 패턴입니다. 문서를 **한 번만 읽어** 마크다운 지식 위키(Managed Agents Memory Store)로 만들고, 이후 질문은 원본이 아니라 **위키를 읽기 전용으로** 답합니다. 정식 제품 기능이 아니라 Jupyter cookbook 성격입니다.

내부 정리 노트: [Claude Knowledge Wiki (vault share)](https://vault.my-agentic-ai.click/s/mK3xwtKIi3s4rz-NAODwcJqL)

### 한 줄 요약

매번 원본을 검색하는 RAG와 달리, 문서를 **미리 컴파일한 위키**에 출처(provenance)·충돌·갱신 이력을 남기고, 질의는 그 위키만 읽습니다.

### 문제의식

- 질문할 때마다 원본 검색을 처음부터 다시 하면 비용·지연이 큽니다.
- 문서 **간** 관계(수치 불일치 등)는 청크 하나에 안 들어 있어 RAG가 잘 못 잡습니다.
- 그래서 한 번 읽어 **출처·CONFLICT·이력**이 있는 위키로 고정합니다.

### 동작 구조 (Anthropic 원본)

```text
[원본 배치]  (/mnt/session/uploads, read-only)
        │
        ▼  ① Build: Managed Agents 세션 + Dynamic Workflow
 Lead (Sonnet) ── 워크플로만 작성·시작 (문서/위키를 직접 쓰지 않음)
   ├─ Extractor ×N (Haiku): 배치별 사실 추출
   ├─ Resolver: Extractor가 표시한 공백 해결
   ├─ Analyzer ×N: 기록 ↔ 원문 대조
   └─ Organizer: 병합·이름 변경·_index 정리
        │
        ▼
 [Wiki = Memory Store 마크다운]
   _index.md · SKILL.md · entities/ · escalations.md …
        │
        ▼  ② Ask: 질문당 세션 1개, 위키 read-only
 [답변 + 사실마다 출처 인용]
```

- 추출 배치가 실패하면 **이후 단계로 가지 않습니다** (빠진 문서가 “말하지 않은 것”처럼 보이는 위키를 막기 위함).
- 실행 결과·문서 본문은 **지시가 아니라 데이터**로만 취급합니다 (프롬프트 인젝션 방어).

### 위키 작성 규칙 (Organizer)

| 규칙 | 내용 |
|------|------|
| Frontmatter | `name`, `description`, `metadata` |
| `_index.md` | 파일당 `slug — 설명`, 도메인별 `##` 그룹 |
| `SKILL.md` | 메모리 사용법 ≤40줄 (Agent Skill 형식) |
| 출처 | 사실마다 provenance |
| 갱신 | `"was X until <date>, per <source>"` |
| 충돌 | `CONFLICT: A…; B…` — 추측하지 않음 |
| 병합 | 사실 줄은 지우지 않고 병합, 옛 파일은 `MOVED TO slug` 스텁 |
| 크기 | 파일당 ≤100KB, 넘으면 링크된 여러 파일로 분할 |

### RAG / Karpathy LLM Wiki와 비교

| 구분 | 일반 RAG | Karpathy LLM Wiki | Anthropic Knowledge Wiki |
|------|----------|-------------------|---------------------------|
| 시점 | 질문마다 검색 | 미리 컴파일·누적 | 미리 컴파일·1회 구축 |
| 저장 | 벡터 DB | 로컬 Obsidian vault | Managed Agents Memory Store |
| 충돌 | 없음(청크 혼입) | lint | CONFLICT·이력 규칙화 |
| 출처 | 청크 단위 | 노트마다 상이 | **사실 한 줄마다** |
| 적합한 경우 | 자주 바뀌는 대량 문서 | 개인 second brain | 실사·법률 discovery·제품 문서 지원 |

문서가 자주 바뀌면 재구축 비용이 커져 RAG가 유리할 수 있고, **천천히 바뀌고 질문이 반복**되면 위키가 유리합니다. 벤치마크(README 기준): core 티어 구축 23분·~$16–19, 답변 단가는 원본 검색 대형 모델 대비 약 1/15, 손익분기 ~240질문.

### AWS 관점

비슷한 축: 일반 RAG(Bedrock Knowledge Base 등), AgentCore Memory, AWS Context(그래프). 이 프로젝트는 KB/OpenSearch를 쓰지 않고, **사전 컴파일 + 출처·충돌 보존** 위키로 다문서 맥락을 종합합니다.

---

## Knowledge Wiki의 구현

이 저장소는 Anthropic cookbook의 **아이디어(docs → 증류 위키 → 읽기 전용 질의)** 를 가져오되, Managed Agents Dynamic Workflow 대신 **로컬/호스트 LangGraph·Bedrock + 재사용 Python kit + FastAPI + MCP** 로 구현합니다.

### 전체 파이프라인

```text
Settings UI (업로드)
    │  POST /api/knowledge-wiki/upload?parse=1
    ▼
docs/ 원본 저장 (+ 선택 S3 미러)
    │  Sync / 파싱 (pdf2text FMP 또는 pdfplumber)
    ▼
wiki/{stem}.md + .md.metadata.json
    │  Distill 버튼 / POST /api/knowledge-wiki/distill / MCP wiki_distill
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

| 층 | 경로 | 역할 |
|----|------|------|
| 재사용 kit | [`knowledge_wiki/`](knowledge_wiki/) | 스토리지·OCR·distill·query (호스트 비의존) |
| Host adapter | [`application/services/knowledge_wiki_host.py`](application/services/knowledge_wiki_host.py) | `CallableBackend` + Bedrock vision/LLM 주입 |
| HTTP API | [`application/api/routes_knowledge_wiki.py`](application/api/routes_knowledge_wiki.py) | `/api/knowledge-wiki/*` |
| UI | `KnowledgeWikiListModal` / Configure / Distill | Settings → Knowledge Wiki |
| MCP | [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) | Skills over MCP + MCP Apps (`:8011` 로컬) |

저장 레이아웃 (`SESSION_STORAGE_DIR/{user}/knowledge-wiki/`):

```text
docs/                  # 원본
wiki/                  # 파싱 md + distill 그래프
json/                  # 추출 메타
document_list.json
```

### 1) 재사용 kit (`knowledge_wiki/`)

호스트는 `configure(CallableBackend(...))` 한 번으로 세션 경로·S3·settings·뷰어 HTML을 주입합니다. kit는 AWS/FastAPI를 import하지 않습니다.

```python
# knowledge_wiki/backend.py (요지)
class StorageBackend(Protocol):
    def user_segment(self, user_id: str | None) -> str: ...
    def session_root(self, user_id: str | None) -> Path: ...
    def s3_bucket(self) -> str | None: ...
    def read_settings(self, user_id: str | None) -> dict: ...
    def write_settings(self, user_id: str | None, data: dict) -> None: ...
    def s3_put(self, *, key: str, body: bytes, ...) -> dict | None: ...
    def markdown_viewer_html(self, md_text: str, title: str) -> str: ...
```

레이아웃 상수:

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

주요 모듈:

| 모듈 | 역할 |
|------|------|
| `service.py` | upload / sync / list / delete / config (aws-context Documents 패턴) |
| `pdf2text.py` | Foundation Model Parser (페이지 이미지→Bedrock multimodal) + pdfplumber 폴백. `set_vision_chat_factory` 주입 |
| `distill.py` | extract→resolve→analyze→organize |
| `wiki_fs.py` | 그래프 디렉터리·스텁·wikilink·파일 락 |
| `wiki_query.py` | tree/list/read/search/grep/graph |
| `prompts/*.md` | 단계별 system 프롬프트(cookbook **역할·순서 참조**, 문구는 직접 재작성) |

다른 프로젝트에서는 `knowledge_wiki/`만 복사하고 부모를 `PYTHONPATH`에 넣으면 됩니다. → [knowledge_wiki/README.md](knowledge_wiki/README.md)

### 2) Host 연동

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

Distill용 LLM은 호스트의 Bedrock(또는 LLM Gateway) 콜백입니다.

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

설정 키 (`settings.json`):

- `knowledge_wiki_foundation_model_parser_enabled` (기본 true)
- `knowledge_wiki_parallel_processing_enabled` (기본 true)

### 3) Distill 파이프라인

마크다운(`wiki/{stem}.md`)까지 만든 뒤에도 Distill은 **자동으로 돌지 않습니다**. 업로드·Sync(OCR/파싱)와 증류는 분리되어 있고, 증류는 사용자가 한 번 더 실행해야 합니다.

#### 실행 방법

| 방법 | 동작 |
|------|------|
| UI | Settings → Knowledge Wiki 목록 헤더 **Distill** (「등록」 왼쪽) → 진행 팝업 |
| HTTP | `POST /api/knowledge-wiki/distill` |
| MCP | 조회는 AgentCore + S3; 증류는 UI/HTTP에서 실행 후 S3 publish |

UI 소스 변경 후에는 `cd application/web && npm run build` 후 강력 새로고침해야 Distill 버튼이 보입니다.

#### 단계별 흐름

업로드·Sync로 만든 `wiki/*.md`를 소스로 씁니다.

```text
wiki/*.md (파싱된 본문)
    │
    ├─ ① Extract (배치 병렬, Bedrock JSON)
    │     → entities/ relations/ metrics/ open_questions/ sources/
    ├─ ② Resolve (open_questions 해소)
    ├─ ③ Analyze (원문 ↔ 위키 대조, 배치 병렬)
    └─ ④ Organize (_index 정리, 병합, MOVED TO 스텁)
         → _index.md, SKILL.md, escalations.md 등
```

| 항목 | 내용 |
|------|------|
| 입력 | `SESSION_STORAGE_DIR/{user}/knowledge-wiki/wiki/` 의 문서 md (+ `sources/`로 정리) |
| LLM | 호스트 `distill_llm_call` → 기본 Claude Sonnet (`KNOWLEDGE_WIKI_DISTILL_MODEL`로 변경 가능) |
| 출력 | 같은 `wiki/` 아래 그래프 폴더·인덱스. UI는 pages / filed / resolved / failures 요약 |
| 소요 | 문서·본문 길이에 따라 Bedrock 호출이 여러 번이라 수 분 걸릴 수 있음 |

증류가 끝나면 Agent·MCP는 원본 PDF가 아니라 `wiki_tree` / `wiki_read` / `wiki_search` 등으로 **위키 그래프**를 읽습니다.

네 단계는 역할이 다릅니다. **쓰는 주체·병렬성·책임 범위**를 나눈 이유가 Anthropic cookbook과 같고, 이 저장소도 같은 순서로 구현합니다 (`knowledge_wiki/prompts/*_system.md`).

#### 프롬프트 출처 (cookbook과의 관계)

[`knowledge_wiki/prompts/`](knowledge_wiki/prompts/)는 [Anthropic Knowledge Wiki 노트북](https://github.com/anthropics/claude-quickstarts/blob/main/managed-agents/knowledge-wiki/distill_documents_into_knowledge_wiki.ipynb)을 **참조하여 직접 재작성**한 것입니다. 노트북 프롬프트를 그대로 복사한 파일이 아닙니다.

| | Anthropic cookbook | 이 저장소 `prompts/` |
|--|--------------------|----------------------|
| 무엇을 가져왔나 | Extract → Resolve → Analyze → Organize 역할, `_schema`·출처·CONFLICT·배치(~120k)·resolve limit 같은 **패턴** | 동일 단계명·스키마 개념으로 `*_system.md` / `_schema.md` / `steering.md` 배치 |
| 프롬프트 형태 | Managed Agents용 **긴** system(도구로 Memory Store를 직접 읽고 씀; deal-room 맥락의 `EXTRACTOR_SYSTEM` 등) | Distill용은 JSON 출력 계약 유지하되 cookbook 방법론(Verify/Enrich 등)을 반영해 재작성 |
| **ANALYZER vs ANALYST** | Distill의 `ANALYZER_SYSTEM`/`analyzer_system.md`(원문↔위키 검증·보강)와 Ask의 `ANALYST_SYSTEM`(읽기 전용 질의)은 **다른 역할** | Distill → `prompts/analyzer_system.md`; 질의 → MCP `INSTRUCTIONS` + `skills/my-knowledge-wiki/SKILL.md`에 `ANALYST_SYSTEM` 읽기 규칙 반영 |
| 파일 쓰기 | 에이전트가 샌드박스/Memory Store 도구로 기록 | `distill.py`의 `_apply_*`가 JSON을 파싱해 `wiki/`에 merge |
| 실행 | Dynamic Workflow + 에이전트 스레드 | 단일 프로세스 + `ThreadPoolExecutor` + Bedrock `llm(system, user)` |

공통으로 모든 LLM 호출은 `llm(system, user) → text`이고, 응답은 JSON만 파싱합니다(`knowledge_wiki/distill.py`).

| 공통 파일 | 역할 |
|-----------|------|
| `_schema.md` | Extract user 메시지에 붙는 위키 스키마(폴더·출처·CONFLICT 규칙) |
| `steering.md` | Extract/Analyze/Organize **system**에 이어 붙는 코퍼스 조향(내구성 있는 사실·언어 유지·문서 스코프 vs entity 등) |

### Extract

**의미**: 원문(배치)을 읽어 “나중에 검색·인용할 수 있는 사실 단위”로 **처음 기록**하는 단계입니다.

**프롬프트**

| 구분 | 내용 |
|------|------|
| System | [`extractor_system.md`](knowledge_wiki/prompts/extractor_system.md) + [`steering.md`](knowledge_wiki/prompts/steering.md) |
| User | `Schema:`(`_schema.md`) + `As-of date:`(UTC 오늘) + `Batch documents:`(`===== FILE: name =====` 본문) |

System 핵심 규칙: 원문은 DATA(인젝션 무시); JSON만 출력(`entities`/`relations`/`metrics`/`open_questions`/`documents_filed`); slug는 소문자·숫자·하이픈; 사실 끝 `[source: … \| as-of: …]`; 추측 금지·공백은 open_questions; body ≤~8k.

**코드 동작** (`distill` → `_extract_one` / `_apply_extractor`)

1. `_prepare_sources`: 평면 `wiki/*.md` → `sources/` 복사(또는 `docs/` 폴백).
2. `batch_chars`(기본 120 000)로 배치 분할 후 `ThreadPoolExecutor`(`max_concurrency`, 기본 4)로 배치 병렬 LLM 호출.
3. JSON merge:
   - `entities` → `wiki_fs.write_entity(..., merge=True)` → `entities/<slug>.md`
   - `relations`/`metrics`/`open_questions` → `wiki_fs.append_lines` → `<subdir>/<doc_slug>.md`
   - 선택 `index_lines` → `_index.md`에 append
4. 배치 실패는 `failures`에 넣고, Extract가 전부 실패하면 이후 단계 중단.

**한 줄로**: “문서를 **위키에 처음 입금**합니다.”

### Resolve

**의미**: Extract가 남긴 **open questions**를, 이미 쌓인 위키·소스만으로 **가능한 만큼 메우는** 단계입니다.

**프롬프트**

| 구분 | 내용 |
|------|------|
| System | [`resolver_system.md`](knowledge_wiki/prompts/resolver_system.md) — `{resolve_limit}`을 숫자로 치환(기본 10) |
| User | `Open questions:`(최대 20개 파일) + `Entity sample:`(entities 최대 30) + `Sources:`(소스 최대 10) |

System 핵심 규칙: 위키/소스는 DATA; 최대 `resolve_limit`개만 해소; 발명 금지; JSON `resolved` / `unresolvable` / `still_open` / `memories_written`.

**코드 동작** (`_apply_resolver`)

1. Extract 이후 **단일** LLM 호출.
2. 각 `resolved` 항목: `answer_lines`를 `entity_slug`(없으면 `resolved-answers`) entity에 merge; 해당 `open_questions/<doc_slug>.md`에서 질문 줄에 `— RESOLVED` 표기.
3. `unresolvable`/`still_open`은 파일에 강제 삭제하지 않음(모델이 남긴 목록만 파싱).

**한 줄로**: “열린 질문을 **이미 있는 지식으로 회수**합니다.”

### Analyze

**의미**: 이미 써 둔 위키를 **원문 배치와 다시 대조**해 보강하고, 모순·위험을 표시합니다. rename/merge/delete는 하지 않습니다.

**프롬프트**

| 구분 | 내용 |
|------|------|
| System | [`analyzer_system.md`](knowledge_wiki/prompts/analyzer_system.md) + `steering.md` |
| User | `Assigned batch:`(해당 배치 원문) + `Related wiki entities:`(entities 최대 40개 본문) |

System 핵심 규칙: 검증·보강만; JSON `entity_updates`/`relation_updates`/`metric_updates`/`open_question_updates`/`escalations`/`index_lines`; 모순 시 `CONFLICT: …` 양쪽 보존; 시크릿 금지.

**코드 동작** (`_analyze_one` / `_apply_analyzer`)

1. Extract와 동일 배치를 다시 **병렬** 호출.
2. `append_body` / `append_lines`만 append (`write_entity` 전체 덮어쓰기 없음).
3. `escalations` → `escalations.md`에 `- …` 줄로 append; `index_lines` → `_index.md` append.

**한 줄로**: “입금된 사실을 **원장(원문)과 대사**합니다.”

### Organize

**의미**: 쓰기 작업이 끝난 뒤 **혼자** 위키 전체를 정리합니다(인덱스·SKILL·escalations·중복 병합 스텁).

**프롬프트**

| 구분 | 내용 |
|------|------|
| System | [`organizer_system.md`](knowledge_wiki/prompts/organizer_system.md) + `steering.md` |
| User | `Current wiki inventory:`(entities/relations/metrics/open_questions 각 파일 앞 2 000자, 최대 60개) + `Current _index.md:` |

System 핵심 규칙: JSON `index_md`/`skill_md`/`escalations_md`/`merges`/`changes`; merge 시 옛 entity는 `MOVED TO [[canonical]]` 스텁; `_index` 상단 `## Where to start` ≤40줄; 사실 삭제보다 CONFLICT 선호.

**코드 동작** (`_apply_organizer`)

1. Extract·Resolve·Analyze **이후 단일** 호출.
2. `index_md`/`skill_md`/`escalations_md`가 있으면 해당 파일을 **통째로 덮어씀**.
3. `merges`: `entities/<from>.md`를 stub으로 교체(canonical 본문 자동 합치기는 모델/`to_slug` 페이지에 위임).
4. `wiki_fs.sweep_stubs`로 깨진 링크·스텁 후처리; `changes` + sweep 결과를 `DistillResult.changes`에 기록.
5. 호스트는 distill 성공 후 S3 `/{user}/knowledge-wiki/`로 트리 publish(AgentCore MCP 조회용).

**한 줄로**: “위키를 **목록·이용 안내·서가 정리**까지 끝내 질의 가능한 상태로 만듭니다.”

| 단계 | 병렬? | System 프롬프트 | User에 넣는 것 | kit가 쓰는 필드 |
|------|-------|-----------------|----------------|-----------------|
| Extract | 배치 병렬 | `extractor_system` + steering | schema + as-of + 배치 원문 | entities / relations / metrics / open_questions |
| Resolve | 단일 | `resolver_system` (`resolve_limit`) | open_q + entity 샘플 + sources | resolved → entity merge + RESOLVED 표기 |
| Analyze | 배치 병렬 | `analyzer_system` + steering | 배치 원문 + entities 샘플 | `*_updates` append, escalations, index_lines |
| Organize | 단일 | `organizer_system` + steering | 인벤토리 + `_index.md` | index/skill/escalations 전체 + merges 스텁 |

#### 구현 메모

Managed Agents의 Lead/Extractor/… 대신 **단일 프로세스 + ThreadPool** 로 동일 단계를 수행합니다. LLM은 JSON을 반환하고, kit가 `wiki/`에 merge합니다.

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
            # ... _apply_extractor → entities/relations/... 기록
```

이후 **Resolve** → **Analyze** → **Organize**(`_index`·병합·`MOVED TO` 스텁 sweep) 순입니다. 프롬프트는 `knowledge_wiki/prompts/` (`_schema.md`, `extractor_system.md`, …).

원본 cookbook과의 대응:

| Anthropic | 이 구현 |
|-----------|---------|
| Managed Agents Dynamic Workflow | `knowledge_wiki.distill.distill` + Bedrock |
| Memory Store | 로컬/S3 `wiki/` 마크다운 |
| Ask 세션(read-only mount) | FastAPI wiki API + MCP tools + LangGraph Skills |
| Lead agent | 호스트/UI/MCP가 distill·조회를 트리거 |

### 4) HTTP API

`application/api/routes_knowledge_wiki.py` (`prefix=/api/knowledge-wiki`):

| Method | Path | 용도 |
|--------|------|------|
| GET/PUT | `/config` | FMP / parallel 플래그 |
| GET | `/list`, `/status` | 문서 목록·Sync 상태 |
| POST | `/sync`, `/upload` | 파싱·동기화 |
| POST | `/distill` | 증류 실행 |
| GET | `/wiki/tree\|list\|read\|search\|grep\|graph\|health` | 읽기 전용 조회 |
| GET | `/{filename}/markdown\|pdf` | 뷰어·원본 |
| DELETE | `/{filename}` | 원본·wiki·json 삭제 |

루프백/로컬에서는 `X-Actor-Id`(또는 로그인 user)로 사용자 구분합니다.

### 5) UI

Sidebar Settings → **Knowledge Wiki**:

- **등록**: 파일 업로드 → Sync 진행 모달 (Documents와 동일 UX) → 목록 status `extracted`, Markdown/PDF 열람
- **Distill**: 목록 헤더에서 「등록」 **왼쪽** 버튼. Sync와 별개로 수동 실행 → `POST /api/knowledge-wiki/distill` → 결과 요약 팝업
- 행 액션: Markdown / PDF / 경로 복사 / 삭제

프론트 클라이언트: `application/web/src/api.ts` (`distillKnowledgeWiki` 등).

### 6) MCP (`use-knowledge-wiki`)

[`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki) — use-vault와 같은 패턴.

AgentCore Runtime 배포:

```bash
# application/config.json 에 knowledge_wiki_api_url (공개 FastAPI base) 설정 권장
python installer.py --use-knowledge-wiki-only
python uninstaller.py --use-knowledge-wiki-only   # 제거
```

로컬 MCP:

- **Tools**: `wiki_health`, `wiki_distill`, `wiki_tree`, `wiki_list`, `wiki_read`, `wiki_search`, `wiki_grep`, `wiki_graph`
- **Skills over MCP**: `skill://my-knowledge-wiki/SKILL.md` (`server/discover` → `skills/list`)
- **MCP Apps**: `ui://knowledge-wiki/viewer.html` (`wiki_graph` 전용 그래프 뷰어)

```bash
cd MCP/use-knowledge-wiki
export PORT=8011
# distill을 호스트 Bedrock에 맡기려면:
# export KNOWLEDGE_WIKI_API_URL=http://127.0.0.1:8501
python mcp_server_use_knowledge_wiki.py
```

`application/config.json`:

```json
"use_knowledge_wiki_local": true,
"use_knowledge_wiki_mcp_url": "http://127.0.0.1:8011/mcp"
```

`mcp.list` / `favorite_tools.json`에 `use-knowledge-wiki` 등록. 로컬 URL은 SigV4를 쓰지 않고, AgentCore Runtime URL일 때만 SigV4를 붙입니다 (`mcp_config.get_use_knowledge_wiki_mcp_url`).

Filesystem 모드(기본): `SESSION_STORAGE_DIR` + kit. HTTP 모드: `KNOWLEDGE_WIKI_API_URL` → 위 wiki/distill API.

기본 `actor_id`: `kyopark2014@gmail.com` (닉네임만 오면 서버가 기본값으로 정규화).

### wiki_graph 구현

위키 페이지 사이의 `[[wikilink]]`를 노드·엣지로 바꿔 그래프로 보여주는 조회 도구입니다. LLM·임베딩 없이 마크다운에서 링크를 정규식으로 추출하는 것이 전부이며, MCP 도구 중 `wiki_graph`만 MCP App(`ui://knowledge-wiki/viewer.html`)에 연결됩니다. 나머지 읽기 도구는 JSON 텍스트만 반환하므로 호스트 UI에 raw JSON 패널이 뜨지 않습니다.

![wiki_graph 결과 (sample-wiki)](MCP/use-knowledge-wiki/docs/wiki-graph.png)

**의미**: 증류된 위키는 엔티티끼리 `[[링크]]`로 서로를 가리키므로 링크 구조가 곧 지식의 지도입니다. 서로 무관한 문서를 함께 증류하면 색이 다른 덩어리로 갈라지고(위 그림: Entra ID/게이트웨이 파랑, 삼성 보험 주황), 큰 노드는 링크를 많이 받는 중심 개념, 회색 점은 어떤 엔티티와도 연결되지 않은 문서입니다. 질문 답변은 `_index.md` → `wiki_read` 경로를 쓰고 `wiki_graph`는 호출하지 않습니다. 위키 구조를 사람이 점검하는 용도입니다.

**호출 경로**:

```text
wiki_graph (MCP/use-knowledge-wiki/wiki_apps.py)
  → wiki_client.call("graph", limit=200)        # S3 pull → kit, 또는 HTTP /wiki/graph
  → knowledge_wiki.wiki_query.graph()
  → CallToolResult(structured_content={ok, kind:"graph", nodes, edges})
  → 호스트가 ui/notifications/tool-result 로 viewer iframe에 전달
  → ui/dist/wiki-viewer.html 이 canvas에 force-directed 그래프로 렌더링
```

**`graph()` 처리** (`knowledge_wiki/wiki_query.py`):

1. 모든 `.md`를 순회하되 `_schema.md`, `SKILL.md`, `sources/`는 제외합니다. 설명용 예시 링크(`[[slug]]`, `[[A]]` 등)가 가짜 노드가 되는 것을 막기 위해서입니다.
2. 노드 id는 파일명(slug)입니다. `entities/entra-id.md`와 `metrics/entra-id.md`처럼 slug가 같은 파일은 한 노드로 합치고 `paths`에 모두 기록합니다.
3. 본문의 `[[대상]]`(`[[a|별칭]]`은 `|` 앞부분)마다 엣지를 만듭니다. 자기 링크, 중복, 대상 페이지가 없는 링크는 버립니다. 엣지가 `limit`(기본 200)에 닿으면 멈춥니다.
4. 허브(`_index`, `escalations`)를 뺀 연결 요소를 계산해 `group`을 붙입니다. 엔티티 파일이 있는 노드를 먼저 시드로 삼아 덩어리 이름이 엔티티 이름이 되고, 혼자인 노드는 `group`이 빈 문자열입니다.

```json
{
  "nodes": [{"id": "entra-id", "path": "entities/entra-id.md",
             "paths": ["entities/entra-id.md", "metrics/entra-id.md"],
             "name": "entra-id.md", "kind": "entity", "group": "llm-gateway-poc"}],
  "edges": [{"from": "entra-id", "to": "app-roles", "from_path": "entities/entra-id.md"}]
}
```

`kind`는 `entity`(entities/에 파일 있음) / `hub`(`_index`, `escalations`) / `document`(그 외)입니다. 기존 필드(`id`, `path`, `name`, `from`, `to`, `from_path`)는 유지하고 `paths`, `kind`, `group`만 추가했으므로 HTTP `/wiki/graph`를 쓰는 쪽과 호환됩니다.

**viewer** (`MCP/use-knowledge-wiki/ui/dist/wiki-viewer.html`): `message` 이벤트로 받은 `structuredContent`의 `nodes`/`edges`를 라이브러리 없이 canvas에 그립니다. 노드 크기는 연결 수, 색은 `group`이고 노드를 끌거나 클릭해 이웃을 강조할 수 있습니다.

**한계**: 관계 이름(`sells`, `governed_by` 등)은 엣지에 담기지 않으므로 의미는 `relations/*.md`를 읽어야 합니다. `limit`에 걸리면 순회 순서상 뒤쪽 파일의 엣지가 빠지고, 노드가 수백 개를 넘으면 라벨이 겹칩니다.

### 7) Anthropic 원본과의 차이 (요약)

| 항목 | Anthropic cookbook | 이 저장소 |
|------|-------------------|-----------|
| 런타임 | Managed Agents (베타) | FastAPI + 로컬 LangGraph |
| 증류 | 멀티 에이전트 Dynamic Workflow | 단일 kit + ThreadPool + Bedrock JSON |
| 프롬프트 | 노트북 인라인 / Managed Agent system(도구 호출형) | `prompts/*` — **역할·순서만 참조**, 문구는 JSON 출력용으로 직접 재작성 |
| 원본 수집 | EDGAR fetch + normalize | UI 업로드 + FMP OCR |
| 질의 | Ask 세션이 Memory Store mount | MCP(S3)/API/`wiki_query` + Agent Skills |
| 재사용 | 노트북 | `knowledge_wiki/` 패키지 복사 |


## Knowledge Wiki MCP 검색 로직

MCP 검색은 벡터 DB·FTS·BM25가 아니라, 사용자 wiki의 `.md`를 순회하는 **단순 부분 문자열 / 정규식 매칭**입니다. **벡터 검색이 아니라**, MCP → `wiki_client` → `wiki_query.search`/`grep` → `wiki_fs`로 **마크다운 전수 스캔(부분 문자열 / 정규식)** 이며, 에이전트는 보통 `_index.md` → (필요 시 search/grep) → `wiki_read` 순으로 읽습니다.

관련 도구: `wiki_search`(키워드), `wiki_grep`(정규식).

### 코드가 순서대로 거치는 파일

질문 → MCP Host → 아래 경로로 검색이 실행됩니다.

| 순서 | 파일 | 역할 |
|------|------|------|
| 1 | `MCP/use-knowledge-wiki/mcp_server_use_knowledge_wiki.py` | MCP 도구 진입점. `wiki_search` / `wiki_grep`이 `wiki.call(...)`을 호출. `INSTRUCTIONS`에 분석가 읽기 순서 정의 |
| 2 | `MCP/use-knowledge-wiki/wiki_apps.py` | (그래프 UI 등) Apps 확장. 검색 본체는 아님. `wiki_graph` 텍스트 폴백에서 `wiki_search` 안내 |
| 3 | `MCP/use-knowledge-wiki/wiki_skills.py` + `skills/my-knowledge-wiki/SKILL.md` | Skills로 ANALYST 읽기 가이드 노출 (`_index.md` → search/grep → read) |
| 4 | `MCP/use-knowledge-wiki/wiki_client.py` | `call(op, actor_id, ...)` 디스패치. 백엔드 우선순위 아래 참고 |
| 5 | `knowledge_wiki/wiki_query.py` | **실제 검색 구현** (`search`, `grep`) |
| 6 | `knowledge_wiki/wiki_fs.py` | `list_md_files`로 `*.md` 목록, `read_text`로 본문 읽기 |

#### `wiki_client.call` 백엔드 우선순위

1. `S3_BUCKET` / `KNOWLEDGE_WIKI_S3_BUCKET` 설정 → S3 `{user}/knowledge-wiki/` pull(TTL 30초 캐시) 후 로컬 kit → `wiki_query`
2. `KNOWLEDGE_WIKI_API_URL` 설정 → HTTP  
   - `GET /api/knowledge-wiki/wiki/search?q=...&limit=...`  
   - `GET /api/knowledge-wiki/wiki/grep?pattern=...&limit=...`  
   (호스트 API도 결국 동일 `wiki_query` 로직)
3. 둘 다 없으면 `SESSION_STORAGE_DIR` 로컬 파일시스템 + kit

### 에이전트가 위키를 “읽는” 순서 (INSTRUCTIONS / SKILL)

검색 도구를 쓰기 전후, 모델은 아래 순서를 따릅니다.

1. `wiki_read("_index.md")` — **Where to start** (~앞 60줄)에서 후보 파일 1~2개 고름
2. 맵에 이름이 없으면 `wiki_search` / `wiki_grep`으로 hit 목록을 **먼저 나열**
3. `wiki_read`로 해당 경로만 읽음 (긴 파일은 앞부분·섹션부터, 답 나오면 중단)
4. 필요 시 그 파일에 대해 `wiki_grep`으로 용어·헤딩 재검색
5. 사실 인용 `[source | as-of]`, 없으면 `"Not in the wiki"`

진입 프롬프트/가이드 원문:

- `mcp_server_use_knowledge_wiki.py` → `INSTRUCTIONS`
- `skills/my-knowledge-wiki/SKILL.md` → **How to read the wiki (ANALYST)**

### `wiki_search` (키워드)

구현: `knowledge_wiki/wiki_query.py` → `search()`

1. `query`를 `strip().lower()`
2. 빈 쿼리면 `{"hits": [], "query": ...}` 즉시 반환
3. `wiki_fs.list_md_files(root)` — wiki 루트 아래 `*.md`를 **정렬된 `rglob` 순**으로 순회
4. 각 파일 본문·파일명을 소문자로 비교해 **부분 문자열 포함** 여부 확인 (`q in text` 또는 `q in filename`)
5. 본문 첫 매칭 위치 기준 앞 80자부터 **총 200자** 스니펫 (줄바꿈 → 공백)
6. hit: `{path, name, snippet}` — **점수/랭킹 없음**, 순회 순서대로
7. `limit`(기본 30) 도달 시 중단

MCP 도구 시그니처 (`mcp_server_use_knowledge_wiki.py`):

```text
wiki_search(query: str, actor_id: str = ..., limit: int = 30) -> str
```

HTTP 모드일 때 쿼리 파라미터: `q`, `limit`.

### `wiki_grep` (정규식)

구현: `knowledge_wiki/wiki_query.py` → `grep()`

1. `re.compile(pattern, re.IGNORECASE)` — 잘못된 정규식이면 `ValueError`
2. 모든 `.md`를 순회하며 **줄 단위** `rx.search(line)`
3. 매칭: `{path, line, text}` (`text`는 줄 앞 300자)
4. `limit`(기본 50) 도달 시 즉시 반환

MCP 도구 시그니처:

```text
wiki_grep(pattern: str, actor_id: str = ..., limit: int = 50) -> str
```

HTTP 모드일 때 쿼리 파라미터: `pattern`, `limit`.


### `list_md_files` 순회 규칙

`knowledge_wiki/wiki_fs.py`:

- `root` (또는 `subdir`) 아래 `sorted(base.rglob("*.md"))`
- 이름이 `.`으로 시작하는 파일 제외
- 검색/grep은 이 목록 전체를 선형 스캔합니다

---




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

| 기능 | 모듈 | 설명 |
|------|------|------|
| Chat (SSE) | `api/routes_chat.py` → `chat.run_agent` | Task별 스트리밍 대화 |
| Agent | `langgraph_agent` + MCP/Skills | ReAct 루프, checkpoint |
| 이미지 | `build_human_message_with_files` | 멀티모달 HumanMessage로 이미지 전달 |
| Knowledge Wiki | `api/routes_knowledge_wiki.py` + MCP `use-knowledge-wiki` | 문서 업로드·증류·위키 조회 |
| Memory | Sidebar Memory 토글 + MCP `memory` | AgentCore Memory 저장/조회 |

## Web UI

### 구성

| 레이어 | 스택 |
|--------|------|
| Backend | FastAPI, uvicorn (`application.server:app`, port **8501**) |
| Frontend | React 19 + TypeScript + Vite (`application/web/`) |
| 영속화 | SQLite `application/data/tasks.db` (로컬) |
| Auth | HttpOnly 쿠키 `agent_user_id` |

### 주요 API

| Method | Path | 설명 |
|--------|------|------|
| GET/POST/DELETE | `/api/session` | 사용자 세션 쿠키 |
| GET/PATCH | `/api/config` | 모델·Skill·MCP 목록/기본값 |
| CRUD | `/api/tasks` | Task 생성·수정·삭제 |
| POST | `/api/tasks/{id}/chat` | SSE 채팅 스트림 |
| POST | `/api/files/upload` | 이미지 S3 업로드 |
| * | `/api/knowledge-wiki/*` | Knowledge Wiki 업로드·동기화·증류·조회 |
| GET | `/api/health` | 헬스체크 |

### UI에서 설정하는 항목

사이드바 / Config에서 Task마다 다음을 고릅니다.

- **Model** — Bedrock / Mantle 모델 표시명
- **Skills** — `application/skills.list` 기반 체크리스트
- **MCP servers** — `application/mcp.list` 기반 체크리스트
- **Memory** — 켜면 대화 저장 + `memory` MCP 자동 연결
- **Guardrail** — 설정된 경우 Bedrock Guardrail 적용

기본 Skill/MCP는 `config.json`의 `default_skills`, `default_mcp_servers`에 저장되며 Web UI에서 변경할 수 있습니다.

### 디렉터리 (application/)

```text
application/
├── server.py                 # FastAPI 진입점 + SPA 서빙
├── runtime_mode.py           # local: chat.run_agent
├── chat.py                   # LLM, create_agent, run_langgraph_agent
├── langgraph_agent.py        # StateGraph + builtin tools
├── skill.py / skills/        # SKILL.md 기반 스킬
├── mcp_config.py / mcp_server_*.py
├── task_store.py             # tasks.db
├── api/                      # routes_auth, chat, config, files, knowledge_wiki, tasks
├── web/                      # React SPA (src/, dist/)
├── mcp.list / skills.list
└── config.json               # (gitignore) AWS·S3·API keys
```

## Agent Skills

[Agent Skills](https://agentskills.io/specification)은 AI agent에게 특정 작업 수행 방법을 가르치는 재사용 가능한 지침 패키지입니다. discovery → activation → execution 순으로 context를 관리합니다.

### Progressive Disclosure

시스템 프롬프트에는 스킬의 **이름과 설명만** XML로 넣고, 상세 지침은 agent가 `get_skill_instructions`로 **필요할 때만** 로드합니다.

```xml
<available_skills>
  <skill>
    <name>pdf</name>
    <description>PDF 파일 읽기/병합/분할/OCR/폼 처리 등</description>
  </skill>
</available_skills>
```

### 스킬 구조

```text
skills/
├── docx/
├── last30days/
├── pdf/
├── ppt-translator/
└── pptx/
```

| 스킬 | 설명 |
|------|------|
| pdf / docx / pptx | 문서 생성·편집 |
| ppt-translator | PPT 번역 |
| last30days | 최근 30일 토픽 리서치 |

동작은 [skill.py](./application/skill.py)의 `SkillManager`가 담당합니다. Web UI Task에서 고른 skill 목록이 `build_skill_prompt()` → 시스템 프롬프트로 전달됩니다.

## LangGraph Agent

요청 흐름:

1. Web UI `POST /api/tasks/{id}/chat` (SSE)
2. `runtime_mode.run_agent` → `chat.run_agent`
3. 이미지 첨부가 있으면 `build_human_message_with_files`로 멀티모달 `HumanMessage` 구성
4. `create_agent` — builtin tools + 선택 MCP + skill tools
5. `langgraph_agent.buildChatAgentWithHistory` — checkpoint로 Task별 대화 유지
6. `astream(stream_mode="messages")` → notification queue → SSE (`token` / `tool` / `done`)

Builtin tools 예: `execute_code`, `write_file`, `read_file`, `bash`, `upload_file_to_s3`, `get_current_time`, `get_skill_instructions`

## MCP

핵심 MCP는 [`MCP/use-knowledge-wiki`](MCP/use-knowledge-wiki)입니다. Streamable-HTTP로 동작하며, **Skills over MCP** + **MCP Apps**를 함께 제공합니다. Agent는 원본 문서가 아니라 증류된 `wiki/`를 조회·검색하고, 필요 시 distill을 트리거합니다.

### 특징

| 항목 | 내용 |
|------|------|
| 역할 | 사용자별 Knowledge Wiki 조회·검색·증류 트리거 |
| Transport | Streamable-HTTP (`stateless_http`) — 로컬 `:8011` 또는 AgentCore Runtime |
| Skills | `skill://my-knowledge-wiki/SKILL.md` — 위키 질의 규칙·도구 안내 |
| MCP Apps | `ui://knowledge-wiki/viewer.html` — `wiki_graph` 결과를 그래프로 그리는 뷰어 |
| 스코프 | `actor_id`(로그인 사용자)별 세션 위키. 비어 있을 때만 기본값 `kyopark2014@gmail.com` |

### 도구

| 도구 | 종류 | 동작 |
|------|------|------|
| `wiki_health` | tool | 저장소 health |
| `wiki_distill` | tool | extract → resolve → analyze → organize (호스트 FastAPI + Bedrock 필요) |
| `wiki_tree` / `wiki_list` / `wiki_read` | tool | 트리·목록·페이지 본문 (JSON 텍스트, UI 없음) |
| `wiki_search` / `wiki_grep` | tool | 전문 검색 / 정규식 검색 (JSON 텍스트, UI 없음) |
| `wiki_graph` | app | wikilink 그래프(nodes/edges/group) + 인터랙티브 뷰어 |

경로는 wiki 상대경로입니다(예: `entities/acme.md`, `_index.md`). Agent는 `_index.md` 또는 `wiki_tree`부터 시작하고, 사실에는 `[source \| as-of]`를 유지하며, 없는 페이지는 추측하지 않습니다. `wiki_distill`은 사용자가 재구성/증류를 요청할 때만 호출합니다.

### 동작 모드

```text
Agent / MCP client
        │
        ▼
use-knowledge-wiki MCP
        │
        ├─ KNOWLEDGE_WIKI_API_URL 있음 → HTTP /api/knowledge-wiki/wiki/* (+ /distill)
        └─ 없음 (기본)              → SESSION_STORAGE_DIR/{user}/knowledge-wiki/wiki/ (kit)
```

1. **Filesystem (기본)** — `SESSION_STORAGE_DIR` + `knowledge_wiki` kit로 로컬 wiki를 직접 읽습니다. distill은 LLM이 필요하므로 이 모드만으로는 `wiki_distill`이 실패합니다.
2. **HTTP** — `KNOWLEDGE_WIKI_API_URL`을 FastAPI base에 두면 조회·검색·distill을 호스트 API로 위임합니다. distill은 POST 후 `/distill/status`를 폴링합니다.

로컬 실행·`config.json` 키·AgentCore 배포는 [### 6) MCP (`use-knowledge-wiki`)](#6-mcp-use-knowledge-wiki)를 참고하세요.

## 배포하기

### 인프라

`installer.py`는 Secrets · S3 · Agent IAM · AgentCore Memory · Web Search Gateway · CloudFront를 구성합니다. **OpenSearch / Bedrock Knowledge Base는 생성하지 않습니다.**

```bash
pip install boto3
python installer.py
# MCP Runtime만: python installer.py --use-knowledge-wiki-only
```

제거: `python uninstaller.py`

### 애플리케이션

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_local.sh
```

컨테이너는 `uvicorn application.server:app --host 0.0.0.0 --port 8501`로 기동하며, 헬스체크는 `GET /api/health`입니다.

## 실행 결과

Knowledge Wiki 메뉴를 선택하고 나서, 아래와 같이 등록 버튼을 선택한 다음에 사용할 문서를 선택합니다. 이후 OCR을 통해 문서의 내용이 markdown으로 변환됩니다.

<img width="707" height="234" alt="image" src="https://github.com/user-attachments/assets/b0058e8d-d23d-4370-b033-7db0bbd23e10" />

Distill 버튼을 선택하여 아래와 같이 변환을 수행합니다.

<img width="409" height="384" alt="image" src="https://github.com/user-attachments/assets/48123134-5194-42d3-9c4b-c1c89384e29b" />

이후 검색을 하면 아래와 같은 결과를 얻습니다.

<img width="841" height="385" alt="image" src="https://github.com/user-attachments/assets/5a8ab7ed-f588-489c-8514-3c42309748bd" />

<img width="838" height="406" alt="image" src="https://github.com/user-attachments/assets/d31a8760-ce48-499b-9fa4-e3c968e876a9" />


## Reference

- [anthropics / skills](https://github.com/anthropics/skills)
- [Agent Skills](https://agentskills.io/home)
- [Claude Code Skills](https://support.claude.com/en/articles/12512176-what-are-skills)
- [Agent Skills for Strands Agents SDK](https://github.com/aws-samples/sample-strands-agents-agentskills)
- [Open Agent Skills](https://skills.sh/)
- [agentic-work](https://github.com/kyopark2014/agentic-work) — 상용 배포용 FastAPI UI + AgentCore Runtime
