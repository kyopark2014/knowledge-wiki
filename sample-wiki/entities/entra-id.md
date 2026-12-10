---
name: Microsoft Entra ID
description: Microsoft의 클라우드 아이덴티티/접근관리 플랫폼(구 Azure AD)으로, AWSome AI Gateway의 SSO 인증에 사용됨.
aliases: ["Azure AD", "Entra"]
metadata:
  type: topic
---

## 개요
- Entra ID는 Claude Code CLI, VS Code 확장, Claude Desktop 사용자를 AWSome AI Gateway에 SSO로 로그인시키는 데 사용된다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 관리 포털 주소는 https://entra.microsoft.com 이다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 전체 설정 소요 시간은 약 30분이며, Web 리디렉션 주소 등록(2단계)만 게이트웨이 CloudFront 생성 이후에 진행한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 앱 등록 시 Supported account types는 반드시 Single tenant(이 조직 디렉터리만)으로 설정해야 하며, 멀티테넌트(common)로 설정하면 issuer에 {tenantid} 자리표시자가 들어가 게이트웨이의 정확 일치 검증에서 실패한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- OIDC_ISSUER_URL은 https://login.microsoftonline.com/<TENANT_GUID>/v2.0 형식(테넌트 도메인명이 아닌 GUID)이어야 하며, 도메인명을 쓰면 401 invalid_token(issuer mismatch)이 발생한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- API 권한에 openid, profile, email, offline_access(Microsoft Graph Delegated)를 추가하고 관리자 동의를 받아야 하며, offline_access가 없으면 refresh token이 발급되지 않아 약 1시간마다 재로그인이 필요하다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- Token configuration에서 email optional claim(ID 토큰)을 추가해야 하며, 사용자 Email 속성이 비어 있으면 토큰에 email이 들어가지 않아 게이트웨이에 `<sub>@unknown`으로 기록된다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 그룹에 App Role을 지정해 토큰에 반영되게 하려면 Entra ID P1/P2 라이선스가 필요하며, 무료 테넌트는 사용자에게 직접 역할을 지정해야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 역할이 없는 사용자의 로그인을 막으려면 Enterprise application Properties에서 Assignment required? = Yes로 설정한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 운영 환경에서는 조건부 액세스(MFA, 관리 기기), 로그인 빈도 정책, Assignment required=Yes를 적용하도록 권고된다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 포털 메뉴 명칭 참고
- Microsoft가 포털 메뉴 이름을 바꾸는 중이라, Entra ID → App registrations가 Identity → Applications → App registrations로 보일 수 있다. 찾기 어려우면 포털 상단 검색창에 "App registrations"를 입력한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 작업 순서 요약 (가이드 표 기준)
- 지금 바로 하는 작업: 앱 등록 → CLI용 리디렉션/공개 클라이언트 허용 → API 권한+관리자 동의 → email 클레임 → App Roles → 클라이언트 시크릿 → 테스트 사용자 → (선택) 그룹 → 사용자 역할 지정.
- CloudFront 생성 후에만 하는 작업: 관리 화면용 Web 리디렉션 주소 등록. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 앱 등록 설정 (App registrations)
- Supported account types는 반드시 Single tenant로 설정; 멀티테넌트(common)로 만들면 issuer에 {tenantid} 자리표시자가 들어가 게이트웨이의 정확 일치 검증에서 실패 [source: entra-id-setup-guide | as-of: 2026-12-10]
- Overview 화면의 Directory(tenant) ID와 Application(client) ID를 게이트웨이 환경변수에 사용 [source: entra-id-setup-guide | as-of: 2026-12-10]

