---
source_file: "Entra ID 설정 가이드 (PDF).pdf"
extracted_by: "ksdyb"
extracted_at: "2026-12-10T00:43:39.087881+00:00"
---

## Page 1

# Microsoft Entra ID 설정 가이드 — AWSome AI Gateway SSO 연동

> **Claude Code CLI · VS Code 확장 · Claude Desktop 사용자를 Entra ID로 로그인시켜 AWSome AI Gateway를 쓰게 하는 데 필요한 Entra 설정을 순서대로 정리했습니다.**
> 리허설(가상 고객 테넌트)에서 실제로 해 보고 검증한 순서입니다. 그때 겪은 오류와 해결 방법도 함께 남겼습니다.

- **대상:** Entra 관리자(전역 관리자 또는 애플리케이션 관리자 권한)
- **포털:** Microsoft Entra 관리 센터 — https://entra.microsoft.com
- **소요 시간:** 약 30분. 2단계(Web 리디렉션 주소)만 게이트웨이 CloudFront를 만든 뒤에 합니다.
- **표기:** `<...>`는 각 환경 값으로 바꿉니다.

## 한눈에 보는 순서

| # | 할 일 | 메뉴 | 시점 |
|---|------|------|------|
| 1 | 앱 등록 | App registrations → New registration | 지금 |
| 2.1 | CLI용 리디렉션 주소 + 공개 클라이언트 허용 | 앱 → Authentication → Mobile and desktop applications | 지금 |
| 3 | API 권한 + 관리자 동의 | 앱 → API permissions | 지금 |
| 4 | email 클레임 | 앱 → Token configuration | 지금 |
| 5 | App Roles 만들기 | 앱 → App roles | 지금 |
| 6 | 클라이언트 시크릿(관리 화면용) | 앱 → Certificates & secrets | 지금 |
| 7 | 테스트 사용자 만들기 | Entra ID → Users | 지금 |
| 8 | (선택) 그룹 만들기 | Entra ID → Groups | 지금 |
| 9 | 사용자에게 역할 지정 | Enterprise applications → 앱 → Users and groups | 지금 |
| 2.2 | 관리 화면용 Web 리디렉션 주소 | 앱 → Authentication → Web | CloudFront 생성 후 |

> **메뉴 이름 참고:** Microsoft가 포털 메뉴 이름을 바꾸는 중이라 Entra ID → App registrations가 Identity → Applications → App registrations로 보일 수 있습니다. 찾기 어려우면 맨 위 검색창에 "App registrations"를 입력하세요.

## 1. 앱 등록

**Entra ID → App registrations → + New registration**

| 항목 | 값 |
|------|-----|
| Name | `llm-gateway-poc` (자유) |
| Supported account types | Accounts in this organizational directory only (Single tenant) |
| Redirect URI | 비워 둠 (2단계에서 플랫폼으로 추가) |

**Register**를 누른 뒤 **Overview** 화면에서 두 값을 기록합니다.
## Page 2

| 화면 이름 | 쓰는 곳 |
|---|---|
| Directory (tenant) ID (GUID) | ENTRA_TENANT_ID, OIDC_ISSUER_URL |
| Application (client) ID (GUID) | ENTRA_CLIENT_ID, OIDC_AUDIENCE, OIDC_ADMIN_UI_CLIENT_ID |

> **[주의]** 멀티테넌트로 만들면 안 됩니다. 멀티테넌트(common)는 발급자(issuer)에 {tenantid} 자리표시자가 들어가서, 게이트웨이의 정확 일치 검증에서 실패합니다.

## 2. 인증 (Authentication)

이후 3~6단계는 모두 App registrations → llm-gateway-poc를 연 뒤, 왼쪽 Manage 메뉴에서 합니다.

### 2.1 CLI·IDE·Desktop 로그인용 (지금)

1. Manage → Authentication → + Add a platform → Mobile and desktop applications
2. Custom redirect URIs에 세 줄을 넣고 Configure를 누릅니다.

```
http://localhost:8090/callback
http://localhost:8091/callback
http://localhost:8092/callback
```

- 위에 나오는 추천 URI 체크박스(.../nativeclient 등)는 체크하지 않아도 됩니다.

3. 같은 화면 아래 Advanced settings → Allow public client flows를 Yes로 바꾸고, 맨 위 Save를 누릅니다.
   - 새 화면(Authentication (Preview))에서는 이 설정이 Settings 탭에 있습니다.

