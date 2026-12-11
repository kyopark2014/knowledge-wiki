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

## 질문 처리 흐름

Claude(MCP Host)가 질문을 받으면 다음 순서로 동작합니다.

```
질문 (Claude / MCP Host)
       │
       ▼
mcp_server_use_knowledge_wiki.py
  - INSTRUCTIONS: due-diligence analyst 프롬프트 적용
  - MCPServer 초기화 (extensions: apps + skills)
       │
       ├─── wiki_apps.py ──→ 7개 도구 등록 (wiki_tree/list/read/search/grep/graph/distill)
       │
       └─── wiki_skills.py ─→ skills/my-knowledge-wiki/SKILL.md 를 MCP skills/list·get 으로 노출
       │
       ▼
wiki_client.call(op, actor_id, ...)
  백엔드 우선순위:
  1. S3_BUCKET 설정 시  → S3에서 {user}/knowledge-wiki/ pull (TTL 30초 캐시) → 로컬 kit
  2. KNOWLEDGE_WIKI_API_URL 설정 시  → HTTP REST API (FastAPI host)
  3. 둘 다 없을 때  → SESSION_STORAGE_DIR 로컬 파일시스템 + kit
```

### 1단계 — 질문 분석 (INSTRUCTIONS analyst 프롬프트)

1. `wiki_read`로 `_index.md` 앞 60줄(**Where to start**)을 읽어 필요한 파일 1~2개를 선택합니다.
2. `_index.md`에 후보가 없으면 `wiki_search` / `wiki_grep`으로 파일 목록을 먼저 나열한 뒤 읽습니다.
3. 긴 파일은 앞부분·섹션 제목부터 확인하고, 답이 나오면 즉시 중단합니다(불필요한 전체 읽기 금지).

### 2단계 — 도구 호출 (wiki_apps.py)

| 도구 | 용도 |
|------|------|
| `wiki_tree` | 폴더 트리 전체 구조 파악 |
| `wiki_list` | prefix/ext 기준 파일 목록 |
| `wiki_read` | 특정 페이지 본문 읽기 |
| `wiki_search` | 전문 검색 (키워드) |
| `wiki_grep` | 정규식 패턴 검색 |
| `wiki_graph` | 위키링크 그래프 (노드/엣지) |
| `wiki_distill` | 소스 문서 → 위키 재증류 (사용자 명시 요청 시만) |

각 도구는 `ui://knowledge-wiki/viewer.html` 리소스 URI와 연결되어 MCP Apps UI에서 결과를 시각화합니다.

### 3단계 — actor_id 격리

모든 도구는 `actor_id`(예: `ksdyb`)를 받아 사용자별 위키 세션을 격리합니다.  
비어 있을 때만 환경변수 기본값(`KNOWLEDGE_WIKI_DEFAULT_ACTOR_ID` → `kyopark2014@gmail.com`)으로 fallback합니다.  
vault Google 이메일로 치환하지 않습니다.

### 4단계 — 답변 원칙

- 사실에는 `[source | as-of]` 인용 필수
- 충돌 값은 `CONFLICT`로 양쪽 모두 명시
- 위키에 답이 없으면 **"Not in the wiki"** 라고 먼저 선언 후 필요한 문서 안내
- 추측 금지; projection/estimate는 그 성격 그대로 표기

### Skills 서빙 (wiki_skills.py)

SEP-2640 스펙에 따라 `skills/my-knowledge-wiki/SKILL.md`를 MCP의 `skills/list` / `skills/get` 메서드로 노출합니다.  
Claude Code 등 MCP 클라이언트가 이 skill을 로드하면 위 analyst 행동 패턴이 자동으로 적용됩니다.

## Wiki 결과의 예

[sample-wiki/](../../sample-wiki/)는 서로 무관한 문서 2개(`Entra ID 설정 가이드 (PDF).pdf`, `삼성인터넷정기보험(무배당).pdf`)를 넣고 Distill한 결과를 옮겨놓은 예시입니다.

### 파일 구성

```
sample-wiki/
├── _index.md                  # 진입점: "Where to start" + 도메인별 Catalog + Known gaps
├── _schema.md                 # 위키 스키마 규칙 (수정 금지)
├── SKILL.md                   # 이 위키를 읽는 에이전트용 탐색 가이드
├── escalations.md             # P0/P1/P2 리스크·미해결 사항
├── sources/                   # 원문 PDF를 페이지별로 추출한 마크다운 (출처 스탬프 포함)
├── entities/<slug>.md         # 개념 단위 사실 노드 (14개, 여러 문서가 공유)
├── relations/<doc-slug>.md    # 관계 트리플 (문서당 1파일)
├── metrics/<doc-slug>.md      # 수치 지표 (문서당 1파일)
└── open_questions/<doc-slug>.md  # 원문에서 확인되지 않은 사항 (문서당 1파일)
```

