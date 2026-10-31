

## 편집할 파일
## 현재 파일·폴더 구조

`[메모]`는 용도 설명만 남긴 미사용 파일입니다.

```text
ssu_proj_eum/
├─ app/
│  ├─ __init__.py                 # [메모] Flask 앱 생성·설정 자리
│  ├─ routes/                     # [메모] 서버 URL 연결 자리
│  │  ├─ __init__.py              # 라우트 패키지 설명
│  │  ├─ home.py                  # 홈 라우트 설명
│  │  ├─ items.py                 # 목록·지도·등록 라우트 설명
│  │  ├─ journey.py               # 이동 동선 라우트 설명
│  │  └─ pages.py                 # 계정·안내 라우트 설명
│  ├─ services/
│  │  └─ __init__.py              # [메모] API 통합·추천 처리 자리
│  ├─ templates/                  # Live Server로 여는 독립 HTML 화면
│  │  ├─ base.html                # [메모] 이전 공통 레이아웃 자리
│  │  ├─ placeholder.html         # [메모] 준비 중 화면 작성 안내
│  │  ├─ components/
│  │  │  ├─ header.html           # [메모] 이전 공통 헤더 자리
│  │  │  └─ footer.html           # [메모] 이전 공통 푸터 자리
│  │  ├─ home/
│  │  │  └─ index.html            # 01 홈 화면 (본문 준비 중)
│  │  ├─ auth/
│  │  │  ├─ login.html            # 로그인 화면 (인증 기능 없음)
│  │  │  ├─ signup.html           # 회원가입 화면 (입력 검증 UI, 계정 생성 없음)
│  │  │  ├─ find-id.html          # 아이디 찾기 준비 중 화면
│  │  │  └─ reset-password.html   # 비밀번호 재설정 준비 중 화면
│  │  ├─ map/
│  │  │  └─ index.html            # 지도에서 찾기 준비 중 화면
│  │  ├─ items/
│  │  │  ├─ list.html             # 분실물 목록 준비 중 화면
│  │  │  └─ register.html         # 분실·습득 등록 준비 중 화면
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
│     │  │  └─ .gitkeep          # 공통 UI 스크립트 폴더 유지
│     │  └─ pages/
│     │     ├─ .gitkeep          # 페이지 스크립트 폴더 유지
│     │     ├─ login.js          # 비밀번호 표시·미리보기 안내
│     │     └─ signup.js         # 입력 조건·비밀번호 일치 UI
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
│  └─ build_preview.py          # [메모] 이전 HTML 생성 스크립트 자리
├─ tests/
│  └─ .gitkeep                  # 테스트 폴더 유지 (현재 테스트 없음)
├─ .env.example                 # [메모] 서버 환경변수 예시 자리
├─ .gitignore                   # Git 공유 제외 규칙
├─ index.html                   # 실제 홈 HTML로 이동하는 진입점
├─ run.py                       # [메모] 이전 Flask 실행 파일 자리
├─ README.md                    # 실행 방법·파일 구조·작업 범위
└─ PROJECT_CONTEXT.md           # 개인 작업 지침과 맥락 (로컬 전용)
```
