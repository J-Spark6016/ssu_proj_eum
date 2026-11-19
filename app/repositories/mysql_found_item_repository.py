"""MySQL의 found_items 테이블에서 습득물을 읽습니다."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, time, timedelta

import mysql.connector
from mysql.connector.errors import ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError

from .found_item_repository import KST, FoundItem, FoundItemRepository, ItemFilters
from .user_repository import UserRepositoryTimeoutError

_SELECT = (
    "SELECT id, title, category, status, place_name, lat, lng, found_at, province, district FROM found_items"
)


def _to_item(row: dict) -> FoundItem:
    return FoundItem(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        status=row["status"],
        place_name=row["place_name"],
        lat=float(row["lat"]),
        lng=float(row["lng"]),
        # DB의 DATETIME에는 시간대가 없으므로 KST로 해석합니다.
        found_at=row["found_at"].replace(tzinfo=KST),
        province=row["province"],
        district=row["district"],
    )


class MySQLFoundItemRepository(FoundItemRepository):
    def __init__(self, settings: dict) -> None:
        # MySQLUserRepository.settings와 같은 접속 설정(TLS 포함)을 그대로 씁니다.
        self._settings = settings

    @contextmanager
    def _connection(self):
        try:
            with mysql.connector.connect(**self._settings) as connection:
                yield connection
        except (ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError) as error:
            raise UserRepositoryTimeoutError() from error

    def _query(self, sql: str, params: tuple) -> list[dict]:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        rows = self._query(
            f"{_SELECT} WHERE lat BETWEEN %s AND %s AND lng BETWEEN %s AND %s",
            (min_lat, max_lat, min_lng, max_lng),
        )
        return [_to_item(row) for row in rows]

    def search(self, filters: ItemFilters) -> list[FoundItem]:
        # 조건 문장은 고정된 문자열만 쓰고, 사용자가 보낸 값은 모두 %s 자리표시자로 넘깁니다.
        where, params = [], []
        for column, value in (("province", filters.province), ("district", filters.district),
                              ("category", filters.category)):
            if value:
                where.append(f"{column} = %s")
                params.append(value)
        if filters.start:
            where.append("found_at >= %s")
            params.append(datetime.combine(filters.start, time.min))
        if filters.end:
            where.append("found_at < %s")  # 종료일 하루 전체를 포함
            params.append(datetime.combine(filters.end + timedelta(days=1), time.min))
        sql = _SELECT
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY found_at DESC, id DESC LIMIT %s"
        params.append(filters.limit)
        return [_to_item(row) for row in self._query(sql, tuple(params))]

    def regions(self) -> list[tuple[str, str]]:
        rows = self._query(
            "SELECT DISTINCT province, district FROM found_items WHERE province <> '' ORDER BY province, district", ()
        )
        return [(row["province"], row["district"]) for row in rows]
