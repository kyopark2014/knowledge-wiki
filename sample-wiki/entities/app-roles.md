---
name: AWSome AI Gateway용 Entra App Roles
description: Entra ID 앱 등록에 정의된, AWSome AI Gateway의 팀 소속과 관리자 권한을 토큰에 담기 위한 App Role 세트.
aliases: ["Claude App Roles"]
metadata:
  type: topic
---

## 정의된 역할
- Claude TeamA: Allowed member types Users/Groups, Value `Claude_TeamA`, 의미는 팀 TeamA. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- Claude TeamB: Value `Claude_TeamB`, 의미는 팀 TeamB. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- Claude Admin: Value `ClaudeAdmin`, 의미는 게이트웨이 관리자. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 각 역할 생성 시 Description은 자유 입력, "Do you want to enable this app role?"을 체크해야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 명명 규칙
- 팀 역할 Value는 반드시 `Claude_` 뒤에 팀 이름을 붙이고, 밑줄(_)은 `Claude_` 뒤 한 번만 쓴다(게이트웨이가 밑줄을 구분자로 사용하기 때문). 팀 이름에 구분이 필요하면 하이픈을 사용한다(예: Team-Infra). [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 토큰에 실리는 값은 Display name이 아니라 Value이므로 대소문자와 밑줄 규칙을 정확히 맞춰야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 관리자 역할 Value(ClaudeAdmin)는 게이트웨이 설정 ADMIN_GROUPS와 동일해야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]
- 무료 테넌트에서는 그룹에 지정한 역할이 토큰에 반영되지 않으므로, 사용자(User) 단위로 역할을 직접 지정해야 한다. [source: Entra ID 설정 가이드 (PDF) | as-of: 2026-12-10]

## 재검증 (2026-12-10 배치)
- App Role 3종(Claude TeamA/Claude TeamB/Claude Admin)의 Value 값과 명명 규칙이 원문과 정확히 일치함. 추가로 확인된 사항: 각 역할 생성 화면에서 'Allowed member types'를 'Users/Groups'로 지정해야 하며, 이는 그룹 기반 할당(8~9단계)과 연결됨. [source: Entra ID 설정 가이드 (PDF), 5단계 | as-of: 2026-12-10]
