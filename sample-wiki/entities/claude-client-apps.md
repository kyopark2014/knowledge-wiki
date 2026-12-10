---
name: Claude 클라이언트 애플리케이션 (Code CLI, VS Code 확장, Desktop)
description: Entra ID를 통해 AWSome AI Gateway에 로그인하는 Claude Code CLI, VS Code 확장, Claude Desktop 클라이언트들.
aliases: ["Claude Code CLI", "Claude Desktop", "VS Code 확장"]
metadata:
  type: topic
---

## 로그인 방식
- localhost:8090/8091/8092 콜백 포트를 사용하는 공개 클라이언트(Public client) 흐름으로 로그인함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- gateway-cli login 명령으로 Entra 토큰을 받아 로컬에 저장함. [source: entra-id-setup-guide | as-of: 2026-12-10]
- 평소에는 Claude Code나 Desktop이 api-key-helper를 자동으로 호출하여 가상 키를 발급받음. [source: entra-id-setup-guide | as-of: 2026-12-10]

## 재검증 (2026-12-10 배치)
- localhost:8090/8091/8092 공개 클라이언트 흐름, gateway-cli login, api-key-helper 자동 호출 동작이 원문과 일치함. 추가: 포털 상 추천 리디렉션 URI 체크박스(.../nativeclient 등)는 체크 불필요. [source: Entra ID 설정 가이드 (PDF), 2.1단계 | as-of: 2026-12-10]
