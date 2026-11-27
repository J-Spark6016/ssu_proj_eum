"""found_items의 기존 습득물과 새 분실·습득 신고를 함께 저장하고 조회합니다."""
from contextlib import contextmanager
from datetime import datetime, time
from hashlib import sha256
from json import dumps

import mysql.connector
from mysql.connector.errors import ConnectionTimeoutError, IntegrityError, ReadTimeoutError, WriteTimeoutError

from .found_item_repository import FoundItem, FoundItemRepository, ItemFilters, KST


_PUBLIC_FIELDS = "id, title, category, status, place_name, lat, lng, found_at, province, district, report_type"
_SELECT = f"SELECT {_PUBLIC_FIELDS} FROM found_items"
_EDIT_FIELDS = (
    "title", "category", "description", "found_at", "occurred_time", "province", "district", "location_detail",
    "lat", "lng", "custody_type", "place_name", "contact_name", "contact_phone", "contact_email",
    "contact_visibility", "consented_at",
)


def _registration_values(data):
    return {
        **data,
        # 발생 날짜·시각은 기존 found_at과 같은 한국 현지 시각입니다.
        "found_at": datetime.combine(data["occurred_date"], data["occurred_time"] or time.min),
        "lat": data["latitude"], "lng": data["longitude"],
        "place_name": data["storage_place"] or data["location_detail"] or f'{data["province"]} {data["district"]}',
    }


def _revision(row, photos):
    return sha256(dumps([row, photos], sort_keys=True, default=str).encode()).hexdigest()


def _to_item(row: dict) -> FoundItem:
    return FoundItem(
        id=row["id"], title=row["title"], category=row["category"], status=row["status"],
        place_name=row["place_name"],
        lat=float(row["lat"]) if row["lat"] is not None else None,
        lng=float(row["lng"]) if row["lng"] is not None else None,
        found_at=row["found_at"].replace(tzinfo=KST),
        province=row["province"], district=row["district"], report_type=row["report_type"],
        photo_url=row.get("photo_url"),
        location_detail=row.get("location_detail"),
    )


class ItemRepositoryError(Exception):
    def __init__(self, *, outcome_unknown=False, timed_out=False, errno=None):
        self.outcome_unknown = outcome_unknown
        self.timed_out = timed_out
        self.errno = errno


class StaleItemError(Exception):
    """수정 화면을 연 뒤 다른 요청이 같은 게시글을 변경했습니다."""


class ExistingInquiryError(Exception):
    """이미 이 게시글에 문의를 남긴 계정입니다."""


