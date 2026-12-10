---
name: AWSome AI Gateway 관리 화면 (Admin UI)
description: AWSome AI Gateway의 관리자용 웹 대시보드로 CloudFront를 통해 배포되고 Entra ID OIDC로 로그인함.
aliases: ["관리 화면", "Admin UI"]
metadata:
  type: topic
---

## 배포 및 로그인
- 관리 화면은 localhost가 아닌 HTTPS 리디렉션 주소만 허용됨. [source: entra-id-setup-guide | as-of: 2026-12-10]
- CloudFront 도메인은 배포 스크립트(45-cloudfront.sh) 실행 중 정해지며, 이후 Entra 앱의 Web 플랫폼 리디렉션 URI로 등록됨. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 게이트웨이의 Entra 전환은 50-oidc-entra-upgrade.sh 스크립트로 수행됨. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 관리 화면 로그인에는 클라이언트 시크릿(OIDC_ADMIN_UI_CLIENT_SECRET)이 필요함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 등록/오류
- 관리자는 관리 화면 접속 전에 api-key-helper를 직접 한 번 실행해 게이트웨이에 등록해야 함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- "This account is not registered in the gateway" 오류는 로그인만 하고(login) 등록(api-key-helper)을 하지 않았을 때 발생함. [source: entra-id-setup-guide | as-of: 2026-12-10]

## Web 플랫폼 세부 설정
- Front-channel logout URL: https://<ADMIN_UI_CF_DOMAIN>/ (비워 두어도 로그인 자체에는 문제없음). [source: entra-id-setup-guide | as-of: 2026-12-10]
- Implicit grant(Access tokens / ID tokens)는 체크하지 않음. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 운영 환경 권고 (13단계)
- 운영에서는 관리 화면용 Entra 앱을 CLI용 앱과 분리 등록하는 것을 권고함(토큰 대상 aud 구분, 시크릿 사용 클라이언트와 미사용 클라이언트 분리, 관리 화면에만 별도 관리자 지정·조건부 액세스 적용 가능). [source: entra-id-setup-guide | as-of: 2026-12-10]
- Assignment required = Yes, 조건부 액세스(MFA, 관리 기기), 로그인 빈도 정책을 회사 기준에 맞춰 적용 권고(구체적 기준 미정). [source: entra-id-setup-guide | as-of: 2026-12-10]
- 클라이언트 시크릿 만료 전 재발급 및 AWS Secrets Manager 값 교체 절차를 운영 문서에 포함할 것을 권고함(리허설에서는 수동 달력 기록으로 관리). [source: entra-id-setup-guide | as-of: 2026-12-10]

## 접속/인증
- HTTPS 리디렉션 주소만 허용되며(localhost 불가), 주소는 https://<ADMIN_UI_CF_DOMAIN>/api/auth/callback 이다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- CloudFront 도메인은 배포 스크립트(45-cloudfront.sh) 실행 중 정해지며, 그 이후에 Entra Web 플랫폼으로 등록한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 이 등록이 끝난 뒤 게이트웨이를 Entra로 전환하는 스크립트(50-oidc-entra-upgrade.sh)를 실행한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 로그인 성공 조건: 사용자가 게이트웨이에 이미 등록되어 있어야 하며(아니면 "This account is not registered in the gateway" 오류), 등록은 api-key-helper 최초 실행 시 이루어진다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 클라이언트 시크릿(OIDC_ADMIN_UI_CLIENT_SECRET)이 필요하며 .env/git에 저장하지 않고 실행 직전 입력하거나 Secrets Manager에 보관한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 최초 등록된 사용자의 팀은 예산이 $0으로 자동 생성되어 호출이 429로 막히므로 관리 화면에서 팀 예산을 설정해야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 관리자 계정으로 https://<ADMIN_UI_CF_DOMAIN>에 접속해 대시보드가 보이면 로그인 성공으로 판단한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 재검증 (2026-12-10 배치)
- CloudFront 배포(45-cloudfront.sh) → Web 리디렉션 URI 등록 → Entra 전환(50-oidc-entra-upgrade.sh) 순서, 클라이언트 시크릿 요구사항, 429 초기 예산 이슈 등 모든 기술 사실이 원문과 일치함. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 원문에는 운영 환경의 조건부 액세스(MFA, 관리 기기)·로그인 빈도 정책의 구체적 수치가 제시되어 있지 않고 '회사 기준에 맞춘다'로만 서술됨 — 확정된 정책 값 없음. [source: Entra ID 설정 가이드 (PDF), 13단계 | as-of: 2026-12-10]