> **[주의]** Save를 꼭 누르세요. Configure만 누르고 저장하지 않으면 리디렉션 주소가 남지 않고, 로그인할 때 AADSTS500110이 납니다.
>
> **[주의]** Allow public client flows = Yes를 빠뜨리면 로그인 마지막 단계(토큰 교환)에서 invalid_client가 납니다.

### 2.2 관리 화면(admin-ui) 로그인용 (CloudFront 생성 후)

관리 화면은 localhost가 아니라 HTTPS 리디렉션 주소만 허용됩니다. CloudFront 도메인은 배포 중(45-cloudfront.sh)에 정해지므로, 그 뒤에 등록합니다.

1. Manage → Authentication → + Add a platform → Web
2. 값을 넣고 Configure → Save를 누릅니다.

| 항목 | 값 |
|---|---|
| Redirect URIs | https://<ADMIN_UI_CF_DOMAIN>/api/auth/callback |
| Front-channel logout URL | https://<ADMIN_UI_CF_DOMAIN>/ (비워도 로그인에는 문제없음) |
| Implicit grant (Access tokens / ID tokens) | 체크하지 않음 |

- 기존 Mobile and desktop applications 플랫폼은 그대로 둡니다. 한 앱에 두 플랫폼이 함께 있어도 서로 충돌하지 않습니다.
- 이 등록이 끝난 뒤 게이트웨이를 Entra로 전환합니다(50-oidc-entra-upgrade.sh).

## 3. API 권한 (refresh token에 필요)

1. Manage → API permissions → + Add a permission → Microsoft Graph → Delegated permissions
## Page 3

# 2. OpenID permissions에서 openid, profile, email, offline_access를 체크하고 Add permissions를 누릅니다.

3. 목록 위 Grant admin consent for <테넌트명> → Yes를 누릅니다. Status 열이 모두 초록 체크로 바뀌면 됩니다.

> **[주의]** `offline_access`가 없으면 refresh token이 나오지 않습니다. 그러면 토큰이 만료되는 약 1시간마다 다시 로그인해야 합니다.

## 4. email 클레임

1. Manage → Token configuration → + Add optional claim
2. Token type은 ID를 고르고, email을 체크한 뒤 Add를 누릅니다.
3. "Turn on the Microsoft Graph email permission" 창이 뜨면 체크하고 Add를 누릅니다.

> 사용자 계정에 Email 속성이 비어 있으면 토큰에 email이 들어가지 않습니다. 그러면 게이트웨이에는 사용자가 `<sub>@unknown`으로 기록됩니다(7단계 참고).

## 5. App Roles (팀·관리자 구분)

게이트웨이는 토큰의 roles 클레임을 읽어 사용자의 팀과 관리자 여부를 정합니다. 그룹 클레임은 GUID로 오고 그룹이 200개를 넘으면 잘리는 문제가 있어서, 그룹 대신 App Role을 씁니다.

Manage → App roles → + Create app role에서 하나씩 만듭니다.

| Display name | Allowed member types | Value (토큰에 실리는 값) | 의미 |
|---|---|---|---|
| Claude TeamA | Users/Groups | `Claude_TeamA` | 팀 TeamA |
| Claude TeamB | Users/Groups | `Claude_TeamB` | 팀 TeamB |
| Claude Admin | Users/Groups | `ClaudeAdmin` | 게이트웨이 관리자 |

- 각 역할마다 Description은 자유롭게 넣고, Do you want to enable this app role?을 체크한 뒤 Apply를 누릅니다.

> **[주의] Value 규칙**
> - 팀 역할은 반드시 `Claude_` 뒤에 팀 이름을 붙입니다. 밑줄(_)은 `Claude_` 뒤 한 번만 씁니다. 게이트웨이가 밑줄을 부서/팀 구분자로 쓰기 때문입니다. 팀 이름에는 하이픈(Team-Infra)을 쓰세요.
> - Display name이 아니라 Value가 토큰에 실립니다. 대소문자와 밑줄 금해까지 정확히 맞춰야 합니다.
> - 관리자 역할 Value(ClaudeAdmin)는 게이트웨이 설정 ADMIN_GROUPS와 같아야 합니다.

## 6. 클라이언트 시크릿 (관리 화면 로그인용)

1. Manage → Certificates & secrets → Client secrets 탭 → + New client secret
2. 설명과 만료 기간을 정하고 Add를 누릅니다.
3. 만들어진 줄의 Value 열을 바로 복사합니다.

