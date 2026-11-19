

## 실행 방법

### Flask 서버로 실행 (로그인 등 실제 기능 확인)

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # 처음 한 번
python run.py                    # → http://127.0.0.1:5001
```

- 메모리 저장소의 테스트 계정은 `test1234` / `test1234!`, `eum2026` / `eum2026!!`입니다.
- MySQL 접속 정보가 비어 있으면 메모리 저장소를 사용합니다. 이때는 서버를 재시작하면 가입 정보가 초기화됩니다.
- 테스트 실행: `python -m pytest`

### Live Server로 실행 (화면만 확인)

Live Server에서 `app/templates/home/index.html`을 열어도 됩니다. 이 경우 Flask 서버가 없으므로
`static/js/api/auth.js`가 자동으로 **mock 모드**로 바뀌어 위 테스트 계정으로 로그인 화면을 확인할 수 있습니다.

## 습득물 등록 화면 확인

`python run.py`로 Flask를 실행한 뒤 아래 경로를 엽니다.

| 화면 | 로컬 | 배포 반영 후 |
|---|---|---|
| 습득물 등록 | [등록](http://127.0.0.1:5001/app/templates/items/register.html) | [등록](https://ssu-proj-eum.enzonic.dev/app/templates/items/register.html) |
| 습득물 등록 완료 | [완료](http://127.0.0.1:5001/app/templates/items/register-complete.html) | [완료](https://ssu-proj-eum.enzonic.dev/app/templates/items/register-complete.html) |
| 분실물 등록 | [등록](http://127.0.0.1:5001/app/templates/items/register-lost.html) | [등록](https://ssu-proj-eum.enzonic.dev/app/templates/items/register-lost.html) |
| 분실물 등록 완료 | [완료](http://127.0.0.1:5001/app/templates/items/register-lost-complete.html) | [완료](https://ssu-proj-eum.enzonic.dev/app/templates/items/register-lost-complete.html) |

등록 버튼을 누르면 입력값과 사진을 서버에 저장하고(로그인 필요) 완료 페이지에 등록 번호와 대표 사진을 보여 줍니다.
DB를 설정하지 않으면 메모리에 저장되어 서버를 끄면 사라집니다.

### 분실물·습득물 등록 구조

```text
items-register.js (화면) → static/js/api/items.js → routes/items.py (POST /api/items/found, /api/items/lost)
                                                  → services/item_registration.py (입력값 검증)
                                                  → found_item_repository / lost_item_repository (+ item_photos)
```

- **로그인한 회원만** 등록할 수 있습니다. 등록한 회원 id(`user_id`)를 함께 저장해 나중에 수정·반환 완료 처리에 씁니다.
- 필드 이름은 화면 input의 `name`과 같습니다. 서버 검증에 걸리면 `{ code: "INVALID_FIELD", field: "<input id>", message }`를 돌려주고,
  화면은 해당 칸 아래(`#<id>-error`)에 문구를 보여 줍니다.
- **사진**: 브라우저에서 긴 변 1280px JPEG로 줄여서 보냅니다(업로드 용량 감소 + 사진 속 GPS 등 메타데이터 제거).
  서버는 파일 앞부분으로 JPG/PNG인지 확인하고 `item_photos` 테이블에 저장합니다. 배포 서버 디스크는 재배포 시 지워질 수 있어 DB에 둡니다.
  사진 주소: `GET /api/items/photos/<id>`
- **좌표**: 상세 장소를 입력하면 브라우저에서 Google Geocoder로 좌표를 구해 `lat`/`lng`로 함께 보냅니다.
  실패하면(키에 Geocoding API가 꺼져 있는 경우 등) 좌표 없이 저장되며, 이때는 목록·검색에는 나오지만 지도 핀·경로 매칭에서는 빠집니다.
- **연락처**(이름·전화·이메일, 공개 여부)는 DB에만 저장하고 공개 API 응답에는 넣지 않습니다.
- 목록 API(`GET /api/items`)는 `type=lost`면 분실물, 비우면 습득·분실을 날짜 최신순으로 합쳐서 돌려줍니다.

## 로그인 구조

```text
login.js (화면) → static/js/api/auth.js (API 호출) → routes/auth.py (/api/auth/*)
              → services/auth_service.py (비밀번호 확인) → repositories/user_repository.py (저장소)
```

| API | 설명 | 성공 | 실패 |
|---|---|---|---|
| `POST /api/auth/login` `{loginId, password}` | 로그인, 세션 쿠키 발급 | 200 `{user}` | 400 `MISSING_FIELDS`, 401 `INVALID_CREDENTIALS` |
| `POST /api/auth/logout` | 로그아웃 | 200 | |
| `GET /api/auth/me` | 현재 로그인한 사용자 | 200 `{user}` | 401 `NOT_LOGGED_IN` |
| `GET /api/auth/check-id?loginId=` | 아이디 중복 확인 | 200 `{available}` | 400 `INVALID_LOGIN_ID` |
| `POST /api/auth/signup` `{loginId, password}` | 회원가입 (가입 후 로그인 화면으로 이동) | 201 `{user}` | 400 `INVALID_LOGIN_ID`·`INVALID_PASSWORD`, 409 `DUPLICATE_LOGIN_ID` |

