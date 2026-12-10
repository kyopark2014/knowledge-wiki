# Knowledge Wiki

문서를 **한 번 읽어 마크다운 지식 위키로 증류**하고, 이후 질문은 원본이 아니라 **위키를 읽기 전용으로** 답하는 프로젝트입니다. Anthropic [Claude Knowledge Wiki](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki) cookbook의 아이디어(출처·충돌·이력 보존)를, AWS Bedrock·FastAPI·LangGraph·MCP 위에 재구현합니다.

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

문서가 자주 바뀌면 재구축 비용이 커져 RAG가 유리할 수 있고, **천천히 바뀌고 질문이 반복**되면 위키가 유리합니다. 벤치마크(README 기준): core 티어 구축 ~23분·~$16–19, 답변 단가는 원본 검색 대형 모델 대비 약 1/15, 손익분기 ~240질문.

### AWS 관점

비슷한 축: Bedrock Knowledge Base(RAG), AgentCore Memory, AWS Context(그래프). **사전 컴파일 + 출처·충돌 보존**이 위키의 핵심이라, 단일 소스 반복 조회는 KB, **다문서 맥락 종합**은 위키/Context 쪽이 맞습니다.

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
| `prompts/*.md` | Anthropic식 스키마·단계별 시스템 프롬프트 |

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
| MCP | `wiki_distill` (호스트 `KNOWLEDGE_WIKI_API_URL`이 있을 때 Bedrock 호출) |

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

### Extract

**의미**: 원문(배치)을 읽어 “나중에 검색·인용할 수 있는 사실 단위”로 **처음 기록**하는 단계입니다.

**왜 필요한가**

- 질문할 때마다 PDF/긴 마크다운을 다시 읽으면 비용·지연이 크고, 문서 **간** 관계는 한 청크에 없습니다.
- 원문을 “데이터”로만 취급하고(프롬프트 인젝션 방어), 추측 없이 위키 스키마에 맞게 구조화해야 이후 단계가 검증·병합을 할 수 있습니다.

**세부 동작 (이 구현)**

1. `wiki/*.md`를 `sources/`로 모은 뒤 글자 수 기준 배치로 나눕니다 (`batch_chars`, 기본 ~120k).
2. 배치마다 LLM(`extractor_system.md`)을 **병렬** 호출합니다.
3. JSON으로 `entities` / `relations` / `metrics` / `open_questions`를 받아 파일에 merge합니다.
   - `entities/<slug>.md` — 회사·사람·토픽 등 공유 노드 (사실마다 `[source: … | as-of: …]`)
   - `relations/<doc-slug>.md` — 문서별 관계 한 줄씩 `[[a]] | rel | [[b]] | …`
   - `metrics/<doc-slug>.md` — 수치·기준·기간
   - `open_questions/<doc-slug>.md` — 원문에 없어 채울 수 없는 공백 (추측 금지)
4. 슬래그·출처 규칙·본문 길이 제한은 `_schema.md` / extractor 프롬프트를 따릅니다.

**한 줄로**: “문서를 **위키에 처음 입금**한다.” Extract가 부실하면 Resolve·Analyze가 고칠 재료가 없습니다.

### Resolve

**의미**: Extract가 남긴 **open questions** 중 우선순위 높은 것을, 이미 쌓인 위키·소스만으로 **가능한 만큼 메우는** 단계입니다.

**왜 필요한가**

- Extractor는 배치만 보고 일하기 때문에 “다른 문서에 이미 답이 있는 질문”을 열린 채로 둡니다.
- 공백을 그대로 두면 질의 에이전트가 추측하거나, 빠진 사실을 ‘없다’고 오해하기 쉽습니다.
- Resolve는 **새 문서를 발명하지 않고**, 위키/소스에 있는 근거로만 답을 붙입니다 (`resolve_limit`으로 상한).

**세부 동작 (이 구현)**