> **[주의]** Secret ID가 아니라 Value를 복사하세요. Secret ID(GUID, 36자)를 넣으면 관리 화면 로그인이 `AADSTS7000215 (invalid client secret)`으로 실패합니다. Value는 보통 ~가 섞인 약 40자 문자열이고, 화면을 떠나면 다시 볼 수 없습니다.
> - 시크릿은 .env나 git에 저장하지 마세요. 실행할 때만 넣고, 운영 환경에서는 AWS Secrets Manager에 보관합니다.
> - 만료일을 달력에 적어 두세요. 만료되면 관리 화면 로그인이 실패합니다.
## Page 4

# 7. 테스트 사용자 만들기

Entra ID → Users → All users → + New user → Create new user

| 항목 | 값 |
|---|---|
| User principal name | 예: `dev01`, `cowork01`, `admin01` (도메인은 기본값) |
| Password=[REDACTED_PASSWORD] 자동 생성 값을 복사해 둠 | |
| Properties 탭 → Contact information → Email | UPN과 같은 주소 (꼭 채우기) |

Review + create → Create를 누릅니다.

> **[TIP]** 처음 로그인 시 비밀번호 변경 화면이 나옵니다. 데모 중에 이 화면이 끼어들지 않게 하려면, 미리 시크릿 창에서 https://myapps.microsoft.com 에 각 사용자로 한 번씩 로그인해 비밀번호를 바꿔 두세요.

# 8. (선택) 그룹 만들기

Entra ID → Groups → All groups → + New group에서 Group type을 Security로 하고, 팀별 그룹(예: **TeamA**)을 만들어 사용자를 넣습니다.

> **[주의]** 그룹에 역할을 주는 것(9단계)은 Entra ID P1/P2 라이선스가 있어야 토큰에 반영됩니다. 무료 테넌트라면 이 단계는 건너뛰고 9단계에서 사용자에게 직접 역할을 주세요.

# 9. 사용자에게 역할 지정

이 단계만 메뉴가 다릅니다. App registrations가 아니라 Enterprise applications에서 합니다.

Entra ID → Enterprise applications → All applications → **llm-gateway-poc** → Manage → Users and groups → + Add user/group

- 한 번에 역할 하나만 지정할 수 있어서, 역할마다 반복합니다.

| 사용자 | 역할 |
|---|---|
| dev01 | Claude TeamA |
| cowork01 | Claude TeamB |
| admin01 | Claude TeamA |
| admin01 | Claude Admin |

> **[주의]** 관리자에게도 팀 역할을 꼭 같이 주세요. 게이트웨이는 팀이 맞지 않는 사용자를 거부합니다(`OIDC_REJECT_UNMATCHED_GROUPS=true`). 그래서 `ClaudeAdmin`만 있으면 로그인할 때 403 `no_matching_team_group`이 납니다.
>
> **[주의]** 무료 테넌트에서는 그룹에 준 역할이 토큰에 들어가지 않습니다. 사용자에게 직접 지정한 역할만 들어갑니다. 위 표처럼 사용자(User) 단위로 지정하세요.

(권장) 역할이 없는 사용자 막기: 같은 앱의 Manage → Properties → Assignment required? = Yes → Save로 바꾸면, 역할이 없는 사용자는 로그인 자체가 거부됩니다.
## Page 5

# 10. 게이트웨이에 넣을 값

```
ENTRA_TENANT_ID=<Directory (tenant) ID>
ENTRA_CLIENT_ID=<Application (client) ID>
OIDC_ISSUER_URL=https://login.microsoftonline.com/<ENTRA_TENANT_ID>/v2.0   # 도메인명 말고 GUID
OIDC_AUDIENCE=<ENTRA_CLIENT_ID>
OIDC_ADMIN_UI_CLIENT_ID=<ENTRA_CLIENT_ID>        # 같은 앱을 관리 화면에도 쓰는 경우
OIDC_GROUPS_CLAIM=roles
OIDC_GROUP_PREFIX=Claude_
OIDC_EMAIL_CLAIM=email
OIDC_SCOPES="openid profile email offline_access"
ADMIN_GROUPS=ClaudeAdmin
# OIDC_ADMIN_UI_CLIENT_SECRET 은 파일에 넣지 말고 실행 직전에만 입력:
#   read -rs OIDC_ADMIN_UI_CLIENT_SECRET && export OIDC_ADMIN_UI_CLIENT_SECRET
```

# 11. 확인하기

**① 발급자(issuer) 주소** – 게이트웨이 배포 전에도 확인할 수 있습니다.

```
curl -s https://login.microsoftonline.com/<TENANT_GUID>/v2.0/.well-known/openid-configuration | jq .issuer
# "https://login.microsoftonline.com/<TENANT_GUID>/v2.0" 이 나오면 정상
```

**② 첫 로그인과 사용자 등록** – 게이트웨이 배포와 Entra 전환이 끝난 뒤에 합니다.

