"""MySQL의 lost_items 테이블에 분실물을 저장하고 읽습니다. (사진은 item_photos)"""
from __future__ import annotations

from datetime import datetime, time, timedelta

from .found_item_repository import KST, ItemFilters
from .item_photo_repository import Photo
from .lost_item_repository import LOST_STATUS, LostItem, LostItemRepository, NewLostItem
from .mysql_item_photo_repository import first_photo_sql, insert_photos, mysql_connection

# 연락처 컬럼(contact_*)은 공개하지 않으므로 여기서 읽지 않습니다.
_SELECT = (
    "SELECT id, title, category, description, lost_at, has_time, province, district, place_name, status, "
    f"lat, lng, {first_photo_sql('lost', 'lost_items')} FROM lost_items"
)


def _to_item(row: dict) -> LostItem:
    return LostItem(
        id=row["id"],
        title=row["title"],
        category=row["category"],
        description=row["description"] or "",
        lost_at=row["lost_at"].replace(tzinfo=KST),  # DATETIME은 KST로 저장합니다.
        has_time=bool(row["has_time"]),
        province=row["province"],
        district=row["district"],
        place_name=row["place_name"],
        status=row["status"],
        lat=float(row["lat"]) if row["lat"] is not None else None,
        lng=float(row["lng"]) if row["lng"] is not None else None,
        photo_id=row["photo_id"],
    )


class MySQLLostItemRepository(LostItemRepository):
    def __init__(self, settings: dict) -> None:
        self._settings = settings

    def _query(self, sql: str, params: tuple) -> list[dict]:
        with mysql_connection(self._settings) as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

    def create(self, new: NewLostItem, photos: list[Photo]) -> LostItem:
        with mysql_connection(self._settings) as connection, connection.cursor(dictionary=True) as cursor:
            try:
                cursor.execute(
                    # status는 DB 기본값에 기대지 않고 직접 넣습니다. (SQL 파일을 다른 문자셋으로 실행하면 한글 기본값이 깨질 수 있음)
                    "INSERT INTO lost_items (title, category, description, status, lost_at, has_time, province, "
                    "district, place_name, lat, lng, contact_name, contact_phone, contact_email, user_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (new.title, new.category, new.description, LOST_STATUS, new.lost_at.replace(tzinfo=None), new.has_time,
                     new.province, new.district, new.lost_place, new.lat, new.lng, new.contact_name,
                     new.contact_phone, new.contact_email, new.user_id),
                )
                item_id = cursor.lastrowid
                insert_photos(cursor, "lost", item_id, photos)
                cursor.execute(f"{_SELECT} WHERE id = %s", (item_id,))
                item = _to_item(cursor.fetchone())
                connection.commit()
                return item
            except Exception:
                connection.rollback()
                raise

    def search(self, filters: ItemFilters) -> list[LostItem]:
        # mysql_found_item_repository.search와 같은 방식: 조건 문장은 고정 문자열, 값은 %s로 넘깁니다.
        where, params = [], []
        for column, value in (("province", filters.province), ("district", filters.district),
                              ("category", filters.category)):
            if value:
                where.append(f"{column} = %s")
                params.append(value)
        for word in filters.words:
            pattern = "%" + word.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            where.append("(title LIKE %s ESCAPE '!' OR category LIKE %s ESCAPE '!' OR place_name LIKE %s ESCAPE '!')")
            params += [pattern, pattern, pattern]
        if filters.start:
            where.append("lost_at >= %s")
            params.append(datetime.combine(filters.start, time.min))
        if filters.end:
            where.append("lost_at < %s")
            params.append(datetime.combine(filters.end + timedelta(days=1), time.min))
        sql = _SELECT
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY lost_at DESC, id DESC LIMIT %s"
        params.append(filters.limit)
        return [_to_item(row) for row in self._query(sql, tuple(params))]

    def regions(self) -> list[tuple[str, str]]:
        rows = self._query(
            "SELECT DISTINCT province, district FROM lost_items WHERE province <> '' ORDER BY province, district", ()
        )
        return [(row["province"], row["district"]) for row in rows]
