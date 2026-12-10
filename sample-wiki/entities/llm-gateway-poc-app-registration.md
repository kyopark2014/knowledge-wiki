---
name: llm-gateway-poc (Entra 앱 등록)
description: AWSome AI Gateway SSO 연동을 위해 Entra ID에 등록된 애플리케이션으로, CLI/IDE/Desktop 로그인과 (리허설에서는) 관리 화면 로그인을 함께 처리함.
aliases: ["llm-gateway-poc"]
metadata:
  type: topic
---

## 등록 정보
- Supported account types: Single tenant (Accounts in this organizational directory only). [source: entra-id-setup-guide | as-of: 2026-12-10]
- Overview에서 Directory (tenant) ID와 Application (client) ID를 기록해 게이트웨이 설정에 사용함(ENTRA_TENANT_ID, ENTRA_CLIENT_ID, OIDC_AUDIENCE, OIDC_ADMIN_UI_CLIENT_ID). [source: entra-id-setup-guide | as-of: 2026-12-10]

## CLI/IDE/Desktop 로그인용 플랫폼 (Mobile and desktop applications)
- 리디렉션 URI 3개 등록: http://localhost:8090/callback, http://localhost:8091/callback, http://localhost:8092/callback. [source: entra-id-setup-guide | as-of: 2026-12-10]
- Allow public client flows = Yes로 설정해야 토큰 교환이 성공함(No면 invalid_client 오류). [source: entra-id-setup-guide | as-of: 2026-12-10]
- Configure만 누르고 Save를 하지 않으면 리디렉션 주소가 저장되지 않아 로그인 시 AADSTS500110 오류 발생. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 관리 화면용 플랫폼 (Web)
- 리디렉션 URI: https://<ADMIN_UI_CF_DOMAIN>/api/auth/callback, CloudFront 배포(45-cloudfront.sh) 완료 후 추가됨. [source: entra-id-setup-guide | as-of: 2026-12-10]
- Implicit grant(Access/ID tokens)는 체크하지 않음. [source: entra-id-setup-guide | as-of: 2026-12-10]

## API 권한
- Microsoft Graph Delegated permissions: openid, profile, email, offline_access. 관리자 동의(Grant admin consent) 필요. [source: entra-id-setup-guide | as-of: 2026-12-10]

## Token configuration
- ID 토큰에 email optional claim 추가 필요. [source: entra-id-setup-guide | as-of: 2026-12-10]

## App Roles
- Claude TeamA (Value: Claude_TeamA), Claude TeamB (Value: Claude_TeamB), Claude Admin (Value: ClaudeAdmin) 3개 App Role 생성. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 팀 역할 Value는 반드시 'Claude_' 뒤에 팀 이름을 붙이며, 밑줄은 한 번만 사용(팀 이름에는 하이픈 사용). [source: entra-id-setup-guide | as-of: 2026-12-10]
- 관리자 역할 Value(ClaudeAdmin)는 게이트웨이 설정 ADMIN_GROUPS와 일치해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 클라이언트 시크릿
- Certificates & secrets에서 생성, Value(약 40자 문자열, ~ 포함)를 복사해야 함(Secret ID 아님). Secret ID를 쓰면 관리 화면 로그인 시 AADSTS7000215(invalid client secret) 오류 발생. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 사용자-역할 할당
- Enterprise applications → Users and groups에서 사용자별로 App Role 할당(한 번에 역할 하나만 지정 가능). [source: entra-id-setup-guide | as-of: 2026-12-10]
- 무료 테넌트에서는 그룹에 부여한 역할이 토큰에 반영되지 않으므로 사용자 단위로 직접 지정해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- Properties → Assignment required? = Yes로 설정하면 역할 없는 사용자의 로그인을 차단할 수 있음(권장). [source: entra-id-setup-guide | as-of: 2026-12-10]

