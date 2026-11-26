"""Flask 앱 생성과 설정.

화면(HTML)은 기존 Live Server 구조의 상대 경로(../../static/...)를 그대로 쓰도록
프로젝트 폴더 구조와 같은 URL(/app/templates/..., /app/static/...)로 내려줍니다.
API는 /api/... 아래에 둡니다. 화면과 API가 같은 주소에서 나오므로 로그인 쿠키가 그대로 동작합니다.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlencode

from flask import Flask, abort, redirect, request, send_from_directory

from .repositories.found_item_repository import MemoryFoundItemRepository, SAMPLE_ITEMS
from .repositories.route_repository import MemoryRouteRepository
from .repositories.user_repository import MemoryUserRepository
from .services.auth_service import AuthService
from .services.public_items import PublicItemService
from .services.route_service import RouteService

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
    return configure_app(Flask(__name__, static_folder=None), config)


def configure_app(app: Flask, config: dict | None = None) -> Flask:
    _load_dotenv(APP_DIR.parent / ".env")

    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-secret-key"),
        SEED_TEST_USERS=os.environ.get("SEED_TEST_USERS", "1") == "1",
        # 테스트가 명시적으로 요청할 때만 이동 경로 매칭용 샘플을 사용합니다.
        SEED_SAMPLE_ITEMS=False,
        MAX_CONTENT_LENGTH=52 * 1024 * 1024,  # 사진 5장(각 10MB)과 폼 데이터
        ITEM_UPLOAD_DIR=os.environ.get("ITEM_UPLOAD_DIR") or str(APP_DIR.parent / "instance" / "item-photos"),
        DB_HOST=os.environ.get("DB_HOST", ""),
        DB_PORT=os.environ.get("DB_PORT", "3306"),
        DB_CONNECT_TIMEOUT=os.environ.get("DB_CONNECT_TIMEOUT", "25"),
        DB_NAME=os.environ.get("DB_NAME", ""),
        DB_USER=os.environ.get("DB_USER", ""),
        DB_PASSWORD=os.environ.get("DB_PASSWORD", ""),
        DB_SSL_CA=os.environ.get("DB_SSL_CA", ""),
        SEOUL_OPEN_DATA_KEY=os.environ.get("SEOUL_OPEN_DATA_KEY", ""),
        SESSION_COOKIE_HTTPONLY=True,   # JS에서 세션 쿠키를 읽지 못하게
        SESSION_COOKIE_SAMESITE="Lax",  # 다른 사이트에서 보낸 요청에는 쿠키를 붙이지 않게
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        JSON_AS_ASCII=False,
    )
    if config:
        app.config.update(config)
    app.config["ITEM_UPLOAD_DIR"] = str(Path(app.config["ITEM_UPLOAD_DIR"]).expanduser().resolve())

    db_fields = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    if any(app.config[field] for field in db_fields):
        missing = [field for field in db_fields if not app.config[field]]
        if missing:
            raise ValueError(f"MySQL 설정에 필요한 환경변수가 비어 있습니다. {', '.join(missing)}")
        if not app.secret_key or app.secret_key in ("change-me", "dev-only-secret-key"):
            raise ValueError("MySQL 사용 시 SECRET_KEY에 임의 문자열을 설정해야 합니다.")

        from .repositories.mysql_user_repository import MySQLUserRepository

        user_repository = MySQLUserRepository(
            host=app.config["DB_HOST"],
            port=int(app.config["DB_PORT"]),
            database=app.config["DB_NAME"],
            user=app.config["DB_USER"],
            password=app.config["DB_PASSWORD"],
            connection_timeout=int(app.config["DB_CONNECT_TIMEOUT"]),
            ssl_ca=app.config["DB_SSL_CA"] or None,
        )

        from .repositories.mysql_item_repository import MySQLItemRepository
        from .repositories.mysql_route_repository import MySQLRouteRepository

        route_repository = MySQLRouteRepository(user_repository.settings)
        item_repository = MySQLItemRepository(user_repository.settings)
        found_item_repository = item_repository
    else:
        user_repository = MemoryUserRepository()
        route_repository = MemoryRouteRepository()
        item_repository = None
        if app.config["SEED_TEST_USERS"]:
            user_repository.seed_test_users()
        found_item_repository = MemoryFoundItemRepository(
            SAMPLE_ITEMS if app.config["SEED_SAMPLE_ITEMS"] else []
        )

    app.extensions["auth_service"] = AuthService(user_repository)
    app.extensions["route_service"] = RouteService(route_repository)
    app.extensions["found_item_repository"] = found_item_repository

    from .services.item_service import ItemService

    app.extensions["item_service"] = ItemService(item_repository, Path(app.config["ITEM_UPLOAD_DIR"]))
    app.extensions["public_item_service"] = PublicItemService(app.config["SEOUL_OPEN_DATA_KEY"])

    from .routes.auth import bp as auth_bp
    from .routes.items import bp as items_bp
    from .routes.journey import bp as journey_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(journey_bp)

    @app.get("/")
    def index():
        return redirect("/app/templates/home/index.html")

    @app.get("/app/templates/items/search-empty.html")
    def search_results():
        query = urlencode(list(request.args.items(multi=True)))
        return redirect("/app/templates/items/search.html" + (f"?{query}" if query else ""))

    @app.get("/app/<directory>/<path:filename>")
    def public_file(directory: str, filename: str):
        if directory not in PUBLIC_DIRS:
            abort(404)
        return send_from_directory(APP_DIR / directory, filename)

    return app