1. Extract 이후 **한 번**(단일 호출) 실행합니다.
2. `open_questions/`·엔티티 샘플·소스 일부를 LLM(`resolver_system.md`)에 넣습니다.
3. JSON `resolved` → 해당 entity/문서에 사실 줄을 추가하고 질문을 RESOLVED로 표시할 수 있게 합니다.
4. `unresolvable` / `still_open`은 남깁니다 — 억지로 닫지 않습니다.

**한 줄로**: “열린 질문을 **이미 있는 지식으로 회수**한다.” 없으면 열린 채로 둡니다.

### Analyze

**의미**: Extract(및 Resolve)가 써 둔 내용을 **원문 배치와 다시 대조**해 보강하고, 모순·위험을 표시하는 단계입니다. 파일 병합·이름 변경은 하지 않습니다(Organizer 몫).

**왜 필요한가**

- Extract는 “많이 쓰기”에 치우치기 쉽고, 배치 병렬이라 같은 엔티티에 대한 서술이 겹치거나 원문과 어긋날 수 있습니다.
- 숫자·주장이 문서마다 다르면 섞지 말고 `CONFLICT: A…; B…`로 **양쪽을 보존**해야 실사·지원에 쓸모가 있습니다.
- Analyzer는 검증·보강 전담이라 Organizer의 전역 정리와 역할이 겹치지 않습니다.

**세부 동작 (이 구현)**

1. Extract와 같이 **배치 병렬**로 LLM(`analyzer_system.md`)을 호출합니다.
2. 할당 배치 + 관련 `entities/` 샘플을 넣고 JSON을 받습니다.
   - `entity_updates` / `relation_updates` / `metric_updates` — 본문·줄 **append**
   - `escalations` — 리스크·CONFLICT 후보
   - `index_lines` — 카탈로그용 `[[slug]] — …` 초안
3. 시크릿/자격 증명은 기록하지 않습니다.

**한 줄로**: “입금된 사실을 **원장(원문)과 대사**하고, 틀린/위험한 것은 CONFLICT·escalation으로 표시한다.”

### Organize

**의미**: 모든 쓰기 작업이 끝난 뒤 **혼자** 위키 전체를 정리하는 단계입니다. 중복 엔티티 병합, `_index.md` / `SKILL.md` / `escalations.md` 확정, `MOVED TO [[slug]]` 스텁이 여기 있습니다.

**왜 필요한가**

- Extract/Analyze는 병렬·문서 단위라 같은 회사·개념이 여러 slug로 갈라지거나 인덱스가 비어 있을 수 있습니다.
- 질의 에이전트는 `_index.md`의 **Where to start**와 `SKILL.md`로 “어디부터 읽을지”를 알아야 합니다.
- 병합 시 사실 줄을 지우지 않고, 옛 파일은 스텁만 남겨 **링크·이력을 유지**합니다.

**세부 동작 (이 구현)**

1. Extract·Resolve·Analyze **이후 단일** 호출 (`organizer_system.md`).
2. entities/relations/metrics/open_questions 인벤토리와 현재 `_index.md`를 넣습니다.
3. JSON으로 다음을 반영합니다.
   - `index_md` — `## Where to start`(≤40줄) + 카탈로그
   - `skill_md` — 읽는 법 (Agent Skill 형식)
   - `escalations_md` — 순위 매긴 red flag
   - `merges` — `from_slug` → `to_slug`, 옛 파일은 `MOVED TO [[canonical]]`
4. 끝나면 stub sweep으로 깨진 링크를 정리합니다.

**한 줄로**: “위키를 **도서관 목록·이용 안내·서가 정리**까지 끝내 질의 가능한 상태로 만든다.”

| 단계 | 병렬? | 주 산출 | 하지 않는 것 |
|------|-------|---------|--------------|
| Extract | 배치 병렬 | entities·relations·metrics·open_questions 초안 | 전역 병합·인덱스 확정 |
| Resolve | 단일 | open question 해소 | 없는 사실 발명 |
| Analyze | 배치 병렬 | 보강·CONFLICT·escalation | rename/merge/delete |
| Organize | 단일 | `_index`·`SKILL`·`escalations`·merge 스텁 | 원문 재추출 |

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
- **MCP Apps**: `ui://knowledge-wiki/viewer.html`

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