class MySQLItemRepository(FoundItemRepository):
    def __init__(self, settings):
        self._settings = dict(settings)

    @contextmanager
    def _connection(self):
        try:
            with mysql.connector.connect(**self._settings) as connection:
                yield connection
        except (ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError) as error:
            raise ItemRepositoryError(timed_out=True, errno=error.errno) from error
        except mysql.connector.Error as error:
            raise ItemRepositoryError(errno=error.errno) from error

    def _query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

    @staticmethod
    def _photo_urls(cursor, item_id):
        cursor.execute("SELECT image_url FROM item_photos WHERE item_id = %s ORDER BY sort_order", (item_id,))
        return [row["image_url"] for row in cursor.fetchall()]

    def find_photo(self, url):
        rows = self._query(
            "SELECT a.content_type, a.image_data FROM item_photo_assets AS a WHERE a.image_url = %s "
            "AND EXISTS (SELECT 1 FROM item_photos AS p WHERE p.image_url = a.image_url)",
            (url,),
        )
        return (rows[0]["content_type"], bytes(rows[0]["image_data"])) if rows else None

    @staticmethod
    def _store_photo_assets(cursor, photos):
        for photo in photos:
            cursor.execute(
                "INSERT INTO item_photo_assets (image_url, content_type, image_data) VALUES (%s, %s, %s)",
                (photo["url"], photo["content_type"], photo["data"]),
            )

    @staticmethod
    def _insert_photos(cursor, item_id, urls):
        if urls:
            cursor.executemany(
                "INSERT INTO item_photos (item_id, image_url, sort_order) VALUES (%s, %s, %s)",
                [(item_id, url, order) for order, url in enumerate(urls, 1)],
            )

    @staticmethod
    def _remove_unused_assets(cursor, urls):
        for url in sorted(set(urls)):
            cursor.execute(
                "DELETE a FROM item_photo_assets AS a LEFT JOIN item_photos AS p ON p.image_url = a.image_url "
                "WHERE a.image_url = %s AND p.id IS NULL",
                (url,),
            )

    def _find(self, user_id, column, value):
        # column은 아래 두 메서드의 고정 값만 사용합니다.
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                f"SELECT id, title, report_type, DATE(found_at) AS occurred_date "
                f"FROM found_items WHERE user_id = %s AND {column} = %s",
                (user_id, value),
            )
            item = cursor.fetchone()
            if item is None:
                return None
            return {"id": item["id"], "title": item["title"], "reportType": item["report_type"],
                    "occurredDate": item["occurred_date"].isoformat(),
                    "photoUrls": self._photo_urls(cursor, item["id"])}

    def find(self, user_id, item_id):
        return self._find(user_id, "id", item_id)

    def find_submission(self, user_id, submission_key):
        return self._find(user_id, "submission_key", submission_key)

    def public_detail(self, item_id: int) -> dict | None:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(
                f"SELECT {_PUBLIC_FIELDS}, user_id, description, location_detail, contact_visibility, "
                "contact_name, contact_phone, contact_email FROM found_items WHERE id = %s",
                (item_id,),
            )
            row = cursor.fetchone()
            if row is None:
                return None
            item = {
                **_to_item(row).to_public_dict(), "type": row["report_type"],
                "description": row["description"], "locationDetail": row["location_detail"],
                "hasOwner": row["user_id"] is not None,
                "photoUrls": self._photo_urls(cursor, item_id),
            }
            if row["report_type"] == "found" and row["contact_visibility"] == "public":
                item["contact"] = {"name": row["contact_name"], "phone": row["contact_phone"],
                                   "email": row["contact_email"]}
            return item

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        rows = self._query(
            f"{_SELECT} WHERE report_type = 'found' AND status NOT IN ('resolved', '반환완료') "
            "AND lat BETWEEN %s AND %s AND lng BETWEEN %s AND %s",
            (min_lat, max_lat, min_lng, max_lng),
        )
        return [_to_item(row) for row in rows]

    def search(self, filters: ItemFilters, *, owner_id=None) -> list[FoundItem]:
        where, params = [], []
        if owner_id is not None:
            where.append("user_id = %s")
            params.append(owner_id)
        if filters.active_only:
            where.append("status NOT IN ('resolved', '반환완료', '찾기완료')")
        for column, value in (("province", filters.province), ("district", filters.district),
                              ("category", filters.category), ("report_type", filters.report_type)):
            if value:
                where.append(f"{column} = %s")
                params.append(value)
        if filters.start is not None:
            where.append("found_at >= %s")
            params.append(datetime.combine(filters.start, time.min))
        if filters.end is not None:
            where.append("found_at <= %s")
            params.append(datetime.combine(filters.end, time.max))
        for term in filters.terms:
            where.append("LOCATE(LOWER(%s), LOWER(CONCAT_WS(' ', title, category, place_name, "
                         "location_detail, province, district, description))) > 0")
            params.append(term)
        if filters.bounds is not None:
            south, north, west, east = filters.bounds
            where.append("lat BETWEEN %s AND %s")
            where.append("lng BETWEEN %s AND %s" if west <= east else "(lng >= %s OR lng <= %s)")
            params.extend((south, north, west, east))
        sql = (f"SELECT {_PUBLIC_FIELDS}, location_detail, (SELECT image_url FROM item_photos WHERE item_id = found_items.id "
               "ORDER BY sort_order LIMIT 1) AS photo_url FROM found_items")
        if where:
            sql += " WHERE " + " AND ".join(where)
        order = {"latest": "found_at DESC, id DESC", "oldest": "found_at ASC, id ASC", "name": "title ASC, id ASC"}
        sql += f" ORDER BY {order[filters.sort]} LIMIT %s"
        params.append(filters.limit)
        return [_to_item(row) for row in self._query(sql, tuple(params))]

    def regions(self) -> list[tuple[str, str]]:
        rows = self._query(
            "SELECT DISTINCT province, district FROM found_items WHERE province <> '' ORDER BY province, district"
        )
        return [(row["province"], row["district"]) for row in rows]

    def create(self, user_id, data, photos):
        columns = ("submission_key", "report_type", "status", *_EDIT_FIELDS)
        values = {
            **_registration_values(data),
            "status": "보관중" if data["report_type"] == "found" else "분실신고",
        }
        commit_started = False
        try:
            with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
                try:
                    cursor.execute(
                        f"INSERT INTO found_items (user_id, {', '.join(columns)}) "
                        f"VALUES ({', '.join(['%s'] * (len(columns) + 1))})",
                        (user_id, *(values[column] for column in columns)),
                    )
                except IntegrityError as error:
                    if error.errno != 1062:
                        raise
                    connection.rollback()
                    existing = self.find_submission(user_id, data["submission_key"])
                    if existing is None:
                        raise ItemRepositoryError() from error
                    return existing
                item_id = cursor.lastrowid
                photo_urls = [photo["url"] for photo in photos]
                self._store_photo_assets(cursor, photos)
                self._insert_photos(cursor, item_id, photo_urls)
                commit_started = True
                connection.commit()
                return {"id": item_id, "title": data["title"], "reportType": data["report_type"],
                        "occurredDate": data["occurred_date"].isoformat(), "photoUrls": photo_urls}
        except ItemRepositoryError as error:
            raise ItemRepositoryError(outcome_unknown=commit_started, timed_out=error.timed_out, errno=error.errno) from error

    @staticmethod
    def _owned_row(cursor, user_id, item_id, *, lock=False):
        suffix = " FOR UPDATE" if lock else ""
        cursor.execute(f"SELECT id, report_type, status, {', '.join(_EDIT_FIELDS)} "
                       f"FROM found_items WHERE id = %s AND user_id = %s{suffix}", (item_id, user_id))
        return cursor.fetchone()

    def editable(self, user_id, item_id):
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            row = self._owned_row(cursor, user_id, item_id)
            if row is None:
                return None
            photos = self._photo_urls(cursor, item_id)
            prefix = row["report_type"]
            fields = {
                "item-name": row["title"], "description": row["description"], "category": row["category"],
                "province": row["province"], "district": row["district"], f"{prefix}-place": row["location_detail"],
                f"{prefix}-date": row["found_at"].date().isoformat(),
                f"{prefix}-time": str(row["occurred_time"] or "00:00:00").zfill(8)[:5] if row["occurred_time"] is not None else "",
                "custody": row["custody_type"], "storage-place": row["place_name"],
                "contact-name": row["contact_name"], "contact-phone": row["contact_phone"],
                "contact-email": row["contact_email"], "visibility": row["contact_visibility"],
                "latitude": str(row["lat"]) if row["lat"] is not None else "",
                "longitude": str(row["lng"]) if row["lng"] is not None else "",
            }
            return {"id": row["id"], "reportType": prefix, "status": row["status"], "fields": fields,
                    "photoUrls": photos, "revision": _revision(row, photos)}

    def edit(self, user_id, item_id, data, retained, new_photos, revision):
        commit_started = False
        try:
            with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
                row = self._owned_row(cursor, user_id, item_id, lock=True)
                if row is None or row["report_type"] != data["report_type"]:
                    return None
                old_photos = self._photo_urls(cursor, item_id)
                if revision != _revision(row, old_photos) or set(retained) - set(old_photos):
                    raise StaleItemError()
                values = _registration_values(data)
                cursor.execute(f"UPDATE found_items SET {', '.join(f'{field} = %s' for field in _EDIT_FIELDS)} "
                               "WHERE id = %s AND user_id = %s",
                               (*(values[field] for field in _EDIT_FIELDS), item_id, user_id))
                photo_urls = [*retained, *(photo["url"] for photo in new_photos)]
                if old_photos != photo_urls:
                    self._store_photo_assets(cursor, new_photos)
                    cursor.execute("DELETE FROM item_photos WHERE item_id = %s", (item_id,))
                    self._insert_photos(cursor, item_id, photo_urls)
                    self._remove_unused_assets(cursor, set(old_photos) - set(retained))
                commit_started = True
                connection.commit()
                return {"photoUrls": photo_urls}
        except ItemRepositoryError as error:
            raise ItemRepositoryError(outcome_unknown=commit_started, timed_out=error.timed_out, errno=error.errno) from error

    def resolve(self, user_id, item_id):
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            row = self._owned_row(cursor, user_id, item_id, lock=True)
            if row is None:
                return None
            status = "반환완료" if row["report_type"] == "found" else "찾기완료"
            cursor.execute("UPDATE found_items SET status = %s WHERE id = %s AND user_id = %s", (status, item_id, user_id))
            connection.commit()
            return status

    def remove(self, user_id, item_id):
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            if self._owned_row(cursor, user_id, item_id, lock=True) is None:
                return None
            photos = self._photo_urls(cursor, item_id)
            cursor.execute("DELETE FROM found_items WHERE id = %s AND user_id = %s", (item_id, user_id))
            self._remove_unused_assets(cursor, photos)
            connection.commit()
            return photos

    def my_inquiries(self, user_id):
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT i.id, i.item_id, i.message, i.reply, i.created_at, f.title "
                           "FROM item_inquiries i JOIN found_items f ON f.id = i.item_id "
                           "WHERE i.sender_id = %s ORDER BY i.id DESC", (user_id,))
            return [{"id": row["id"], "itemId": row["item_id"], "title": row["title"],
                     "message": row["message"], "reply": row["reply"],
                     "sentAt": row["created_at"].isoformat() + "Z"} for row in cursor.fetchall()]

    def inquiries(self, user_id, item_id):
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT user_id FROM found_items WHERE id = %s", (item_id,))
            row = cursor.fetchone()
            if not row or row["user_id"] is None:
                return None
            owner = row["user_id"] == user_id
            cursor.execute(
                "SELECT i.id, i.message, i.reply, i.created_at, u.nickname AS sender_name "
                "FROM item_inquiries i JOIN users u ON u.id = i.sender_id "
                "WHERE i.item_id = %s AND (%s OR i.sender_id = %s) ORDER BY i.id DESC",
                (item_id, owner, user_id),
            )
            return {"isOwner": owner, "inquiries": [
                {"id": inquiry["id"], "message": inquiry["message"], "reply": inquiry["reply"],
                 "senderName": inquiry["sender_name"], "sentAt": inquiry["created_at"].isoformat() + "Z"}
                for inquiry in cursor.fetchall()
            ]}

    def inquire(self, user_id, item_id, message):
        with self._connection() as connection, connection.cursor() as cursor:
            try:
                cursor.execute(
                    "INSERT INTO item_inquiries (item_id, sender_id, message) "
                    "SELECT id, %s, %s FROM found_items WHERE id = %s AND user_id <> %s "
                    "AND status NOT IN ('resolved', '반환완료', '찾기완료')",
                    (user_id, message, item_id, user_id),
                )
            except IntegrityError as error:
                if error.errno == 1062:
                    raise ExistingInquiryError() from error
                raise
            sent = cursor.rowcount == 1
            connection.commit()
            return sent

    def reply(self, user_id, item_id, inquiry_id, message):
        with self._connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                "UPDATE item_inquiries i JOIN found_items f ON f.id = i.item_id "
                "SET i.reply = %s, i.replied_at = UTC_TIMESTAMP() "
                "WHERE f.id = %s AND f.user_id = %s AND i.id = %s AND i.reply IS NULL",
                (message, item_id, user_id, inquiry_id),
            )
            replied = cursor.rowcount == 1
            connection.commit()
            return replied