## 운영 권고
- 운영 환경에서는 CLI용 앱과 관리 화면용 앱을 분리 등록하는 것이 권장됨(토큰 대상 구분, 조건부 액세스 분리). [source: entra-id-setup-guide | as-of: 2026-12-10]

가이드에 기술된 모든 절차는 리허설(가상 고객 테넌트)에서 실제로 수행하고 검증한 것임. [source: entra-id-setup-guide | as-of: 2026-12-10]

운영(실제 고객) 테넌트로의 전환 시점이나 일정은 문서에 명시되어 있지 않으며, '13. 운영 환경 권고' 섹션은 전환 시 적용할 권고사항만 제시함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 테스트 사용자 및 역할 할당 (검증됨)
- 테스트 사용자 예시: dev01(Claude TeamA), cowork01(Claude TeamB), admin01(Claude TeamA + Claude Admin 동시 할당). 관리자도 반드시 팀 역할을 함께 받아야 함(미할당 시 403 no_matching_team_group). [source: entra-id-setup-guide | as-of: 2026-12-10]
- 테스트 사용자 생성 시 Properties → Contact information → Email을 User principal name과 동일한 주소로 반드시 채워야 함. 비어 있으면 email 클레임이 토큰에 실리지 않아 게이트웨이에 `<sub>@unknown`으로 기록됨. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 데모 중 최초 로그인 시 비밀번호 변경 화면이 끼어드는 것을 막기 위해, 사전에 시크릿 창으로 https://myapps.microsoft.com 에 각 테스트 계정으로 한 번씩 로그인해 비밀번호를 미리 바꿔두는 팁이 있음. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 그룹 생성 (선택, 8단계)
- Entra ID → Groups에서 Group type = Security로 팀별 그룹(예: TeamA)을 만들 수 있으나, 그룹에 App Role을 지정하는 것은 Entra ID P1/P2 라이선스가 있어야 토큰에 반영됨. 무료 테넌트에서는 이 단계를 건너뛰고 사용자 단위로 직접 역할을 지정해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 오류 세부 원인 (리허설에서 확인)
- `AADSTS50011` (redirect URI does not match): 2.1단계에서 localhost 리디렉션 주소 3개가 저장되지 않았거나 오타(scheme `https` 오기, 끝에 `/` 추가, `127.0.0.1` 사용 등)가 원인. Authentication 화면에서 주소를 다시 넣고 Save로 해결. [source: entra-id-setup-guide | as-of: 2026-12-10]
- `403 no_matching_team_group`의 3가지 원인: ① 브라우저에 남아있던 다른 계정(예: 테넌트 소유자)으로 로그인됨 ② 사용자에게 팀 역할(Claude TeamA/B)이 지정되지 않음 ③ 무료 테넌트에서 그룹으로만 역할을 지정함(토큰 미반영). 해결: ① `gateway-cli logout` 후 시크릿 창에서 정확한 계정 선택 ② Enterprise applications → Users and groups에서 역할 재지정 ③ 사용자에게 직접 역할 지정. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 검증 노트
- 본 문서의 앱 등록 절차 및 값은 "llm-gateway-poc.md" 엔티티에도 별도로 기록되어 있음(중복 엔티티, 내용은 상호 일치하며 충돌 없음). 두 파일은 동일한 Entra 앱 등록(llm-gateway-poc)을 설명하므로 추후 병합이 필요함. [verification note]

## 재검증 (2026-12-10 배치)
- 본 엔티티의 모든 항목(리디렉션 URI 3종, API 권한, App Roles, 시크릿, 사용자 역할 할당, 운영 권고)이 Entra ID 설정 가이드 (PDF) 원문과 정확히 일치함을 재확인함. 추가 충돌 없음. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 기존에 기록된 '검증 노트'(llm-gateway-poc.md와의 중복 엔티티 지적)는 이번 배치 재검토에서도 유효함 — 두 파일 모두 동일한 Entra 앱 등록을 설명하므로 조직자(organizer) 단계에서 병합이 필요함. [verification note | as-of: 2026-12-10]
