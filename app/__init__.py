"""Flask 앱 생성과 설정.

화면(HTML)은 기존 Live Server 구조의 상대 경로(../../static/...)를 그대로 쓰도록
프로젝트 폴더 구조와 같은 URL(/app/templates/..., /app/static/...)로 내려줍니다.
API는 /api/... 아래에 둡니다. 화면과 API가 같은 주소에서 나오므로 로그인 쿠키가 그대로 동작합니다.
"""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, abort, redirect, send_from_directory

from .repositories.found_item_repository import MemoryFoundItemRepository, SAMPLE_ITEMS
from .repositories.item_photo_repository import MemoryItemPhotoRepository
from .repositories.lost_item_repository import MemoryLostItemRepository
from .repositories.route_repository import MemoryRouteRepository
from .repositories.user_repository import MemoryUserRepository
from .services.auth_service import AuthService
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


_PUBLIC_ITEM_MODULES = ("app.repositories.public_item_repository", "app.services.public_items")


def _setup_public_items(app: Flask, user_repository) -> None:
    """공공데이터(서울 열린데이터·경찰청 유실물) 습득물 기능을 연결합니다.

    임시 안전장치: 해당 모듈 파일이 아직 저장소에 올라오지 않은 경우에도 서버가 켜지도록,
    그 모듈이 없을 때만 경고를 남기고 건너뜁니다. 파일이 올라오면 그대로 동작합니다.
    """
    try:
        from .repositories.public_item_repository import PublicItemRepository
        from .services.public_items.service import PublicItemService
        from .services.public_items.commands import register_commands
    except ModuleNotFoundError as error:
        if not (error.name or "").startswith(_PUBLIC_ITEM_MODULES):
            raise  # 다른 패키지가 없는 경우는 숨기지 않습니다.
        app.logger.warning("공공데이터 습득물 모듈이 없어 해당 기능 없이 실행합니다. (%s)", error.name)
        return
    public_repository = PublicItemRepository(
        app.config['PUBLIC_ITEMS_SQLITE_PATH'], user_repository.settings if app.config['DB_HOST'] else None)
    app.extensions['public_item_service'] = PublicItemService(public_repository, app.config)
    register_commands(app)


def create_app(config: dict | None = None) -> Flask:
    return configure_app(Flask(__name__, static_folder=None), config)


def configure_app(app: Flask, config: dict | None = None) -> Flask:
    _load_dotenv(APP_DIR.parent / ".env")

    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-secret-key"),
        SEED_TEST_USERS=os.environ.get("SEED_TEST_USERS", "1") == "1",
        # 습득물 DB 구성이 정해지기 전까지 쓰는 가짜 습득물 (이동 경로 주변 매칭 확인용)
        SEED_SAMPLE_ITEMS=os.environ.get("SEED_SAMPLE_ITEMS", "1") == "1",
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        DB_HOST=os.environ.get("DB_HOST", ""),
        DB_PORT=os.environ.get("DB_PORT", "3306"),
        DB_CONNECT_TIMEOUT=os.environ.get("DB_CONNECT_TIMEOUT", "25"),
        DB_NAME=os.environ.get("DB_NAME", ""),
        DB_USER=os.environ.get("DB_USER", ""),
        DB_PASSWORD=os.environ.get("DB_PASSWORD", ""),
        DB_SSL_CA=os.environ.get("DB_SSL_CA", ""),
        SEOUL_OPEN_DATA_API_KEY=os.environ.get("SEOUL_OPEN_DATA_API_KEY", ""),
        POLICE_LOST_API_KEY=os.environ.get("POLICE_LOST_API_KEY", ""),
        PUBLIC_ITEMS_SQLITE_PATH=os.environ.get("PUBLIC_ITEMS_SQLITE_PATH", str(APP_DIR.parent / 'instance' / 'public-items.sqlite3')),
        PUBLIC_ITEMS_TIMEOUT=int(os.environ.get("PUBLIC_ITEMS_TIMEOUT", "15")),
        PUBLIC_ITEMS_SEOUL_DAILY_BUDGET=int(os.environ.get("PUBLIC_ITEMS_SEOUL_DAILY_BUDGET", "5000")),
        PUBLIC_ITEMS_POLICE_DAILY_BUDGET=int(os.environ.get("PUBLIC_ITEMS_POLICE_DAILY_BUDGET", "10000")),
        SESSION_COOKIE_HTTPONLY=True,   # JS에서 세션 쿠키를 읽지 못하게
        SESSION_COOKIE_SAMESITE="Lax",  # 다른 사이트에서 보낸 요청에는 쿠키를 붙이지 않게
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        JSON_AS_ASCII=False,
    )
    if config:
        app.config.update(config)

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

        from .repositories.mysql_route_repository import MySQLRouteRepository

        route_repository = MySQLRouteRepository(user_repository.settings)

        from .repositories.mysql_found_item_repository import MySQLFoundItemRepository

        found_item_repository = MySQLFoundItemRepository(user_repository.settings)

        from .repositories.mysql_item_photo_repository import MySQLItemPhotoRepository
        from .repositories.mysql_lost_item_repository import MySQLLostItemRepository

        lost_item_repository = MySQLLostItemRepository(user_repository.settings)
        item_photo_repository = MySQLItemPhotoRepository(user_repository.settings)
    else:
        user_repository = MemoryUserRepository()
        route_repository = MemoryRouteRepository()
        if app.config["SEED_TEST_USERS"]:
            user_repository.seed_test_users()
        # 메모리 저장소의 사진은 습득물·분실물이 한 곳(item_photo_repository)에 함께 둡니다.
        item_photo_repository = MemoryItemPhotoRepository()
        found_item_repository = MemoryFoundItemRepository(
            SAMPLE_ITEMS if app.config["SEED_SAMPLE_ITEMS"] else [], item_photo_repository
        )
        lost_item_repository = MemoryLostItemRepository(item_photo_repository)

    app.extensions["auth_service"] = AuthService(user_repository)
    app.extensions["route_service"] = RouteService(route_repository)
    app.extensions["found_item_repository"] = found_item_repository
    app.extensions["lost_item_repository"] = lost_item_repository
    app.extensions["item_photo_repository"] = item_photo_repository

    _setup_public_items(app, user_repository)

    from .routes.auth import bp as auth_bp
    from .routes.items import bp as items_bp
    from .routes.journey import bp as journey_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(journey_bp)

    @app.get("/")
    def index():
        return redirect("/app/templates/home/index.html")

    @app.get("/app/<directory>/<path:filename>")
    def public_file(directory: str, filename: str):
        if directory not in PUBLIC_DIRS:
            abort(404)
        return send_from_directory(APP_DIR / directory, filename)

    return app