```
gateway-cli login                                    # 브라우저에서 테스트 사용자로 로그인
api-key-helper > /dev/null && echo "exchange OK"      # 게이트웨이에 사용자 등록 + 가상 키 발급
```

- `gateway-cli login`은 Entra 토큰을 받아 저장하기만 합니다. 게이트웨이에 사용자가 실제로 만들어지는 건 `api-key-helper`가 처음 실행될 때입니다. 평소에는 Claude Code나 Desktop이 이 helper를 자동으로 부르지만, 관리자는 관리 화면에 들어가기 전에 한 번 직접 실행해서 등록해야 합니다.
- `api-key-helper`는 가상 키를 화면에 출력하므로 위처럼 출력을 버리세요.
- 등록되면 그 사용자의 팀이 자동으로 만들어지는데, 처음에는 예산이 $0이라 호출이 429로 막힙니다. 관리 화면에서 팀 예산을 넣어 주세요.

**③ 관리 화면 로그인** – `https://<ADMIN_UI_CF_DOMAIN>`에 관리자 계정으로 들어가 대시보드가 보이면 성공입니다.
## Page 6

# 12. 자주 나는 오류

| 증상 | 원인 | 해결 |
|---|---|---|
| `AADSTS50011` redirect URI does not match | 2.1의 localhost 주소가 저장되지 않았거나 오타(`https`, 끝의 `/`, `127.0.0.1`) | Authentication에서 세 주소를 다시 넣고 Save |
| 토큰 교환 시 `invalid_client` | Allow public client flows가 No | 2.1의 3번 |
| 관리 화면 로그인 `AADSTS7000215` | 시크릿 Value 대신 Secret ID를 넣음 | 새 시크릿을 만들어 Value를 넣고 다시 적용 |
| 관리 화면 "This account is not registered in the gateway" | 게이트웨이에 사용자가 아직 없음(`login`만 하고 등록 안 함) | 11‑②의 `api-key-helper`를 한 번 실행 |
| `403 no_matching_team_group` | ① 브라우저에 남아 있던 다른 계정(테넌트 소유자 등)으로 로그인됨 ② 팀 역할 미지정 ③ 테넌트에서 그룹으로만 역할 지정 | ① `gateway-cli logout` 후 시크릿 창에서 Use another account로 정확한 사용자 선택 ② 9단계 ③ 사용자에게 직접 지정 |
| 로그인은 되는데 모든 호출이 `429` | 자동 생성된 팀 예산 $0 | 관리 화면에서 팀 예산 설정 |
| `401 invalid_token` (issuer mismatch) | 발급자 주소에 테넌트 도메인명을 씀 | GUID 형식으로 교정 |
| 1시간마다 다시 로그인 | `offline_access` 누락 | 3단계 |
| 사용자가 `<sub>@unknown`으로 기록됨 | 사용자 Email 속성이 비었거나 email 클레임 미설정 | 4‑7단계, 또는 `OIDC_EMAIL_CLAIM=preferred_username` |

> **[TIP]** 계정이 섞이지 않게 하는 팁: 같은 PC에서 여러 테스트 계정을 쓰면 브라우저 세션 때문에 엉뚱한 계정으로 로그인되기 쉽습니다. 계정별로 브라우저 프로필을 따로 쓰거나 시크릿 창을 쓰고, 로그인 화면 오른쪽 위의 계정을 꼭 확인하세요.

---

# 13. 운영 환경 권고

- 관리 화면 앱 분리: 리허설에서는 CLI와 관리 화면이 앱 하나를 같이 썼습니다. 운영에서는 관리 화면용 앱을 따로 등록하는 게 좋습니다. 그래야 토큰 대상(aud)이 구분되고, 시크릿을 쓰는 클라이언트와 안 쓰는 클라이언트가 섞이지 않으며, 관리 화면에만 관리자 지정과 조건부 액세스를 따로 걸 수 있습니다.
- 그룹 기반 지정: P1/P2 라이선스가 있으면 팀 그룹에 역할을 지정해 인사 이동이 자동으로 반영되게 합니다.
- Assignment required = Yes, 조건부 액세스(MFA, 관리 기기), 로그인 빈도 정책을 회사 기준에 맞춥니다.
- dev‑login 끄기: 운영 환경에서는 게이트웨이의 dev‑login을 반드시 끕니다(`DEV_LOGIN_ENABLED=false`).
- 시크릿 만료 관리: 시크릿 만료 전에 새로 발급하고 Secrets Manager 값을 바꾸는 절차를 운영 문서에 넣습니다.
