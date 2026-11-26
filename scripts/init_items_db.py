"""기존 found_items를 등록·조회 기능과 호환되는 구조로 확장합니다."""
import argparse
from pathlib import Path
import re

import mysql.connector

from app import create_app


def initialize_items(settings, *, drop_empty_items=False):
    schema = Path(__file__).with_name("mysql_schema.sql").read_text(encoding="utf-8")
    statements = re.findall(
        r"^CREATE TABLE IF NOT EXISTS (?:found_items|item_photos) \(.*?\) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;",
        schema, re.MULTILINE | re.DOTALL,
    )
    if len(statements) != 2:
        raise ValueError("found_items와 item_photos의 생성 SQL을 확인해 주세요.")
    # 신규 DB와 기존 DB가 같은 열 정의를 사용하도록 스키마 파일에서 읽습니다.
    definitions = dict(re.findall(r"^    ([a-z_]+) ([^\n]+)", statements[0], re.MULTILINE))
    definitions = {name: definition.rstrip(",") for name, definition in definitions.items()}
    # 스키마 재구성은 일반 조회보다 오래 걸릴 수 있습니다. 웹 요청의 짧은 제한과 분리합니다.
    schema_settings = {**settings, "read_timeout": 300}
    with mysql.connector.connect(**schema_settings) as connection, connection.cursor(dictionary=True) as cursor:
        # 다른 사용자의 작업 때문에 DDL이 오래 대기하지 않도록 제한합니다.
        cursor.execute("SET SESSION lock_wait_timeout = 5")
        cursor.execute("SELECT GET_LOCK('eum_found_items_schema', 5) AS acquired")
        if cursor.fetchone()["acquired"] != 1:
            raise ValueError("다른 스키마 변경이 진행 중입니다. 완료 후 다시 실행해 주세요.")
        # 연결이 닫힐 때 잠금도 해제됩니다. 접속 오류 뒤 추가 쿼리로 원래 오류를 가리지 않습니다.
        _initialize(cursor, statements, definitions, drop_empty_items)


