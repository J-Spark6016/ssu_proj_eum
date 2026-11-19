"""MySQL의 found_items 테이블에 습득물을 저장하고 읽습니다. (사진은 item_photos)"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, time, timedelta

from .found_item_repository import KST, FoundItem, FoundItemRepository, ItemFilters, NewFoundItem
from .item_photo_repository import Photo
from .mysql_item_photo_repository import first_photo_sql, insert_photos, mysql_connection

# 연락처 컬럼(contact_*)은 공개 API로 내보내지 않으므로 여기서 읽지 않습니다.
_SELECT = (
    "SELECT id, title, category, status, place_name, lat, lng, found_at, province, district, "
    f"has_time, found_place, description, {first_photo_sql('found', 'found_items')} FROM found_items"
)


def _to_item(row: dict) -> FoundItem:
    return FoundItem(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        status=row["status"],
        place_name=row["place_name"],
        lat=float(row["lat"]) if row["lat"] is not None else None,
        lng=float(row["lng"]) if row["lng"] is not None else None,
        # DB의 DATETIME에는 시간대가 없으므로 KST로 해석합니다.
        found_at=row["found_at"].replace(tzinfo=KST),
        province=row["province"],
        district=row["district"],
        has_time=bool(row["has_time"]),
        found_place=row["found_place"],
        description=row["description"] or "",
        photo_id=row["photo_id"],
    )


class MySQLFoundItemRepository(FoundItemRepository):
    def __init__(self, settings: dict) -> None:
        # MySQLUserRepository.settings와 같은 접속 설정(TLS 포함)을 그대로 씁니다.
        self._settings = settings

    @contextmanager
    def _connection(self):
        with mysql_connection(self._settings) as connection:
            yield connection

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
        for word in filters.words:
            # LIKE의 특수문자(%, _)를 일반 글자로 검색하도록 ! 로 이스케이프합니다.
            pattern = "%" + word.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            where.append("(title LIKE %s ESCAPE '!' OR category LIKE %s ESCAPE '!' OR place_name LIKE %s ESCAPE '!')")
            params += [pattern, pattern, pattern]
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

    def create(self, new: NewFoundItem, photos: list[Photo]) -> FoundItem:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            try:
                cursor.execute(
                    "INSERT INTO found_items (title, category, status, place_name, lat, lng, found_at, province, "
                    "district, has_time, found_place, description, custody, contact_name, contact_phone, "
                    "contact_email, contact_public, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (new.title, new.category, new.status, new.storage_place, new.lat, new.lng,
                     new.found_at.replace(tzinfo=None), new.province, new.district, new.has_time,
                     new.found_place, new.description, new.custody, new.contact_name, new.contact_phone,
                     new.contact_email, new.contact_public, new.user_id),
                )
                item_id = cursor.lastrowid
                insert_photos(cursor, "found", item_id, photos)
                cursor.execute(f"{_SELECT} WHERE id = %s", (item_id,))
                item = _to_item(cursor.fetchone())
                connection.commit()  # 물건과 사진을 한 번에 확정합니다. 중간에 실패하면 둘 다 저장되지 않습니다.
                return item
            except Exception:
                connection.rollback()
                raise