### 7) Anthropic 원본과의 차이 (요약)

| 항목 | Anthropic cookbook | 이 저장소 |
|------|-------------------|-----------|
| 런타임 | Managed Agents (베타) | FastAPI + 로컬 LangGraph |
| 증류 | 멀티 에이전트 Dynamic Workflow | 단일 kit + ThreadPool + Bedrock JSON |
| 원본 수집 | EDGAR fetch + normalize | UI 업로드 + FMP OCR |
| 질의 | Ask 세션이 Memory Store mount | MCP/API/`wiki_query` + Agent Skills |
| 재사용 | 노트북 | `knowledge_wiki/` 패키지 복사 |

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
    KB[Knowledge Base]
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
  SRV --> KB
  SRV --> MEM
```

| 기능 | 모듈 | 설명 |
|------|------|------|
| Chat (SSE) | `api/routes_chat.py` → `chat.run_agent` | Task별 스트리밍 대화 |
| Agent | `langgraph_agent` + MCP/Skills | ReAct 루프, checkpoint |
| 이미지 | `build_human_message_with_files` | 멀티모달 HumanMessage로 이미지 전달 |
| RAG 업로드 | `api/routes_rag.py` | 사용자별 S3 업로드 + metadata + Knowledge Base sync ([RAG](#rag)) |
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
| POST | `/api/rag/upload` | RAG 문서 업로드·동기화 |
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
├── api/                      # routes_auth, chat, config, files, rag, tasks
├── web/                      # React SPA (src/, dist/)
├── mcp.list / skills.list
└── config.json               # (gitignore) AWS·KB·S3·API keys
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
├── pdf/
│   ├── SKILL.md
│   └── assets/
├── pptx/
│   └── SKILL.md
└── skill-creator/
    └── SKILL.md
```

| 스킬 예 | 설명 |
|---------|------|
| pdf / docx / xlsx / pptx | 문서 생성·편집 |
| myslide | AWS 테마 프레젠테이션 |
| skill-creator | 새 스킬 설계·패키징 |
| memory-manager | MEMORY.md 기반 워크스페이스 메모리 |
| retrieve | Knowledge Base RAG |
| graphify | 지식 그래프 구축·질의 |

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

선택 MCP는 `mcp_config.load_selected_config` → stdio 또는 AgentCore Gateway(`websearch`, SigV4)로 연결됩니다. 목록은 [application/mcp.list](./application/mcp.list)를 참고하세요.

커스텀 서버는 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) **2.1.1+**의 `MCPServer`(`mcp.server.mcpserver`)로 구현되어 있고, Agent 쪽 클라이언트는 `langchain.mcp.MCPAdapter`입니다 (`langchain[mcp]>=1.4.0`, `mcp>=2.1.1`).

대표적인 MCP:

