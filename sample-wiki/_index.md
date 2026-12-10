## Where to start
이 위키는 서로 무관한 두 도메인을 다룹니다: (1) AWSome AI Gateway × Entra ID SSO 설정, (2) 삼성 인터넷정기보험(2301) 약관. 관심 도메인의 Catalog 섹션에서 [[slug]]를 따라 이동하세요.

- Entra ID/게이트웨이 도메인의 모든 사실은 단일 원문 **entra-id-setup-guide**(= "Entra ID 설정 가이드 (PDF)", as-of 2026-12-10)에서 파생되었습니다. 두 분석 패스가 같은 원문을 서로 다른 source 레이블(`entra-id-setup-guide` / `Entra ID 설정 가이드 (PDF)`)로 인용해 일부 엔티티·relations·metrics·open_questions 파일에 사실이 중복 기록되어 있으나 **내용 충돌은 없습니다**.
- 보험 도메인의 모든 사실은 단일 원문 **삼성인터넷정기보험(무배당).md**(as-of 2024-01)에서 파생되었습니다.
- `llm-gateway-poc`는 `llm-gateway-poc-app-registration`과 거의 동일한 내용(동일 Entra 앱 등록)을 담았던 구 슬러그로, 이번에 해당 문서로 병합되었습니다 — 테스트 사용자 역할 할당(dev01/cowork01/admin01) 사실은 스텁에 보존되어 있으니 확인하세요.
- 날짜(as-of)가 붙은 사실은 리허설/PDF 작성 시점 기준입니다. 메모리가 지체될 수 있으므로 라이선스 보유 여부, 시크릿 만료, 운영 전환 일정 등 핵심 사실은 재확인하세요.
- 절차·체크리스트는 [[SKILL]], 리스크·미해결 사항은 [[escalations]]를 참고하세요.

## Catalog — AWSome AI Gateway / Entra ID SSO
- [[entra-id]] — Microsoft Entra ID(구 Azure AD): single-tenant 필수, issuer URL(GUID) 형식, P1/P2 라이선스 제약, App Role↔roles 클레임 매핑, 포털 메뉴명 변경 주의.
- [[llm-gateway-poc-app-registration]] — SSO용 Entra 앱 등록(舊 `llm-gateway-poc` 병합됨): Mobile/Desktop 플랫폼(localhost:8090-8092), Web 플랫폼(Admin UI), API 권한, App Roles 3종, 테스트 사용자 역할 할당.
- [[app-roles]] — Claude TeamA/TeamB/Admin App Role 정의와 Value 명명 규칙.
- [[awsome-ai-gateway]] — OIDC roles 클레임 기반 인증/인가, 설정 키 전체, 사용자/팀 자동 등록·예산($0 초기값), 발급자 검증 절차.
- [[admin-ui]] — CloudFront 배포 관리 화면: 로그인 흐름, 클라이언트 시크릿 취급, 운영 환경 분리·조건부 액세스 권고.
- [[claude-client-apps]] — Claude Code CLI/VS Code 확장/Desktop의 localhost 공개 클라이언트 로그인 흐름.

## Catalog — 삼성 인터넷정기보험(2301)
- [[samsung-internet-term-life-2301]] — 삼성생명 다이렉트 채널 판매 무배당 순수보장형 정기보험(2024-01 개정약관), 사망보험금 100%·장해 50%↑ 납입면제 등 주요 조항.
- [[samsung-life-insurance]] — 상품 판매 주체인 삼성생명보험주식회사, 콜센터·고객센터 연락처.
- [[disability-classification-table]] — 별표 수록 재해 정의(S00~Y84 등)와 13개 신체부위별 장해지급률 기준표.
- [[insurance-cancellation-withdrawal-rights]] — 생명보험 표준약관상 청약철회(15/30일)·계약취소(3개월)·계약무효 제도.
- [[insurance-grace-period-revival]] — 보험료 납입최고(14일 이상)·계약해지·부활(3년 이내)·특별부활 절차.

## Source documents
- entra-id-setup-guide (= Entra ID 설정 가이드 (PDF), as-of 2026-12-10) — 게이트웨이/Entra 도메인 전체 사실의 단일 출처. source 레이블이 두 가지로 혼재하나 내용은 일치.
- 삼성인터넷정기보험(무배당).md (as-of 2024-01) — 보험 도메인 전체 사실의 단일 출처.

## Known gaps (see [[escalations]])
- P0: 운영 테넌트 Entra ID P1/P2 라이선스 보유 여부 불명확
- P0: 클라이언트 시크릿 만료/롤오버 절차 미정(현재 수동 캘린더 관리)
- P1: CLI 앱/관리 화면 앱 분리 등록 여부 미확정
- P1: 조건부 액세스(MFA/관리 기기)·로그인 빈도 정책 미확정
- P1: 운영 전환 시점·신규 앱 등록 세부사항 미정
- P2: ADMIN_UI_CF_DOMAIN 실제 값 미확인, preferred_username 대체 영향범위 미검토
- P2: 삼성 보험 상품의 실제 가입금액 한도·가입연령/보험기간 구체 수치 미기재(상품설명서 별도 확인 필요)
