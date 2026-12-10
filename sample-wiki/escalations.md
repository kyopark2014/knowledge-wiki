# Escalations

## P0 — 즉시 확인 필요
1. **운영 테넌트 Entra ID P1/P2 라이선스 보유 여부 불명확.** 보유하지 않으면 그룹 기반 역할 할당(인사이동 자동 반영)이 불가능하여 사용자별 수동 역할 지정이 필요함. 운영 전환 전 확인 필수. [source: entra-id-setup-guide | as-of: 2026-12-10]
2. **클라이언트 시크릿(OIDC_ADMIN_UI_CLIENT_SECRET) 만료·롤오버 절차 미확정.** 현재 리허설에서는 수동 달력 기록으로만 관리되고 있어, 운영 환경에서 시크릿 만료 시 관리 화면 로그인 전면 장애 위험. 자동화/운영 문서화 필요. [source: entra-id-setup-guide | as-of: 2026-12-10]

## P1 — 운영 전환 전 확정 필요
3. CLI 앱(`llm-gateway-poc-app-registration`)과 관리 화면 앱을 운영에서 실제로 분리 등록할지 여부 및 마이그레이션 절차(기존 사용자/시크릿 전환)가 권고 수준에서만 존재하고 확정되지 않음. [source: entra-id-setup-guide | as-of: 2026-12-10]
4. 조건부 액세스(MFA, 관리 기기)·로그인 빈도 정책의 회사 기준이 문서에 미정의. [source: entra-id-setup-guide, 13단계 | as-of: 2026-12-10]
5. 운영(실제 고객) 테넌트로의 전환 구체적 시점/일정이 원문에 명시되어 있지 않음. [source: entra-id-setup-guide | as-of: 2026-12-10]

## P2 — 참고/저위험
6. `ADMIN_UI_CF_DOMAIN`(관리 화면 CloudFront 도메인)의 실제 값이 플레이스홀더로만 존재 — 배포(45-cloudfront.sh) 후 확정값 확인 필요. [source: entra-id-setup-guide | as-of: 2026-12-10]
7. `OIDC_EMAIL_CLAIM`을 `preferred_username`으로 대체할 경우(UPN이 실제 이메일과 다른 경우) 영향 범위가 문서에서 다뤄지지 않음. [source: entra-id-setup-guide | as-of: 2026-12-10]
8. 삼성 인터넷정기보험(2301)의 실제 보험가입금액 한도, 가입가능 연령/보험기간 구체 수치가 약관 요약 문서에 명시되지 않음 — 개별 계약 상담 시 상품설명서 별도 확인 필요. (낮은 긴급도, 계약 체결 전 참고용) [source: 삼성인터넷정기보험(무배당).md | as-of: 2024-01]

## 조직 메모 (리스크 아님)
- 게이트웨이/Entra 도메인 전반에 동일 원문을 서로 다른 source 레이블로 인용한 중복 기록이 있으나 내용 충돌은 없음(참고: [[entra-id-setup-guide]] 관련 relations/metrics/open_questions 파일들). 추가 조직화 시 슬러그 통합 권장.
- `llm-gateway-poc`와 `llm-gateway-poc-app-registration`은 동일 Entra 앱 등록을 가리키는 중복 슬러그였으며 이번 패스에서 `llm-gateway-poc-app-registration`로 병합(스텁 처리)함. 사실 충돌 없음.
- CONFLICT로 표시된 사실은 현재 없음.