- [Tavily](https://github.com/kyopark2014/mcp/blob/main/mcp-tavily.md) — 웹 검색
- [RAG / knowledge base](https://github.com/kyopark2014/mcp/blob/main/mcp-rag.md) — Bedrock Knowledge Base
- [web_fetch](https://github.com/kyopark2014/mcp/blob/main/mcp-web-fetch.md) — URL → markdown
- [Notion](https://github.com/kyopark2014/mcp/blob/main/mcp-notion.md) / Slack / memory 등
- Skill: korea-weather (기상청 동네예보)

Gateway 기반 웹검색은 [websearch.md](./websearch.md)를 참조하세요.

### Context Window Management

긴 대화·거대 도구 결과(문서 fetch 등)를 처리하기 위하여 [runtime_agent/langgraph/langgraph_agent.py](./application/langgraph_agent.py)는 **두 계층**으로 컨텍스트를 관리합니다. 도구 출력 크기를 제한하고, 토큰이 임계치 이상이면 Codex처럼 compaction을 수행합니다. checkpointer·UI의 전체 대화는 유지하고, **모델에 넣는 입력만** 줄입니다.

```text
call_model 파이프라인
  sanitize (Bedrock용)
    → Tool Result Cap          # Codex: ~10k tok, head+tail
    → thinking sanitize
    → Codex Compaction         # 토큰 90% 임계치 + handoff 요약
    → system + messages → LLM
```

| 계층 | 역할 | 기준 |
|------|------|------|
| **Tool Result Cap** | 개별 도구 출력 크기 억제 | **~10k tokens**, head+tail middle truncate, **LLM 요약 없음** |
| **Conversation Compaction** | 대화가 길어질 때 오래된 구간을 handoff 요약으로 접기 | tokens (window의 90%), Codex local 스타일 |

#### Tool Result Cap (Codex local)

Compaction만으로는 **한 턴 안의 거대 `ToolMessage`**(예: `web_fetch`의 `get_raw_text`, MCP 조회 JSON)를 막지 못합니다. OpenAI Codex와 같이 **토큰 예산 + 가운데 truncate(head+tail)** 로 자릅니다. **LLM으로 도구 결과를 요약하지 않습니다.**

참고: [Codex truncate.rs](https://github.com/openai/codex/blob/main/codex-rs/utils/string/src/truncate.rs), 기본 `tool_output_token_limit` ≈ 10,000 tokens.

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 도구 결과 1개 | `TOOL_RESULT_MAX_TOKENS` | **10,000** tokens |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 |
| 자르기 | `truncate_middle_with_token_budget` | head 50% + tail 50%, 가운데 삭제 |
| 턴 합산 budget | (없음) | Codex와 같이 **결과마다 독립** cap |

**초과 시 형태**

```text
Warning: truncated tool output (original token count: N)
<head>…M tokens truncated…<tail>
```

마커/`Warning` 헤더는 retained text 예산 바깥에 붙습니다(Codex와 동일).

**삽입 위치**

1. **`_action_node`** — `ToolNode.ainvoke` 직후, state/checkpointer에 넣기 **전** (`_cap_tool_node_result`)
2. **`call_model`** — Bedrock용 메시지 정규화 후 `cap_tool_messages` 재적용 (옛 체크포인트 방어)

UI/SSE의 `truncate_for_stream`(약 8k)과 **별개**입니다. `tool_call_id`는 유지됩니다.

```python
# runtime_agent/langgraph/langgraph_agent.py
TOOL_RESULT_MAX_TOKENS = 10_000

def truncate_middle_with_token_budget(content, *, max_tokens=10_000) -> str: ...
def cap_tool_messages(messages, *, per_result_max_tokens=10_000) -> list: ...
def _cap_tool_node_result(result) -> dict: ...
```

단위 테스트: [runtime_agent/langgraph/test_tool_result_cap.py](./application/test_tool_result_cap.py)  
(head+tail 보존, 결과별 독립 cap, 요약 헬퍼 부재, 뒤 턴 본문 보존)

#### Conversation Compaction (Codex local)

OpenAI Codex **로컬** compaction을 LangGraph/`call_model`에 맞게 이식했습니다. 대화가 모델 context window의 **약 90%**에 이르면 오래된 구간을 handoff 요약으로 접고, 최근 사용자 발화와 **현재 턴**만 자세히 남깁니다.

참고 모델: [Codex Book — Compaction](https://xjli1972.github.io/the-codex-book-public/ch08-compaction.html), [codex compact.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/compact.rs)

**기본값**

| 항목 | 상수 | 값 |
|------|------|-----|
| 트리거 | `COMPACTION_TRIGGER_FRACTION` | context window의 **90%** |
| Hard cap | `COMPACTION_HARD_FRACTION` | **95%** (초과 시 retain user 예산 축소) |
| 최근 user 유지 | `COMPACTION_RETAIN_USER_TOKENS` | **20,000** tokens (newest-first) |
| 토큰 추정 | `approx_tokens_from_text` | UTF-8 bytes / 4 (Codex `APPROX_BYTES_PER_TOKEN`) |
| 요약 목표 | `COMPACTION_SUMMARY_TARGET_CHARS` | **8,000** chars |
| 기본 window | `COMPACTION_DEFAULT_CONTEXT_WINDOW` | **200,000** |

`get_model_context_window(model_id, model_type)`가 모델별로 window를 고릅니다. 예: Claude 1M급 ID → 1,000,000, OpenAI/GPT → 272,000, Nova/Ergo → 300,000, 그 외 → 200,000.

**State 필드** (모델 입력용 메타; UI 메시지 삭제 아님)

| 필드 | 의미 |
|------|------|
| `conversation_summary` | 지금까지 접힌 구간의 handoff 요약 텍스트 |
| `conversation_summary_through` | `messages`에서 이미 요약에 포함된 선두 인덱스 (증분 요약용) |

**모델 입력 레이아웃 (compaction 후)**

1. `[conversation summary]` — Codex식 checkpoint (Progress/Decisions, Constraints, Next steps, Critical data)
2. 최근 **HumanMessage**들 — ≤20k tokens, newest-first. 오래된 assistant/tool 본문은 verbatim으로 두지 않고 요약에 흡수
3. **마지막 HumanMessage → 끝까지** (`current_turn_tail`) — 해당 턴의 `AIMessage` / `ToolMessage` 쌍을 **그대로** 유지

3번은 Codex 원본(최근 user만 유지)과 다른 **필수 적응**입니다. Bedrock/LangGraph는 미해결 `tool_calls`↔`ToolMessage` 쌍이 필요하므로, 방금 받은 `use-context` 등 현재 턴 도구 결과를 요약만으로 대체하면 API 오류나 “본문을 못 봤다” 응답이 납니다.

**동작 단계**

1. `estimate_model_input_tokens` — 가능하면 최근 `AIMessage.usage_metadata`를 앵커로 쓰고, 그 이후 메시지만 bytes/4로 가산. 없으면 summary + uncovered tail을 bytes/4로 추정.
2. `tokens <= 90% * window` — 추가 compact 없이, 이미 요약이 있으면 `summary + retained users + tail` 뷰 유지.
3. 초과 시 — `conversation_summary_through`부터 **마지막 Human 직전**까지를 `summarize_conversation_segment`로 증분 요약.
4. `_retain_recent_user_messages` — 마지막 Human 이전의 실제 사용자 발화를 newest-first로 최대 20k tokens 복원.
5. `through`를 마지막 Human 인덱스로 갱신해 다음 호출에서 같은 구간을 재요약하지 않음.
6. 요약 실패 시 — 새 summary 없이 retained users + current-turn tail만 유지 (fallback).
7. 뷰가 95% hard cap을 넘으면 retain user 예산을 줄여 재구성.

```python
# runtime_agent/langgraph/langgraph_agent.py
COMPACTION_TRIGGER_FRACTION = 0.90
COMPACTION_HARD_FRACTION = 0.95
COMPACTION_RETAIN_USER_TOKENS = 20_000

def approx_tokens_from_text(text) -> int: ...
def get_model_context_window(model_id=None, model_type=None) -> int: ...
def estimate_model_input_tokens(messages, *, prior_summary="", prior_through=0) -> int: ...
def compact_messages_for_model(messages, *, prior_summary="", prior_through=0, context_window=...) -> tuple[list, str, int]: ...
def summarize_conversation_segment(messages, *, prior_summary="", target_chars=...) -> str | None: ...
```

단위 테스트: [runtime_agent/langgraph/test_conversation_compaction.py](./application/test_conversation_compaction.py)  
(트리거 미달 no-op, current-turn tool pair 보존, 증분 요약, fallback, retain user 예산, window 분기)

**Session Storage와의 관계**

- checkpointer(SQLite)에는 **전체 대화 이력**이 남습니다. Codex처럼 `replace_compacted_history`로 UI/롤아웃을 물리 교체하지 않습니다.
- compaction·cap은 LLM 컨텍스트 관리용이며, 화면 타임라인의 tool 결과 표시와는 별개입니다(SSE는 별도 truncate).

**CloudWatch 로그 키워드**

| 로그 | 의미 |
|------|------|
| `tool result truncated (codex middle):` | Tool Result Cap (head+tail) 적용 |
| `compacted conversation (codex-local):` | 대화 요약 성공 후 모델 뷰 재구성 |
| `compaction fallback without new summary (codex-local):` | 대화 요약 실패, users+tail만 유지 |

#### 두 계층의 관계 / 업계 대비

| 보호 | 무엇을 줄이는가 | 무엇을 못 막는가 |
|------|-----------------|------------------|
| Tool Result Cap (Codex middle) | **개별** tool 결과 크기 (~10k tok) | 오래된 대화 턴 자체 |
| Conversation Compaction | 오래된 **대화** (요약 + 최근 user) | 한 턴 안의 거대 tool 결과 |

**정상 구성 = Tool Result Cap + Codex Compaction.** 둘 다 `call_model` 경로에서 순서대로 동작합니다. 도구 결과에는 LLM 요약을 쓰지 않고, 대화가 길어질 때만 compaction 요약을 씁니다.

| | Codex (참고) | agent-skills (현재) |
|--|--------------|---------------------|
| 대화 압축 트리거 | window **90%** tokens | 동일 |
| 대화 압축 후 유지 | 최근 user ≤20k tok + summary | 동일 + **current-turn tail** (Bedrock용) |
| Tool 출력 | ~10k tok, **head+tail**, 요약 없음 | **동일** |
| History | compaction 시 세션 history 교체 가능 | checkpointer/UI **유지**, 모델 뷰만 압축 |

## Memory

장기 기억은 [Amazon Bedrock AgentCore Memory](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/memory.html)를 사용합니다.

Web UI에서:

1. Task의 **Memory** 토글을 켭니다 → `memory_enabled=true`, 필요 시 MCP `memory` 자동 추가
2. 대화 종료 후 `save_to_memory`로 short-term event 기록 → strategy가 long-term 추출
3. Agent는 MCP `recall_memory`(retrieve / list / get)로 조회만 수행

관련 코드: [mcp_server_memory.py](./application/mcp_server_memory.py), [mcp_memory.py](./application/mcp_memory.py), [agentcore_memory.py](./application/agentcore_memory.py)

워크스페이스 Markdown 메모리(`MEMORY.md`, `memory/*.md`)는 `memory-manager` 스킬과 함께 사용할 수 있습니다.

## RAG

Knowledge Base RAG는 **업로드(Web UI / application)** 와 **검색(MCP `kb-retriever` / `kb_retriever`)** 으로 나뉩니다.

| 역할 | 경로 | 설명 |
|------|------|------|
| 업로드 API | [routes_rag.py](./application/api/routes_rag.py) | `/api/rag/upload` — 세션 `user_id`로 업로드 |
| 업로드 오케스트레이션 | [rag_service.py](./application/services/rag_service.py) | S3 적재 + sidecar metadata + KB sync |
| S3 유틸 | [utils.py](./application/utils.py) | `docs/{projectName}/{user_id}/{file_name}` 키로 업로드 |
| 검색 MCP | [mcp_server_retrieve.py](./application/mcp_server_retrieve.py), [mcp_retrieve.py](./application/mcp_retrieve.py) | Bedrock `Retrieve` + metadata filter |
| MCP 등록 | [mcp_config.py](./application/mcp_config.py) (`kb-retriever` → `kb_retriever`) | `AGENTCORE_USER_ID`는 `chat.create_agent()`에서 주입 |

관련 AWS 문서:

- [Connect to Amazon S3 for your knowledge base](https://docs.aws.amazon.com/bedrock/latest/userguide/s3-data-source-connector.html) — `.metadata.json` sidecar
- [Configure and customize queries and response generation](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-test-config.html) — metadata filtering operators
- [RetrievalFilter](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_agent-runtime_RetrievalFilter.html) — API 필터 스키마

### 업로드와 S3 경로

로그인 `user_id`(예: Google 이메일 `user@example.com`)가 그대로 사용됩니다.

- 문서: `s3://{bucket}/docs/{projectName}/{user_id}/{file_name}`
- metadata sidecar: `s3://{bucket}/docs/{projectName}/{user_id}/{file_name}.metadata.json`

Knowledge Base data source는 `docs/{projectName}/` 접두사만 ingestion합니다. 이메일에는 `/`가 없으므로 S3 폴더명과 metadata `owner`, 검색 필터의 `user_id` 포맷이 동일합니다. 업로드 후 Knowledge Base data source sync(`StartIngestionJob`)를 시작합니다.

### Metadata filtering 소개

Bedrock Knowledge Base는 문서와 **같은 경로**에 `{원본파일명}.metadata.json`을 두면, ingestion 시 metadata attribute를 벡터 스토어에 저장합니다. Retrieve 시 `vectorSearchConfiguration.filter`로 이 속성을 필터링할 수 있습니다.

지원 타입: `STRING`, `NUMBER`, `BOOLEAN`, `STRING_LIST`  
주요 연산자 예:

| 연산자 | 용도 |
|--------|------|
| `equals` / `notEquals` | 값 일치 / 불일치 (`notEquals`는 **키가 없는 문서도 포함**) |
| `listContains` | `STRING_LIST`에 특정 값이 멤버로 포함되는지 |
| `greaterThan` 등 | 숫자 비교 |
| `andAll` / `orAll` | 조건 조합 |

`includeForEmbedding: false`이면 metadata는 **필터 전용**이고 임베딩에는 들어가지 않습니다. `true`이면 key-value가 chunk 텍스트에 이어져 임베딩에 반영됩니다.

**중요:** `.metadata.json`이 없는 문서는 해당 attribute가 `false`로 기본 세팅되지 않고 **속성 부재(absent)** 로 취급됩니다.

- `equals: is_confidential = false` → 속성 없는 문서는 **제외**
- `notEquals: is_confidential = true` → `false`인 문서 **및** 속성이 없는 문서 **포함**

### 현재 적용된 metadata

업로드 시 `rag_service.build_kb_metadata_document()`이 아래 sidecar를 생성합니다. 모든 attribute의 `includeForEmbedding`은 `false`입니다.

```json
{
  "metadataAttributes": {
    "owner": {
      "value": {
        "type": "STRING_LIST",
        "stringListValue": ["user@example.com"]
      },
      "includeForEmbedding": false
    },
    "team": {
      "value": { "type": "STRING", "stringValue": "mycompany" },
      "includeForEmbedding": false
    },
    "created_time": {
      "value": { "type": "NUMBER", "numberValue": 1754120285 },
      "includeForEmbedding": false
    },
    "is_confidential": {
      "value": { "type": "BOOLEAN", "booleanValue": false },
      "includeForEmbedding": false
    }
  }
}
```

| 필드 | 타입 | 기본값 | 비고 |
|------|------|--------|------|
| `owner` | `STRING_LIST` | 업로드한 `user_id` 1명 | 여러 owner 등록 가능 |
| `team` | `STRING` | `mycompany` | |
| `created_time` | `NUMBER` | Unix epoch(초) | `greaterThan` / `lessThan` 범위 필터 가능 |
| `is_confidential` | `BOOLEAN` | `false` | 공유/비기밀 문서 구분용 |

실제 Vector Store에 들어간 데이터는 아래와 같습니다. owner, team, created_time, is_confidential이 meta로 등록됩니다.

<img width="916" height="781" alt="image" src="https://github.com/user-attachments/assets/3b6c3909-12b4-4856-a86e-376c88d2f273" />


### 현재 적용된 검색 필터

`mcp_retrieve.retrieve()`는 MCP 프로세스 env의 `AGENTCORE_USER_ID`를 읽고, 없으면 검색을 거부합니다.  
`chat.create_agent()`가 `memory`와 같이 `kb_retriever`에도 `AGENTCORE_USER_ID`를 주입합니다.

현재 기본 필터는 **본인 문서만**:

```json
{
  "listContains": {
    "key": "owner",
    "value": "user@example.com"
  }
}
```

### 향후 옵션: 비기밀(또는 metadata 없는) 문서

`is_confidential`이 `false`이거나 metadata가 없어 속성이 없는 문서까지 검색하려면 `equals false`가 아니라 `notEquals true`를 사용합니다.

```json
{
  "notEquals": {
    "key": "is_confidential",
    "value": true
  }
}
```

의미:

- `is_confidential == false` → 포함
- `is_confidential` 속성 없음 (구버전/수동 업로드) → 포함
- `is_confidential == true` → 제외

owner 스코프와 함께 쓰려면 `andAll`로 조합합니다.

```json
{
  "andAll": [
    {
      "listContains": {
        "key": "owner",
        "value": "user@example.com"
      }
    },
    {
      "notEquals": {
        "key": "is_confidential",
        "value": true
      }
    }
  ]
}
```

## 배포하기

### 인프라

```bash
sudo yum install python3 python3-pip git docker -y   # EC2 예
pip install boto3
git clone https://github.com/kyopark2014/agent-skills
cd agent-skills && python3 installer.py
```

제거: `python uninstaller.py`

### 애플리케이션

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
./run_local.sh
# Docker
# docker build -t agent-skills . && docker run -p 8501:8501 ...
```

컨테이너는 `uvicorn application.server:app --host 0.0.0.0 --port 8501`로 기동하며, 헬스체크는 `GET /api/health`입니다.

## Telegram / Discord

Web UI와 별도로 봇을 실행할 수 있습니다. 동일하게 `chat.run_langgraph_agent`를 호출합니다.

```bash
cd application
python telegram_bot.py
python discord_bot.py
```

Telegram Token은 [@BotFather](https://t.me/BotFather)에서 발급 후 `installer.py` / Secrets Manager로 등록합니다.

명령 예:

```text
/start
/model Claude 4.6 Sonnet
/mcp
```

## 실행 결과

Skill 생성·실행 예시는 아래와 같습니다.

<img width="700" alt="image" src="https://github.com/user-attachments/assets/f12b214c-b7c2-407a-84b9-db9dae7fee77" />

<img width="700" alt="image" src="https://github.com/user-attachments/assets/68c680a4-833a-4ab3-85b8-204cc1976106" />

<img width="700" alt="image" src="https://github.com/user-attachments/assets/bb0f3034-dea2-4716-a53a-c2916c17308d" />

<img width="700" alt="image" src="https://github.com/user-attachments/assets/bf6e12b0-658a-4360-b30b-82e19a8a034a" />

## Reference

- [anthropics / skills](https://github.com/anthropics/skills)
- [Agent Skills](https://agentskills.io/home)
- [Notion Skills for Claude](https://www.notion.so/notiondevs/Notion-Skills-for-Claude-28da4445d27180c7af1df7d8615723d0)
- [Claude Code Skills](https://support.claude.com/en/articles/12512176-what-are-skills)
- [Agent Skills for Strands Agents SDK](https://github.com/aws-samples/sample-strands-agents-agentskills)
- [Open Agent Skills](https://skills.sh/)
- [agentic-work](https://github.com/kyopark2014/agentic-work) — 상용 배포용 FastAPI UI + AgentCore Runtime
