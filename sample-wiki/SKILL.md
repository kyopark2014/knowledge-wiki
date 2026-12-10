---
name: wiki-navigation-guide
description: Guide for navigating this knowledge wiki, which covers two independent domains — (1) AWSome AI Gateway's Entra ID SSO setup/configuration and (2) the Samsung Internet Term Life (2301) insurance policy terms. Explains that a future agent should start at _index.md, how files are grouped (entities/ for shared concepts, relations/ metrics/ open_questions/ scoped per source document), how duplicate-source merges and CONFLICT markers are represented, and that recorded facts carry an as-of date and may lag reality — critical items (license status, secret rotation, production cutover dates, numeric policy limits) should be re-verified before being relied upon.
---

## 시작점
항상 `_index.md`의 "Where to start"부터 읽으세요. 거기서 도메인(게이트웨이/보험)을 선택하고 Catalog의 [[slug]]를 따라 엔티티로 이동합니다.

## 파일 구조
- `entities/<slug>.md` — 재사용 가능한 개념/조직/제품 단위 사실. frontmatter에 name/description/aliases/type 유지.
- `relations/<source-doc>.md` — 특정 원문 문서에 종속된 관계(트리플) 목록, `[[A]] | relation | [[B]] | valid_from | valid_to | source`.
- `metrics/<source-doc>.md` — 특정 원문의 수치 지표(값/맥락/기준시점/source).
- `open_questions/<source-doc>.md` — 해당 문서에서 확인되지 않은 사항. 해결된 항목은 줄 끝에 `— RESOLVED`로 표시됨(삭제하지 않음).
- relations/metrics/open_questions는 **문서 슬러그** 기준(예: `entra-id-setup-guide`, `삼성인터넷정기보험-무배당`)이고, entities는 **개념 슬러그** 기준입니다. 혼동하지 마세요.

## 중복/병합 규칙
- 같은 사실이 서로 다른 source 레이블로 두 번 기록된 경우(예: `entra-id-setup-guide` vs `Entra ID 설정 가이드 (PDF)`)는 **충돌이 아니라 중복**입니다. 내용이 일치하면 그대로 신뢰하세요.
- 거의 동일한 엔티티가 두 슬러그로 존재했던 경우 더 나은 이름으로 병합되고, 버려진 슬러그는 `MOVED TO [[canonical]]` 스텁이 됩니다(예: `llm-gateway-poc` → `llm-gateway-poc-app-registration`). 스텁에 고유 사실이 남아 있을 수 있으니 끝까지 읽으세요.
- 상호 모순되는 두 진술이 있으면 `CONFLICT: …` 형태로 양쪽을 병기합니다(현재 이 위키에는 발견된 CONFLICT가 없습니다).

## 날짜와 신뢰도
- 모든 사실 줄에는 `[source: … | as-of: YYYY-MM]`이 붙습니다. as-of는 작성/검증 시점일 뿐 현재 유효성을 보장하지 않습니다.
- 게이트웨이 도메인은 "리허설(가상 고객 테넌트)" 기준 사실이 많습니다. 운영 테넌트 전환 후에는 라이선스(P1/P2), 시크릿 만료, CloudFront 도메인 등 핵심 값을 반드시 재확인하세요.
- 보험 도메인은 2024-01 개정약관 기준입니다. 실제 가입금액/연령/이율 등 개별 계약 수치는 상품설명서·홈페이지 공시를 별도 확인해야 합니다.

## 리스크 확인
미해결 사항과 운영 리스크는 `escalations.md`에 우선순위(P0/P1/P2)로 정리되어 있습니다. 작업 전에 반드시 확인하세요.