`user` 형식: `{ "id": 1, "loginId": "test1234", "nickname": "테스트" }`

## 이동 경로 (구글 타임라인)

홈 화면의 **내 이동 경로 불러오기**로 구글 지도 앱에서 내보낸 타임라인 JSON을 올리면, 선택한 기간의 경로를 지도에 그리고 경로 주변 습득물을 보여 줍니다.
파일은 브라우저(`static/js/workers/timeline-parser.js`)에서만 분석하고, 사용자가 **경로 저장**을 눌렀을 때만 단순화한 좌표를 서버에 보냅니다.
테스트용 가상 타임라인: `tests/sample-timeline.json`

```text
home-journey.js (화면) → static/js/api/routes.js (API 호출) → routes/journey.py (/api/routes/*)
                      → services/route_service.py (검사·저장), services/match_service.py (주변 습득물)
                      → repositories/route_repository.py (저장소), found_item_repository.py (습득물)
```

| API | 설명 | 로그인 |
|---|---|---|
| `GET /api/routes` | 내 경로 목록 | 필요 |
| `POST /api/routes` `{name, rangeStart, rangeEnd, paths, activities, visits}` | 경로 저장 (최대 20개) | 필요 |
| `GET /api/routes/<id>` | 경로 하나 | 필요 |
| `DELETE /api/routes/<id>` | 경로 삭제 | 필요 |
| `GET /api/routes/<id>/matches?radius=300` | 저장된 경로 주변 습득물 (반경 50~2000m) | 필요 |
| `POST /api/routes/matches` `{radius, paths, activities, visits}` | 저장하지 않은 경로 주변 습득물 | 불필요 |

- 주변 습득물 조건: 경로(선·방문 지점)에서 반경 이내이고, **사용자가 그 근처를 지나간 뒤에 습득된** 물건.
- DB 없이 실행하면 습득물은 **임시 샘플 데이터**로 시작합니다(`found_item_repository.py`의 `SAMPLE_ITEMS`, `.env`의 `SEED_SAMPLE_ITEMS=0`으로 끔).
  DB를 연결하면 `found_items` 테이블을 씁니다.
- 지도는 Google Maps JavaScript API를 씁니다. 키는 `static/js/config.js`에 설정하고, Google Cloud Console에서 HTTP 리퍼러 제한을 겁니다.

## MySQL 연결

1. Enzonic Databases의 **Connect** 화면에서 호스트, 포트, DB 이름, 사용자명, 비밀번호를 확인합니다.
2. 연결할 DB에 [`scripts/mysql_schema.sql`](scripts/mysql_schema.sql)을 한 번 실행해 `users`, `user_routes`, `found_items`, `lost_items`, `item_photos` 테이블을 생성합니다.
   **이미 테이블을 만든 DB**라면 [`scripts/migrate_002_found_items_region.sql`](scripts/migrate_002_found_items_region.sql)(안 했다면)과
   [`scripts/migrate_003_item_registration.sql`](scripts/migrate_003_item_registration.sql)을 순서대로 한 번씩 실행합니다. 등록 기능은 003 실행 후에 동작합니다.
3. 로컬 `.env` 또는 배포 환경의 환경변수에 `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`를 설정하고 `SECRET_KEY`에 임의 문자열을 지정합니다. DB 연결에는 TLS와 서버 인증서 검증을 사용합니다. 별도 CA 인증서가 필요한 환경에서는 `DB_SSL_CA`에 PEM 파일 경로를 설정합니다.
4. 앱을 실행하고 테스트 계정으로 가입합니다. 앱을 다시 실행한 뒤 같은 계정으로 로그인하면 DB 저장을 확인할 수 있습니다. 자동 생성되는 개발용 계정은 메모리 저장소에서만 제공됩니다.

Enzonic Deploy는 루트의 `main.py`를 실행 진입점으로 사용합니다. 절전 상태인 MySQL에 연결할 때는 기본 25초까지 기다립니다. `DB_CONNECT_TIMEOUT`으로 조정할 수 있으며, 시간이 초과되면 인증 API에서 재시도 안내를 반환합니다.

## 편집할 파일
## 현재 파일·폴더 구조

`[메모]`는 용도 설명만 남긴 미사용 파일입니다.

