"""MySQL의 item_photos 테이블에서 사진을 읽고, 물건 등록 시 같은 트랜잭션 안에서 사진을 넣습니다."""
from __future__ import annotations

from contextlib import contextmanager

import mysql.connector
from mysql.connector.errors import ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError

from .item_photo_repository import ItemPhotoRepository, Photo
from .user_repository import UserRepositoryTimeoutError


@contextmanager
def mysql_connection(settings: dict):
    """접속 시간 초과를 UserRepositoryTimeoutError로 바꿔 주는 공통 접속 도우미."""
    try:
        with mysql.connector.connect(**settings) as connection:
            yield connection
    except (ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError) as error:
        raise UserRepositoryTimeoutError() from error


def insert_photos(cursor, item_type: str, item_id: int, photos: list[Photo]) -> None:
    """물건 INSERT와 같은 커서(=같은 트랜잭션)에서 호출합니다. commit은 호출한 쪽이 합니다."""
    for position, photo in enumerate(photos):
        cursor.execute(
            "INSERT INTO item_photos (item_type, item_id, position, content_type, data) VALUES (%s, %s, %s, %s, %s)",
            (item_type, item_id, position, photo.content_type, photo.data),
        )


# 목록 조회 시 대표 사진(순서가 가장 앞선 사진)의 id를 함께 가져오는 하위 쿼리
def first_photo_sql(item_type: str, table: str) -> str:
    assert item_type in ("found", "lost") and table in ("found_items", "lost_items")
    return (
        f"(SELECT p.id FROM item_photos p WHERE p.item_type = '{item_type}' AND p.item_id = {table}.id "
        "ORDER BY p.position LIMIT 1) AS photo_id"
    )


class MySQLItemPhotoRepository(ItemPhotoRepository):
    def __init__(self, settings: dict) -> None:
        self._settings = settings

    def get(self, photo_id: int) -> Photo | None:
        with mysql_connection(self._settings) as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT content_type, data FROM item_photos WHERE id = %s", (photo_id,))
            row = cursor.fetchone()
            return Photo(row["content_type"], bytes(row["data"])) if row else None