`entities/`는 **개념 슬러그**(예: `entra-id`), `relations/`·`metrics/`·`open_questions/`는 **문서 슬러그**(예: `entra-id-setup-guide`, `삼성인터넷정기보험-무배당`) 기준입니다.

### 입력 문서 → 추출 결과

| 도메인 | 원문 | 주요 엔티티 |
|--------|------|-------------|
| AWSome AI Gateway × Entra ID SSO | Entra ID 설정 가이드 (as-of 2026-12-10) | `entra-id`, `llm-gateway-poc-app-registration`, `app-roles`, `awsome-ai-gateway`, `admin-ui`, `claude-client-apps` |
| 삼성 인터넷정기보험(2301) 약관 | 삼성인터넷정기보험(무배당) (as-of 2024-01) | `samsung-internet-term-life-2301`, `samsung-life-insurance`, `disability-classification-table`, `insurance-cancellation-withdrawal-rights`, `insurance-grace-period-revival` |

### 각 파일의 형식

**entities** — frontmatter(`name`, `description`, `aliases`, `type`) + 모든 사실 줄 끝에 출처·기준일:

```markdown
- 제17조(청약의 철회): 보험증권 수령일부터 15일 이내(청약일부터 30일 이내로 제한) ... [source: 삼성인터넷정기보험(무배당).md | as-of: 2024-01]
```

**relations** — `[[주어]] | 관계 | [[목적어]] | valid_from= | valid_to= | [source]`

```markdown
[[samsung-life-insurance]] | sells | [[samsung-internet-term-life-2301]] | valid_from=2024-01 | valid_to= | [source: 삼성인터넷정기보험(무배당).md | as-of: 2024-01]
```

**metrics** — `이름 | 값 | 기준 | 기간 | [source]`

```markdown
청약철회가능기간 | 보험증권수령일+15일(청약일+30일 한도) | 계약자 권리 | as-of 2024-01 | [source: ...]
```

**open_questions** — 한 줄에 질문 하나, 해결된 항목은 삭제하지 않고 줄 끝에 `— RESOLVED` 표시.

### 질문별 답변 경로

| 질문 | 읽는 파일 | 답변 |
|------|-----------|------|
| `offline_access` 권한이 없으면? | `_index.md` → `entities/entra-id.md` | refresh token이 발급되지 않아 약 1시간마다 재로그인 `[source: Entra ID 설정 가이드 (PDF) \| as-of: 2026-12-10]` |
| 청약철회 기간은? | `_index.md` → `metrics/삼성인터넷정기보험-무배당.md` | 보험증권 수령일부터 15일(청약일부터 30일 한도) |
| 삼성생명과 이 상품의 관계는? | `relations/삼성인터넷정기보험-무배당.md` | `samsung-life-insurance` sells `samsung-internet-term-life-2301` |
| 보험 가입금액 한도는? | `open_questions/삼성인터넷정기보험-무배당.md` | **"Not in the wiki"** — 상품설명서 확인 필요 |
| 운영 전환 전 확인할 리스크는? | `escalations.md` | P0: Entra ID P1/P2 라이선스 보유 여부, 클라이언트 시크릿 만료/롤오버 절차 |

### 설계 특징

- **단일 출처 원칙**: 도메인별 사실은 하나의 원문에서만 파생되며 `_index.md`에 명시됩니다.
- **중복 ≠ 충돌**: 같은 원문이 `entra-id-setup-guide`와 `Entra ID 설정 가이드 (PDF)` 두 레이블로 인용돼도 내용이 같으면 중복으로 보고, 모순될 때만 `CONFLICT:`로 양쪽을 병기합니다.
- **병합 스텁**: 중복 슬러그를 합칠 때 `MOVED TO [[canonical]]` 스텁을 남깁니다(예: `llm-gateway-poc` → `llm-gateway-poc-app-registration`). 스텁에 고유 사실이 남을 수 있으므로 끝까지 읽어야 합니다.
- **이력 보존**: 대체된 수치는 `valid_to`로 닫고 새 값을 `valid_from`으로 추가하며, 삭제하지 않습니다.
- **as-of 날짜**: 모든 사실은 작성 시점 기준이므로 라이선스, 시크릿 만료 등 핵심 값은 운영 전 재확인이 필요합니다.