```text
ssu_proj_eum/
├─ app/
│  ├─ __init__.py                 # Flask 앱 생성·설정, 정적 화면 서빙
│  ├─ routes/                     # [메모] 서버 URL 연결 자리
│  │  ├─ __init__.py              # 라우트 패키지 설명
│  │  ├─ auth.py                  # 로그인 API (/api/auth/*)
│  │  ├─ home.py                  # 홈 라우트 설명
│  │  ├─ items.py                 # 목록·지도·등록 라우트 설명
│  │  ├─ journey.py               # 이동 동선 라우트 설명
│  │  └─ pages.py                 # 계정·안내 라우트 설명
│  ├─ repositories/
│  │  ├─ user_repository.py       # 사용자 저장소 인터페이스와 메모리 구현
│  │  ├─ mysql_user_repository.py # MySQL 사용자 저장소
│  │  ├─ found_item_repository.py # 습득물 저장소 인터페이스·메모리 구현·샘플 데이터
│  │  ├─ lost_item_repository.py  # 분실물 저장소 인터페이스·메모리 구현
│  │  ├─ item_photo_repository.py # 분실·습득물 사진 저장소
│  │  └─ mysql_*_repository.py    # 각 저장소의 MySQL 구현
│  ├─ services/
│  │  ├─ __init__.py              # 서비스 패키지 설명
│  │  ├─ auth_service.py          # 로그인·비밀번호 확인 로직
│  │  └─ item_registration.py     # 분실·습득물 등록 입력값 검증
│  ├─ templates/                  # Flask에서 제공하는 독립 HTML 화면
│  │  ├─ base.html                # [메모] 이전 공통 레이아웃 자리
│  │  ├─ placeholder.html         # [메모] 준비 중 화면 작성 안내
│  │  ├─ components/
│  │  │  ├─ header.html           # [메모] 이전 공통 헤더 자리
│  │  │  └─ footer.html           # [메모] 이전 공통 푸터 자리
│  │  ├─ home/
│  │  │  └─ index.html            # 01 홈 화면 (본문 준비 중)
│  │  ├─ auth/
│  │  │  ├─ login.html            # 로그인 화면 (로그인 API 연동)
│  │  │  ├─ signup.html           # 회원가입 화면 (중복 확인·가입 API 연동)
│  │  │  ├─ find-id.html          # 아이디 찾기 준비 중 화면
│  │  │  └─ reset-password.html   # 비밀번호 재설정 준비 중 화면
│  │  ├─ map/
│  │  │  └─ index.html            # 지도에서 찾기 준비 중 화면
│  │  ├─ items/
│  │  │  ├─ list.html             # 분실물 목록 준비 중 화면
│  │  │  ├─ register.html         # 습득물 등록 화면
│  │  │  └─ register-complete.html # 습득물 등록 완료 화면
│  │  ├─ journey/
│  │  │  └─ index.html            # 이동 동선 탐색 준비 중 화면
│  │  └─ info/
│  │     ├─ guide.html            # 이용 안내 준비 중 화면
│  │     ├─ terms.html            # 이용약관 준비 중 화면
│  │     └─ privacy.html          # 개인정보처리방침 준비 중 화면
│  └─ static/                     # 화면에서 사용하는 정적 파일
│     ├─ css/
│     │  ├─ tokens.css           # 공통 색상·서체·간격 변수
│     │  ├─ base.css             # 기본 스타일
│     │  ├─ components.css       # 헤더·푸터·버튼 등 공통 스타일
│     │  └─ pages/
│     │     ├─ home.css          # 홈 전용 스타일
│     │     ├─ login.css         # 로그인·회원가입 공통 계정 UI 스타일
│     │     └─ signup.css        # 회원가입 전용 스타일
│     ├─ js/
│     │  ├─ common.js            # 모바일 메뉴 UI 동작
│     │  ├─ components/
│     │  │  ├─ .gitkeep          # 공통 UI 스크립트 폴더 유지
│     │  │  └─ account-nav.js    # 헤더 로그인 상태 표시·로그아웃
│     │  ├─ api/
│     │  │  └─ auth.js           # 인증 API 호출 (server/mock 자동 전환)
│     │  └─ pages/
│     │     ├─ .gitkeep          # 페이지 스크립트 폴더 유지
│     │     ├─ login.js          # 로그인 제출·오류 표시·아이디 저장
│     │     └─ signup.js         # 입력 검사·중복 확인·가입 제출
│     ├─ images/
│     │  └─ .gitkeep             # 이미지 폴더 유지
│     └─ icons/
│        ├─ .gitkeep            # 아이콘 폴더 유지
│        ├─ eum-logo.svg        # 글자를 포함한 상단 로고
│        ├─ eum-symbol.svg      # 기존 심볼 단독 로고
│        ├─ login-check.svg     # 체크 아이콘
│        ├─ login-chevron-right.svg # 경로 구분 화살표
│        ├─ login-eye-off.svg   # 비밀번호 숨김 아이콘
│        └─ login-info.svg      # 안내 아이콘
├─ scripts/
│  ├─ build_preview.py          # [메모] 이전 HTML 생성 스크립트 자리
│  └─ mysql_schema.sql          # MySQL 초기 스키마
├─ tests/
│  └─ test_auth.py              # 로그인 API 테스트
├─ .env.example                 # 서버 환경변수 예시 (복사해서 .env로 사용)
├─ requirements.txt             # 파이썬 패키지 목록
├─ .gitignore                   # Git 공유 제외 규칙
├─ main.py                      # Enzonic Deploy용 Flask 진입점
├─ run.py                       # Flask 개발 서버 실행 (python run.py)
├─ README.md                    # 실행 방법·파일 구조·작업 범위
└─ PROJECT_CONTEXT.md           # 개인 작업 지침과 맥락 (로컬 전용)
```