def _initialize(cursor, statements, definitions, drop_empty_items):
    cursor.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")
    tables = {row["TABLE_NAME"] for row in cursor.fetchall()}
    if "items" in tables:
        cursor.execute("SELECT COUNT(*) AS n FROM items")
        if cursor.fetchone()["n"]:
            raise ValueError("items에 데이터가 있어 자동 삭제하지 않았습니다. 먼저 기존 신고를 이관해 주세요.")

    for statement in statements:
        cursor.execute(statement)
    cursor.execute(
        "SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'found_items'"
    )
    columns = {row["COLUMN_NAME"]: row for row in cursor.fetchall()}
    changes = [f"ADD COLUMN {name} {definition}" for name, definition in definitions.items() if name not in columns]
    # 기존 필드 이름과 값을 유지하면서 등록 폼의 길이 및 미지정 좌표를 지원합니다.
    for name, expected_type, nullable in (
        ("category", "varchar(30)", "NO"), ("province", "varchar(30)", "NO"),
        ("district", "varchar(50)", "NO"), ("place_name", "varchar(255)", "NO"),
        ("lat", "decimal(10,7)", "YES"), ("lng", "decimal(10,7)", "YES"),
    ):
        column = columns.get(name)
        if column and (column["COLUMN_TYPE"].lower() != expected_type or column["IS_NULLABLE"] != nullable):
            changes.append(f"MODIFY COLUMN {name} {definitions[name]}")

    cursor.execute(
        "SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'found_items'"
    )
    indexes = {row["INDEX_NAME"] for row in cursor.fetchall()}
    for kind, name, fields in re.findall(r"^    (UNIQUE KEY|INDEX) (\w+) (\([^\n]+\)),?$", statements[0], re.MULTILINE):
        if name not in indexes:
            changes.append(f"ADD {kind} {name} {fields}")

    cursor.execute(
        "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'found_items'"
    )
    constraints = {row["CONSTRAINT_NAME"] for row in cursor.fetchall()}
    for name, definition in (
        ("fk_found_items_user", "FOREIGN KEY (user_id) REFERENCES users (id)"),
        ("chk_found_items_coordinates", "CHECK ((lat IS NULL AND lng IS NULL) OR "
         "(lat IS NOT NULL AND lng IS NOT NULL AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180))"),
        ("chk_found_items_occurred_time", "CHECK (occurred_time IS NULL OR occurred_time BETWEEN '00:00:00' AND '23:59:59')"),
    ):
        if name not in constraints:
            changes.append(f"ADD CONSTRAINT {name} {definition}")
    if changes:
        cursor.execute("ALTER TABLE found_items " + ", ".join(changes))

    cursor.execute(
        "SELECT CONSTRAINT_NAME, REFERENCED_TABLE_NAME FROM information_schema.KEY_COLUMN_USAGE "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos' "
        "AND COLUMN_NAME = 'item_id' AND REFERENCED_TABLE_NAME IS NOT NULL"
    )
    foreign_keys = cursor.fetchall()
    legacy_keys = [row for row in foreign_keys if row["REFERENCED_TABLE_NAME"] == "items"]
    if legacy_keys:
        cursor.execute("SELECT COUNT(*) AS n FROM item_photos")
        if cursor.fetchone()["n"]:
            raise ValueError("item_photos에 기존 사진이 있어 연결을 바꾸지 않았습니다. 사진 이관을 먼저 확인해 주세요.")
    photo_changes = []
    # 사진을 DB에 저장하는 칸(content_type, image_data)과 사진 주소 조회용 인덱스
    cursor.execute(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos'"
    )
    photo_columns = {row["COLUMN_NAME"] for row in cursor.fetchall()}
    if "content_type" not in photo_columns:
        photo_changes.append("ADD COLUMN content_type VARCHAR(20) NULL AFTER sort_order")
    if "image_data" not in photo_columns:
        photo_changes.append("ADD COLUMN image_data MEDIUMBLOB NULL AFTER content_type")
    cursor.execute(
        "SELECT DISTINCT INDEX_NAME FROM information_schema.STATISTICS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'item_photos'"
    )
    if "idx_item_photos_url" not in {row["INDEX_NAME"] for row in cursor.fetchall()}:
        photo_changes.append("ADD INDEX idx_item_photos_url (image_url(64))")
    for row in legacy_keys:
        name = row["CONSTRAINT_NAME"].replace("`", "``")
        photo_changes.append(f"DROP FOREIGN KEY `{name}`")
    if not any(row["REFERENCED_TABLE_NAME"] == "found_items" for row in foreign_keys):
        photo_changes.append(
            "ADD CONSTRAINT fk_item_photos_found_item FOREIGN KEY (item_id) REFERENCES found_items (id) ON DELETE CASCADE"
        )
    if photo_changes:
        cursor.execute("ALTER TABLE item_photos " + ", ".join(photo_changes))

    if drop_empty_items and "items" in tables:
        cursor.execute("SELECT COUNT(*) AS n FROM items")
        if cursor.fetchone()["n"]:
            raise ValueError("items에 새 데이터가 추가되어 삭제를 중단했습니다.")
        cursor.execute("DROP TABLE items")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drop-empty-items", action="store_true", help="비어 있는 기존 items 테이블을 삭제합니다")
    args = parser.parse_args()
    app = create_app()
    repository = app.extensions["item_service"].repository
    if repository is None:
        raise SystemExit(".env의 MySQL 접속 정보를 설정해 주세요.")
    try:
        initialize_items(repository._settings, drop_empty_items=args.drop_empty_items)
    except (mysql.connector.Error, ValueError) as error:
        if isinstance(error, ValueError):
            raise SystemExit(str(error)) from None
        raise SystemExit(f"DB 스키마 준비 실패 ({type(error).__name__}, {error.errno}). 연결 상태를 확인해 주세요.") from None
    print("found_items 통합과 item_photos 연결(사진 DB 저장 칸 포함) 준비 완료")


if __name__ == "__main__":
    main()