## Authentication 설정
- Mobile and desktop applications 플랫폼에 localhost 콜백 3개(http://localhost:8090/callback, 8091, 8092) 등록, Allow public client flows=Yes 필수. Configure 후 반드시 Save 눌러야 함 (안 그러면 AADSTS50011/AADSTS500110) [source: entra-id-setup-guide | as-of: 2026-12-10]
- Allow public client flows=No면 토큰 교환 시 invalid_client 오류 [source: entra-id-setup-guide | as-of: 2026-12-10]
- Web 플랫폼에는 CloudFront HTTPS 도메인의 /api/auth/callback을 리디렉션 URI로 등록 (localhost 미허용, Implicit grant 체크 안 함) [source: entra-id-setup-guide | as-of: 2026-12-10]

## API 권한
- Microsoft Graph Delegated permissions: openid, profile, email, offline_access 체크 후 admin consent 필요 [source: entra-id-setup-guide | as-of: 2026-12-10]
- offline_access 누락 시 refresh token 미발급 → 토큰 만료(약 1시간)마다 재로그인 필요 [source: entra-id-setup-guide | as-of: 2026-12-10]

## Token configuration
- Optional claim으로 ID 토큰 타입에 email 추가 필요 (Microsoft Graph email permission 자동 요청) [source: entra-id-setup-guide | as-of: 2026-12-10]

## App roles
- Claude TeamA (Value: Claude_TeamA), Claude TeamB (Value: Claude_TeamB), Claude Admin (Value: ClaudeAdmin) [source: entra-id-setup-guide | as-of: 2026-12-10]
- Value 명명 규칙: 팀 역할은 `Claude_` 뒤에 팀 이름 한 번만 붙이고(밑줄 1회), 팀 이름에는 하이픈 사용 권장(예: Team-Infra); 대소문자/밑줄을 정확히 맞춰야 함. 관리자 역할 Value(ClaudeAdmin)는 게이트웨이의 ADMIN_GROUPS와 일치해야 함 [source: entra-id-setup-guide | as-of: 2026-12-10]

## Certificates & secrets
- Client secrets 탭에서 생성 후 Value(약 40자, ~ 포함)를 복사해야 함. Secret ID(GUID, 36자)를 넣으면 관리 화면 로그인이 AADSTS7000215(invalid client secret)로 실패 [source: entra-id-setup-guide | as-of: 2026-12-10]
- 시크릿은 .env/git에 저장하지 말고 실행 시에만 입력, 운영은 AWS Secrets Manager 사용 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 그룹/라이선스
- 그룹에 역할을 부여해도 Entra ID P1/P2 라이선스가 있어야 토큰에 반영됨. 무료 테넌트는 사용자에게 직접 역할 지정 필요 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 역할 지정 (Enterprise applications)
- Enterprise applications → 앱 → Users and groups에서 사용자별로 역할 지정(한 번에 역할 하나씩, 반복 필요) [source: entra-id-setup-guide | as-of: 2026-12-10]
- Properties → Assignment required=Yes로 설정하면 역할 없는 사용자의 로그인을 차단 가능 [source: entra-id-setup-guide | as-of: 2026-12-10]

## 검증 방법
- `curl -s https://login.microsoftonline.com/<TENANT_GUID>/v2.0/.well-known/openid-configuration | jq .issuer` 로 발급자 주소 확인 가능 (게이트웨이 배포 전에도 가능) [source: entra-id-setup-guide | as-of: 2026-12-10]

## 검증 (2026-12-10 배치 재확인)
- 본 엔티티의 모든 주요 수치/절차(포털 URL, 30분 소요, Single tenant 요구사항, issuer GUID 형식, App Roles 3종, 그룹 P1/P2 라이선스 요건)는 Entra ID 설정 가이드 (PDF) 원문과 그대로 일치함. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 추가 UI 세부사항
- Mobile and desktop applications 플랫폼 설정 화면에서 Microsoft가 제공하는 추천 리디렉션 URI 체크박스(예: `.../nativeclient`)는 체크하지 않아도 됨. [source: Entra ID 설정 가이드 (PDF), 2단계 | as-of: 2026-12-10]
- 신버전 포털의 'Authentication (Preview)' 화면에서는 'Allow public client flows' 설정이 Settings 탭 아래로 위치가 바뀌어 있음(구버전 화면에서는 Advanced settings 아래에 위치). [source: Entra ID 설정 가이드 (PDF), 2.1단계 | as-of: 2026-12-10]
- 테스트 사용자 UPN 명명 예시: dev01, cowork01, admin01 (도메인은 테넌트 기본값 사용). [source: Entra ID 설정 가이드 (PDF), 7단계 | as-of: 2026-12-10]
