"""Flask 앱 생성과 설정.

화면(HTML)은 기존 Live Server 구조의 상대 경로(../../static/...)를 그대로 쓰도록
프로젝트 폴더 구조와 같은 URL(/app/templates/..., /app/static/...)로 내려줍니다.
API는 /api/... 아래에 둡니다. 화면과 API가 같은 주소에서 나오므로 로그인 쿠키가 그대로 동작합니다.
"""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, abort, redirect, send_from_directory

from .repositories.user_repository import MemoryUserRepository
from .services.auth_service import AuthService

APP_DIR = Path(__file__).resolve().parent
# 브라우저에 공개할 폴더. 이 밖의 파일(.py, .env 등)은 내려주지 않습니다.
PUBLIC_DIRS = ("templates", "static")


def _load_dotenv(path: Path) -> None:
    """.env 파일이 있으면 읽어 환경변수로 등록합니다. (추가 패키지 없이 간단히 처리)"""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def create_app(config: dict | None = None) -> Flask:
    _load_dotenv(APP_DIR.parent / ".env")

    app = Flask(__name__, static_folder=None)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-secret-key"),
        SEED_TEST_USERS=os.environ.get("SEED_TEST_USERS", "1") == "1",
        SESSION_COOKIE_HTTPONLY=True,   # JS에서 세션 쿠키를 읽지 못하게
        SESSION_COOKIE_SAMESITE="Lax",  # 다른 사이트에서 보낸 요청에는 쿠키를 붙이지 않게
        JSON_AS_ASCII=False,
    )
    if config:
        app.config.update(config)

    # ── 저장소 선택 ─────────────────────────────────────────────
    # TODO(DB): DB를 붙이면 이 한 줄만 DB 저장소로 바꿉니다.
    #   예) user_repository = SqlUserRepository(app.config["DATABASE_URL"])
    user_repository = MemoryUserRepository()
    if app.config["SEED_TEST_USERS"]:
        user_repository.seed_test_users()

    app.extensions["auth_service"] = AuthService(user_repository)

    from .routes.auth import bp as auth_bp
    app.register_blueprint(auth_bp)

    @app.get("/")
    def index():
        return redirect("/app/templates/home/index.html")

    @app.get("/app/<path:filename>")
    def public_file(filename: str):
        if filename.split("/", 1)[0] not in PUBLIC_DIRS:
            abort(404)
        return send_from_directory(APP_DIR, filename)

    return app
