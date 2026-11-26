"""기존 MySQL 사진과 로컬 사진을 URL마다 한 건씩 사진 저장 테이블로 이관합니다."""
import argparse
from io import BytesIO
import os
from pathlib import Path

import mysql.connector
from PIL import Image

from app import APP_DIR, _load_dotenv, create_app
from app.services.item_service import CONTENT_TYPES, PHOTO_NAME_PATTERN


PHOTO_URL_PREFIX = "/api/items/photos/"
MAX_IMAGE_BYTES = (1 << 24) - 1  # MySQL MEDIUMBLOB


def legacy_photo_directory():
    root = APP_DIR.parent
    _load_dotenv(root / ".env")
    return Path(os.environ.get("ITEM_UPLOAD_DIR") or root / "instance" / "item-photos").expanduser().resolve()


def _legacy_blob(cursor, url):
    cursor.execute(
        "SELECT MIN(id) AS id, COUNT(DISTINCT SHA2(image_data, 256)) AS variants "
        "FROM item_photos WHERE image_url = %s AND image_data IS NOT NULL",
        (url,),
    )
    source = cursor.fetchone()
    if source["variants"] > 1:
        raise ValueError("같은 URL에 서로 다른 DB 사진이 저장돼 있어 이관을 중단했습니다.")
    if source["id"] is None:
        return None
    cursor.execute("SELECT image_data FROM item_photos WHERE id = %s", (source["id"],))
    return bytes(cursor.fetchone()["image_data"])


def _photo_bytes(cursor, url, directory, has_legacy_blobs):
    filename = url.removeprefix(PHOTO_URL_PREFIX)
    if filename == url or not PHOTO_NAME_PATTERN.fullmatch(filename):
        raise ValueError("지원하지 않는 기존 사진 주소가 있어 이관을 중단했습니다.")
    extension = filename.rsplit(".", 1)[1]
    expected_type = CONTENT_TYPES[extension]
    payload = _legacy_blob(cursor, url) if has_legacy_blobs else None
    try:
        if payload is None:
            with (directory / filename).open("rb") as source:
                payload = source.read(MAX_IMAGE_BYTES + 1)
        if not 0 < len(payload) <= MAX_IMAGE_BYTES:
            raise ValueError("Invalid photo size")
        with Image.open(BytesIO(payload)) as photo:
            if Image.MIME.get(photo.format) != expected_type:
                raise ValueError("Invalid photo type")
            photo.verify()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError(f"기존 사진을 읽을 수 없습니다. {filename}") from None
    return expected_type, payload


def migrate_item_photos(settings, directory):
    settings = {**settings, "autocommit": False, "read_timeout": 300, "write_timeout": 300}
    with mysql.connector.connect(**settings) as connection, connection.cursor(dictionary=True) as cursor:
        cursor.execute("SELECT GET_LOCK('eum_item_photo_assets', 5) AS acquired")
        if cursor.fetchone()["acquired"] != 1:
            raise ValueError("다른 사진 이관 작업이 진행 중입니다.")
        cursor.execute(
            "SELECT COUNT(*) AS count FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos' AND COLUMN_NAME = 'image_data'"
        )
        has_legacy_blobs = bool(cursor.fetchone()["count"])
        cursor.execute(
            "SELECT DISTINCT p.image_url FROM item_photos AS p "
            "LEFT JOIN item_photo_assets AS a ON a.image_url = p.image_url WHERE a.image_url IS NULL"
        )
        urls = [row["image_url"] for row in cursor.fetchall()]
        for url in urls:
            mime, data = _photo_bytes(cursor, url, directory, has_legacy_blobs)
            cursor.execute(
                "INSERT INTO item_photo_assets (image_url, content_type, image_data) VALUES (%s, %s, %s)",
                (url, mime, data),
            )
        connection.commit()
    return len(urls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload-dir", type=Path, help="이전에 사진 파일을 저장한 경로")
    args = parser.parse_args()
    app = create_app()
    repository = app.extensions["item_service"].repository
    if repository is None:
        raise SystemExit(".env의 MySQL 접속 정보를 설정해 주세요.")
    directory = args.upload_dir.expanduser().resolve() if args.upload_dir else legacy_photo_directory()
    try:
        count = migrate_item_photos(repository._settings, directory)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    except mysql.connector.Error as error:
        raise SystemExit(f"사진 이관 실패 ({error.errno}). 사진 테이블과 MySQL 접속 설정을 확인해 주세요.") from None
    print(f"MySQL 사진 이관 완료 ({count}장)")


if __name__ == "__main__":
    main()
