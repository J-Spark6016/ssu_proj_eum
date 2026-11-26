

## 실행 방법

### Windows에서 처음 실행하기

Python 3.11 이상과 Git for Windows를 설치합니다. 프로젝트를 처음 받는다면 PowerShell에서 아래 명령을 실행합니다.

```powershell
git clone https://github.com/J-Spark6016/ssu_proj_eum.git
cd ssu_proj_eum
```

이미 저장소가 있다면 프로젝트 폴더에서 `git switch main`과 `git pull --ff-only origin main`으로 최신 코드를 받습니다.
그다음 같은 폴더에서 아래 명령을 순서대로 실행합니다. 기존 `.venv`가 있다면 첫 줄을 건너뜁니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m scripts.setup_local_mysql
.\.venv\Scripts\python.exe run.py
```

처음에는 MySQL 8.4 다운로드 시간이 걸릴 수 있습니다. 설정 명령이 각 PC에 `eum_dev`와 `.env`를 만들고,
같은 초기 스키마를 적용합니다. [로컬 홈](http://127.0.0.1:5001)에 접속해 회원가입, 로그인, 분실·습득물 등록을 확인합니다.
개발 데이터는 PC별로 저장합니다.

PC를 재시작한 뒤에는 기존 DB를 켜고 Flask를 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m scripts.setup_local_mysql --start
.\.venv\Scripts\python.exe run.py
```

