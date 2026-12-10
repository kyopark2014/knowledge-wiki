---
name: my-knowledge-wiki
description: Knowledge Wiki(docs→wiki 마크다운→entities/relations 증류)를 조회·검색합니다. 사용자가 "knowledge wiki", "위키", "증류", "entity", "open questions", "wiki 검색" 등을 요청할 때 사용합니다.
---

# my-knowledge-wiki (use-knowledge-wiki MCP)

업로드된 문서는 `docs/`에, 변환 markdown은 `wiki/`에 있고, distill 후 `entities/`·`relations/`·`metrics/`·`open_questions/`가 생깁니다.

**`actor_id`**: 로그인 사용자 세션 위키 소유자입니다(예: `ksdyb`).  
호스트가 프롬프트/툴 인자로 준 값을 그대로 쓰세요. 비어 있을 때만
서버 기본값(`kyopark2014@gmail.com`)으로 채워집니다. vault actor로
바꾸지 마세요.

## When to Use

- Knowledge Wiki / 위키 페이지 조회
- entity·relation·metric·open question 검색
- distill(추출·정리) 실행 요청

## MCP Tools

| 도구 | 용도 |
| --- | --- |
| `wiki_health` | 저장소 상태 |
| `wiki_tree` | 폴더 트리 |
| `wiki_list` | 파일 목록 |
| `wiki_read` | 페이지 본문 |
| `wiki_search` | 전문 검색 |
| `wiki_grep` | 정규식 검색 |
| `wiki_graph` | 위키링크 그래프 |
| `wiki_distill` | extract→resolve→analyze→organize |

## Critical Rules

1. 항상 `_index.md`의 Where to start 또는 `wiki_tree`부터 시작하세요.
2. 경로는 wiki 상대경로입니다. 예: `entities/acme.md`, `sources/note.md`
3. 사실에는 `[source | as-of]`를 유지하고, `CONFLICT`는 양측을 보고하세요.
4. 위키에 없으면 추측하지 마세요.
5. `wiki_distill`은 사용자가 재구성/증류를 요청할 때만 호출하세요.
