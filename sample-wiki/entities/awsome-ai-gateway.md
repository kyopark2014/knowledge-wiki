---
name: AWSome AI Gateway
description: Claude Code CLI, VS Code 확장, Claude Desktop 사용자의 SSO 로그인을 Entra ID와 연동하는 LLM 게이트웨이.
aliases: ["LLM Gateway", "게이트웨이"]
metadata:
  type: topic
---

## 인증/인가 동작
- 게이트웨이는 OIDC 토큰의 roles 클레임을 읽어 사용자의 팀과 관리자 여부를 판정함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- OIDC_REJECT_UNMATCHED_GROUPS=true 설정 시, 팀 역할이 없는 사용자는 403 no_matching_team_group 오류로 거부됨. 관리자에게도 팀 역할을 반드시 함께 부여해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 이메일 클레임이 없으면 사용자는 게이트웨이에 <sub>@unknown으로 기록됨. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 사용자 등록 및 예산
- 사용자가 게이트웨이에 처음 등록되면 팀이 자동 생성되며, 초기 예산이 $0이라 호출이 429로 제한됨; 관리 화면에서 팀 예산을 설정해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- gateway-cli login은 Entra 토큰을 받아 저장만 하며, 실제 사용자 등록은 api-key-helper가 처음 실행될 때 이루어짐. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 설정 키
- 게이트웨이 설정 키: ENTRA_TENANT_ID, ENTRA_CLIENT_ID, OIDC_ISSUER_URL, OIDC_AUDIENCE, OIDC_ADMIN_UI_CLIENT_ID, OIDC_GROUPS_CLAIM=roles, OIDC_GROUP_PREFIX=Claude_, OIDC_EMAIL_CLAIM=email, OIDC_SCOPES="openid profile email offline_access", ADMIN_GROUPS=ClaudeAdmin. [source: entra-id-setup-guide | as-of: 2026-12-10]
- OIDC_ADMIN_UI_CLIENT_SECRET은 파일에 저장하지 않고 실행 시점에만 입력하며, 운영 환경에서는 AWS Secrets Manager에 보관함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 운영 권고
- 운영 환경에서는 dev-login을 반드시 비활성화해야 함 (DEV_LOGIN_ENABLED=false). [source: entra-id-setup-guide | as-of: 2026-12-10]

## 발급자(issuer) 검증 확인 절차
- 게이트웨이 배포 전에도 `curl https://login.microsoftonline.com/<TENANT_GUID>/v2.0/.well-known/openid-configuration | jq .issuer` 명령으로 OIDC_ISSUER_URL이 정확한지 사전 확인 가능. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 첫 로그인 확인 절차: `gateway-cli login`(토큰 저장만 수행) → `api-key-helper`(실제 사용자 등록 + 가상 키 발급, 출력은 반드시 버려야 함). [source: entra-id-setup-guide | as-of: 2026-12-10]