macOS/Linux 또는 이미 MySQL을 사용 중인 Windows라면 [기존 MySQL 설치를 사용하는 경우](#기존-mysql-설치를-사용하는-경우)를 참고합니다.

- 화면만 시험하려면 DB 접속 정보를 비워 메모리 모드를 사용할 수 있습니다. 이때만 개발용 테스트 계정을 쓸 수 있습니다.
  테스트 계정은 `test1234` / `test1234!`, `eum2026` / `eum2026!!`이며, 서버를 재시작하면 가입 정보가 초기화됩니다.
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

로그인 후 등록하면 `POST /api/items`가 `found_items`, `item_photos`, `item_photo_assets`에 함께 저장합니다.
기존 습득물과 분실·습득 신고를 같은 테이블에 저장하고 `report_type`으로 구분합니다.
기존 습득물의 번호·좌표·보관 장소·습득 일시는 유지하며, 기존 행의 `user_id`는 NULL입니다.
새 신고는 로그인한 회원의 `user_id`를 저장합니다. 목록에서는 분실·습득 신고를 모두 검색할 수 있습니다.
내 주변 검색과 이동 경로 매칭은 같은 DB에서 좌표가 있는 습득물을 조회합니다.

- **좌표**: 등록 화면에서 상세 장소를 입력하면 브라우저가 Google 지도(Geocoding)로 좌표를 구해 `lat`/`lng`로 함께 보냅니다.
  상세 장소가 비었거나 변환에 실패하면(지도 키에 Geocoding API가 꺼져 있는 경우 등) 좌표 없이 저장되어, 목록·검색에는 나오지만 지도·경로 매칭에서는 빠집니다.
- **검색어**: `GET /api/items?keyword=검정 지갑`처럼 보내면 띄어쓰기로 나눈 단어가 모두 물품명·분류·장소에 들어 있는 물건만 돌려줍니다.
  검색 화면(`items/search.html`, `static/js/pages/search.js`)과 홈의 검색창·자주 찾는 물건이 이 API를 씁니다.
완료 화면의 `?id=`로 `GET /api/items/<id>`를 호출해 작성자의 등록 번호·물품명·사진을 확인합니다.
사진은 최대 5장, 한 장당 10MB의 JPG/PNG를 지원합니다. 사진은 긴 변 2048px로 줄이고 메타데이터(EXIF·GPS)를 지운 뒤
`item_photo_assets.image_data`(MEDIUMBLOB)에 신고와 같은 트랜잭션으로 저장합니다.
물품별 사진 주소와 순서는 `item_photos`에 두며, 여러 물품이 같은 사진 주소를 쓰면 이미지 원본 한 장을 함께 조회합니다.
기존 DB를 이 버전으로 바꿀 때는 Flask를 시작하기 전에 사진을 이관합니다.
- 로컬 MySQL에서는 `.\.venv\Scripts\python.exe -m scripts.setup_local_mysql`을 다시 실행하면 사진 테이블을 만들고 기존 사진을 이관합니다.
- 기존 MySQL을 직접 연결한 경우에는 관리 계정으로 `scripts/mysql_schema.sql`을 적용한 뒤, 앱의 DB 설정으로 `python -m scripts.migrate_item_photos`를 실행합니다. 예전 파일이 다른 폴더에 있다면 `--upload-dir`에 경로를 지정합니다.

이관은 예전 DB에 저장된 이미지 바이트와 파일을 읽어 새 사진 테이블에 복사합니다. 같은 주소의 사진은 한 번만 이관되며, 읽을 수 없는 사진이 있으면 파일 경로를 확인한 뒤 명령을 다시 실행할 수 있습니다.
같은 요청을 재시도하면 중복 등록되지 않도록 `submission_key`를 사용합니다.
공개 상세 화면에서 사진과 물품 정보를 볼 수 있습니다. 작성자는 **내 등록 목록**에서 게시글을 열어 수정하거나
반환·찾기 완료로 바꾸고 삭제할 수 있습니다. 물품 문의와 답변은 작성자와 해당 문의를 보낸 계정으로 조회합니다.

이전 `items` 구조의 DB를 이관할 때만 `.venv\Scripts\python.exe -m scripts.init_items_db --drop-empty-items`로
`found_items`에 등록용 필드를 추가하고 사진의 외래 키를 연결합니다.
이 명령은 다시 실행할 수 있으며, `items`가 비어 있을 때만 기존 `items` 테이블을 삭제합니다.
`items`에 신고가 있거나 이전 `items`에 연결된 사진이 있으면 이관이 필요하다는 오류를 반환합니다.
스키마 변경의 잠금 대기는 5초로 제한합니다. 실패하면 기존 작업이 끝난 뒤 다시 실행합니다.
새 DB는 `scripts/mysql_schema.sql`을 사용합니다.
MySQL 설정이 없으면 등록 API는 설정 오류를 반환합니다.
로컬에서는 프로젝트 루트에서 `.venv\Scripts\python.exe run.py`로 실행합니다.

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
- MySQL 접속 설정이 있으면 `found_items`에서 `report_type='found'`인 좌표가 있는 습득물을 조회합니다.
  MySQL을 설정하지 않은 상태에서는 빈 물품 목록으로 시작합니다.
- 지도는 Google Maps JavaScript API를 씁니다. 키는 `static/js/config.js`에 설정하고, Google Cloud Console에서 HTTP 리퍼러 제한을 겁니다.

## 서울시 대중교통 습득물 API

**분실·습득 목록 → 공공데이터**에서 서울시 대중교통 습득물을 검색합니다.
지도에서는 **공공데이터 함께 보기**를 켜면 현재 검색 결과에 서울시 습득물을 함께 표시합니다.

로컬 `.env` 또는 배포 서비스의 환경 변수에 다음 키를 등록하고 Flask를 다시 시작합니다.

| 환경 변수 | 발급처와 기능 |
|---|---|
| `SEOUL_OPEN_DATA_KEY` | [서울 열린데이터광장](https://data.seoul.go.kr/dataList/OA-15490/A/1/datasetView.do)의 `lostArticleInfo` 인증키 |

최대 300건 범위에서 물품명·장소·수령 업체를 검색합니다.
**지도에서 보기**를 누르면 E:UM 지도에서 선택한 물품을 엽니다. 보관 장소나 수령 업체가 교통시설 좌표 파일과 일치하면 해당 위치에 핀을 표시합니다.
좌표가 없으면 지도에서 등록된 장소명을 조회합니다. 한 곳으로 확인할 수 없으면 장소 문구만 표시합니다.

좌표 파일은 [서울시 지하철역](https://t-data.seoul.go.kr/dataprovide/trafficdataviewfile.do?data_id=36),
[국토교통부 버스정류장](https://www.data.go.kr/data/15067528/fileData.do) 중 수도권 정류장,
[전국 버스 차고지](https://www.data.go.kr/data/15155697/standard.do)의 공개 좌표를 사용합니다.
좌표를 갱신하려면 각 사이트에서 CSV를 내려받고 `python -m scripts.build_public_locations 지하철역.csv 정류장.csv 차고지.csv`를 실행합니다.

## MySQL 연결

### Windows 프로젝트 전용 DB

위의 [Windows 실행 방법](#windows에서-처음-실행하기)은 MySQL 8.4를 다운로드해 `127.0.0.1:3306`에서 실행하고, [초기 스키마](scripts/mysql_schema.sql)로
`eum_dev`에 `users`, `found_items`, `item_photos`, `item_photo_assets`, `item_inquiries`, `user_routes`를 만듭니다.
PC마다 별도의 DB 계정, 인증서, 데이터가 `instance/mysql-local/`에 저장됩니다.
기존 `.env`의 첫 설정은 `instance/mysql-local/previous.env`에 보관하며, 현재 `.env`는 로컬 DB 연결로 설정합니다.
`--start`는 현재 `.env`에 선택한 연결을 유지합니다.
이전 버전의 로컬 DB에 문의 테이블을 추가하려면 처음 설정 명령을 한 번 다시 실행합니다. 기존 MySQL 서버에서는
관리 계정으로 앱 DB를 선택한 뒤 `scripts/mysql_schema.sql`을 다시 적용합니다. 이미 존재하는 테이블은 유지됩니다.

### 기존 MySQL 설치를 사용하는 경우

이미 설치된 MySQL 8.4를 사용하거나 macOS/Linux라면, 로컬 MySQL 관리 계정으로 `eum_dev` 데이터베이스를 만든 뒤
그 데이터베이스에서 [`scripts/mysql_schema.sql`](scripts/mysql_schema.sql)을 실행합니다.
예를 들어 MySQL 클라이언트에서 `USE eum_dev;`를 실행한 다음 프로젝트 폴더를 기준으로
`SOURCE scripts/mysql_schema.sql;`을 실행하면 됩니다.
지도와 목록의 예시 데이터가 필요하면 새 로컬 DB에서 `SOURCE scripts/seed_found_items.sql;`을 한 번 실행합니다.
앱 계정에는 `eum_dev`의 조회·등록·수정·삭제 권한을 주고, `.env.example`을 복사해 만든 `.env`에
해당 계정과 TLS 인증서에 맞는 접속 주소, CA 경로, 임의의 `SECRET_KEY`를 입력합니다.
macOS/Linux에서는 아래 명령으로 의존성을 설치하고 Flask를 실행합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

### 공용 DB로 전환

공용 테스트 DB를 만들었다면 `.env`의 `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`,
`DB_SSL_CA`를 그 서버에 맞춰 바꿉니다. 이전 DB의 로그인 세션이 섞이지 않도록 환경별로 다른
`SECRET_KEY`를 쓰고 Flask를 다시 시작합니다. 이미 같은 이름의 OS 환경변수가 있으면
그 값이 `.env`보다 우선합니다. TLS 검증에 사용할 서버 이름은 인증서와 일치해야 합니다.
로컬 DB로 돌아갈 때는 Windows 설정 명령을 `--start` 없이 다시 실행하거나 해당 값을 직접 되돌립니다.

팀원끼리는 초기 스키마와 이후 변경 SQL을 Git으로 공유합니다. 로컬에 등록한 테스트 행은 각 PC에 따로 저장됩니다.
공용 DB의 스키마 변경은 팀에서 정한 담당자가 한 번 적용합니다.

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
│  │  └─ mysql_user_repository.py # MySQL 사용자 저장소
│  ├─ services/
│  │  ├─ __init__.py              # 서비스 패키지 설명
│  │  └─ auth_service.py          # 로그인·비밀번호 확인 로직
│  ├─ templates/                  # Flask에서 제공하는 독립 HTML 화면
│  │  ├─ base.html                # [메모] 이전 공통 레이아웃 자리
│  │  ├─ placeholder.html         # [메모] 준비 중 화면 작성 안내
│  │  ├─ components/
│  │  │  ├─ header.html           # [메모] 이전 공통 헤더 자리
│  │  │  └─ footer.html           # [메모] 이전 공통 푸터 자리
│  │  ├─ home/
│  │  │  └─ index.html            # 홈 검색 및 이동 경로
│  │  ├─ auth/
│  │  │  ├─ login.html            # 로그인 화면 (로그인 API 연동)
│  │  │  ├─ signup.html           # 회원가입 화면 (중복 확인·가입 API 연동)
│  │  │  ├─ find-id.html          # 아이디 찾기 준비 화면
│  │  │  └─ reset-password.html   # 비밀번호 재설정 준비 화면
│  │  ├─ map/
│  │  │  └─ index.html            # 지도에서 습득물 찾기
│  │  ├─ items/
│  │  │  ├─ list.html             # 전체·내 분실물 목록
│  │  │  ├─ search.html           # 키워드 검색 결과
│  │  │  ├─ detail.html           # 물품 상세 및 문의·등록 관리
│  │  │  ├─ register.html         # 습득물 등록 화면
│  │  │  └─ register-complete.html # 습득물 등록 완료 화면
│  │  ├─ journey/
│  │  │  └─ index.html            # 이동 동선 탐색 진입 화면
│  │  └─ info/
│  │     ├─ guide.html            # 이용 안내
│  │     ├─ terms.html            # 이용약관
│  │     └─ privacy.html          # 개인정보처리방침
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