## 개요
- 게이트웨이는 토큰의 roles 클레임을 읽어 사용자의 팀과 관리자 여부를 판단한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 그룹 클레임은 GUID로 오고 그룹이 200개를 넘으면 잘리는 문제가 있어, 그룹 대신 App Role을 사용한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 필요한 환경변수: ENTRA_TENANT_ID, ENTRA_CLIENT_ID, OIDC_ISSUER_URL, OIDC_AUDIENCE, OIDC_ADMIN_UI_CLIENT_ID, OIDC_GROUPS_CLAIM=roles, OIDC_GROUP_PREFIX=Claude_, OIDC_EMAIL_CLAIM=email, OIDC_SCOPES="openid profile email offline_access", ADMIN_GROUPS=ClaudeAdmin. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- OIDC_REJECT_UNMATCHED_GROUPS=true 설정으로 팀이 맞지 않는 사용자를 거부하며, 관리자에게 팀 역할을 함께 주지 않으면 403 no_matching_team_group이 발생한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 사용자가 게이트웨이에 등록되는 시점은 `gateway-cli login`이 아니라 `api-key-helper`가 처음 실행될 때이며, 등록되면 해당 사용자의 팀이 자동 생성되지만 초기 예산이 $0이라 호출이 429로 막힌다(관리 화면에서 팀 예산 설정 필요). [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 운영 환경에서는 게이트웨이의 dev-login을 반드시 꺼야 한다(DEV_LOGIN_ENABLED=false). [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 리허설에서 사용된 앱 등록 이름은 `llm-gateway-poc`이며, CLI와 관리 화면이 앱 하나를 공유했다. 운영에서는 관리 화면용 앱을 별도로 등록하는 것이 권고된다(토큰 대상 분리, 시크릿 사용 클라이언트 분리, 관리자 전용 조건부 액세스 적용). [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- OIDC_ADMIN_UI_CLIENT_SECRET은 파일(.env, git)에 저장하지 말고 실행 직전에만 입력하며, 운영 환경에서는 AWS Secrets Manager에 보관한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## Entra ID SSO 연동
- Claude Code CLI, VS Code 확장, Claude Desktop 사용자를 Microsoft Entra ID로 로그인시켜 게이트웨이를 사용하게 함 [source: entra-id-setup-guide | as-of: 2026-12-10]
- 게이트웨이는 토큰의 `roles` 클레임을 읽어 사용자의 팀과 관리자 여부를 결정함. 그룹 클레임은 GUID로 오고 200개 넘으면 잘리는 문제가 있어 App Role을 대신 사용 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 필요 환경변수 (게이트웨이 설정)
- ENTRA_TENANT_ID, ENTRA_CLIENT_ID, OIDC_ISSUER_URL=https://login.microsoftonline.com/<TENANT_ID>/v2.0 (도메인명 아닌 GUID 필수), OIDC_AUDIENCE, OIDC_ADMIN_UI_CLIENT_ID, OIDC_GROUPS_CLAIM=roles, OIDC_GROUP_PREFIX=Claude_, OIDC_EMAIL_CLAIM=email, OIDC_SCOPES="openid profile email offline_access", ADMIN_GROUPS=ClaudeAdmin [source: entra-id-setup-guide | as-of: 2026-12-10]
- OIDC_ADMIN_UI_CLIENT_SECRET은 파일에 저장하지 않고 실행 직전에만 입력, 운영환경에서는 AWS Secrets Manager에 보관 [source: entra-id-setup-guide | as-of: 2026-12-10]
- OIDC_REJECT_UNMATCHED_GROUPS=true 설정 시 팀 역할이 없는 사용자는 403 `no_matching_team_group`으로 거부됨 (관리자도 팀 역할을 함께 가져야 함) [source: entra-id-setup-guide | as-of: 2026-12-10]

## 사용자 등록·운영 동작
- `gateway-cli login`은 Entra 토큰만 저장하고, 실제 사용자 등록(및 가상 키 발급)은 `api-key-helper`가 처음 실행될 때 이루어짐 [source: entra-id-setup-guide | as-of: 2026-12-10]
- 신규 등록 사용자의 팀은 자동 생성되지만 초기 예산이 $0이라 호출이 429로 막힘 → 관리 화면에서 팀 예산 설정 필요 [source: entra-id-setup-guide | as-of: 2026-12-10]
- 사용자 Email 속성이 비어있거나 email 클레임이 없으면 게이트웨이에 `<sub>@unknown`으로 사용자가 기록됨 (대안: OIDC_EMAIL_CLAIM=preferred_username) [source: entra-id-setup-guide | as-of: 2026-12-10]
- 관리 화면(admin-ui)은 CloudFront 배포(45-cloudfront.sh) 후 HTTPS 리디렉션 주소를 Entra에 등록해야 하며, 게이트웨이의 Entra 전환은 50-oidc-entra-upgrade.sh 스크립트로 수행 [source: entra-id-setup-guide | as-of: 2026-12-10]
- 운영 환경에서는 DEV_LOGIN_ENABLED=false로 dev-login을 꺼야 함 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 운영 권고
- 관리 화면용 앱은 CLI/IDE/Desktop용 앱과 분리 등록 권장 (aud 구분, 시크릿 사용 클라이언트와 비사용 클라이언트 분리, 관리자 지정/조건부 액세스 별도 적용) [source: entra-id-setup-guide | as-of: 2026-12-10]
- P1/P2 라이선스가 있으면 그룹 기반 역할 지정으로 인사 이동 자동 반영 권장 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 재검증 (2026-12-10 배치)
- 본 엔티티에 기록된 환경변수 키, roles 클레임 처리 로직, 429/403 오류 조건, dev-login 비활성화 요구사항이 모두 원문과 일치함. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 품질 메모: 본 엔티티 내 '개요'/'Entra ID SSO 연동' 섹션과 '인증/인가 동작' 섹션이 동일한 사실(roles 클레임, 429 예산, dev-login)을 중복 서술하고 있음 — 내용 충돌은 없으나 추출 과정에서 같은 소스가 두 번 반영된 것으로 보임. 조직자 단계에서 중복 섹션 정리 권장. [verification note | as-of: 2026-12-10]
