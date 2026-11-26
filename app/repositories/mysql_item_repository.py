"""found_items의 기존 습득물과 새 분실·습득 신고를 함께 저장하고 조회합니다."""
from contextlib import contextmanager
from datetime import datetime, time

import mysql.connector
from mysql.connector.errors import ConnectionTimeoutError, IntegrityError, ReadTimeoutError, WriteTimeoutError

from .found_item_repository import FoundItem, FoundItemRepository, ItemFilters, KST


_SELECT = (
    "SELECT id, title, category, status, place_name, lat, lng, found_at, province, district, report_type, "
    # 대표 사진: sort_order가 가장 작은 사진 (uq_item_photos_order 인덱스로 바로 찾습니다)
    "(SELECT p.image_url FROM item_photos p WHERE p.item_id = found_items.id ORDER BY p.sort_order LIMIT 1) AS photo_url "
    "FROM found_items"
)


def _to_item(row: dict) -> FoundItem:
    return FoundItem(
        id=row["id"], title=row["title"], category=row["category"], status=row["status"],
        place_name=row["place_name"],
        lat=float(row["lat"]) if row["lat"] is not None else None,
        lng=float(row["lng"]) if row["lng"] is not None else None,
        found_at=row["found_at"].replace(tzinfo=KST),
        province=row["province"], district=row["district"], report_type=row["report_type"],
        photo_url=row.get("photo_url"),
    )


class ItemRepositoryError(Exception):
    def __init__(self, *, outcome_unknown=False, timed_out=False, errno=None, detail=""):
        super().__init__(detail)
        self.outcome_unknown = outcome_unknown
        self.timed_out = timed_out
        self.errno = errno    # MySQL 오류 번호 (예: 1054 없는 칸, 1153 max_allowed_packet 초과)
        self.detail = detail  # 서버 로그용 원인. 화면에는 보여 주지 않습니다.


class MySQLItemRepository(FoundItemRepository):
    def __init__(self, settings):
        self._settings = dict(settings)

    @contextmanager
    def _connection(self):
        try:
            with mysql.connector.connect(**self._settings) as connection:
                yield connection
        except (ConnectionTimeoutError, ReadTimeoutError, WriteTimeoutError) as error:
            raise ItemRepositoryError(timed_out=True, errno=error.errno, detail=str(error)) from error
        except mysql.connector.Error as error:
            raise ItemRepositoryError(errno=error.errno, detail=str(error)) from error

    def _query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._connection() as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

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
            cursor.execute("SELECT image_url FROM item_photos WHERE item_id = %s ORDER BY sort_order", (item["id"],))
            return {"id": item["id"], "title": item["title"], "reportType": item["report_type"],
                    "occurredDate": item["occurred_date"].isoformat(),
                    "photoUrls": [row["image_url"] for row in cursor.fetchall()]}

    def find(self, user_id, item_id):
        return self._find(user_id, "id", item_id)

    def find_submission(self, user_id, submission_key):
        return self._find(user_id, "submission_key", submission_key)

    def list_in_bbox(self, min_lat, max_lat, min_lng, max_lng) -> list[FoundItem]:
        rows = self._query(
            f"{_SELECT} WHERE report_type = 'found' AND status NOT IN ('resolved', '반환완료') "
            "AND lat BETWEEN %s AND %s AND lng BETWEEN %s AND %s",
            (min_lat, max_lat, min_lng, max_lng),
        )
        return [_to_item(row) for row in rows]

    def search(self, filters: ItemFilters) -> list[FoundItem]:
        where, params = [], []
        for column, value in (("province", filters.province), ("district", filters.district),
                              ("category", filters.category), ("report_type", filters.report_type)):
            if value:
                where.append(f"{column} = %s")
                params.append(value)
        for word in filters.words:
            # LIKE의 특수문자(%, _)를 일반 글자로 검색하도록 ! 로 이스케이프합니다. 값은 모두 %s로 넘깁니다.
            pattern = "%" + word.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
            where.append("(title LIKE %s ESCAPE '!' OR category LIKE %s ESCAPE '!' OR place_name LIKE %s ESCAPE '!')")
            params += [pattern, pattern, pattern]
        if filters.bbox is not None:
            where.append("lat BETWEEN %s AND %s AND lng BETWEEN %s AND %s")
            params += list(filters.bbox)
        if filters.start is not None:
            where.append("found_at >= %s")
            params.append(datetime.combine(filters.start, time.min))
        if filters.end is not None:
            where.append("found_at <= %s")
            params.append(datetime.combine(filters.end, time.max))
        sql = f"{_SELECT} WHERE {' AND '.join(where)}" if where else _SELECT
        sql += " ORDER BY found_at DESC, id DESC LIMIT %s"
        params.append(filters.limit)
        return [_to_item(row) for row in self._query(sql, tuple(params))]

    def regions(self) -> list[tuple[str, str]]:
        rows = self._query(
            "SELECT DISTINCT province, district FROM found_items WHERE province <> '' ORDER BY province, district"
        )
        return [(row["province"], row["district"]) for row in rows]

    def find_photo(self, image_url):
        """DB에 저장된 사진 → (content_type, bytes). 예전 방식(폴더 저장) 사진이거나 없으면 None."""
        try:
            rows = self._query(
                "SELECT content_type, image_data FROM item_photos WHERE image_url = %s AND image_data IS NOT NULL LIMIT 1",
                (image_url,),
            )
        except ItemRepositoryError as error:
            if error.errno == 1054:  # 아직 업그레이드 전 DB(image_data 칸 없음) → 폴더에 저장된 사진을 찾게 합니다.
                return None
            raise
        return (rows[0]["content_type"], bytes(rows[0]["image_data"])) if rows else None

    def create(self, user_id, data, photos):
        """photos: [{"url", "content_type", "data"}] — 신고와 사진을 한 트랜잭션으로 저장합니다."""
        photo_urls = [photo["url"] for photo in photos]
        columns = (
            "submission_key", "report_type", "title", "category", "description", "found_at",
            "occurred_time", "province", "district", "location_detail", "lat", "lng",
            "custody_type", "place_name", "contact_name", "contact_phone", "contact_email",
            "contact_visibility", "consented_at", "status",
        )
        values = {
            **data,
            # 기존 found_at과 등록 화면의 날짜는 한국 현지 시각입니다.
            "found_at": datetime.combine(data["occurred_date"], data["occurred_time"] or time.min),
            "lat": data["latitude"], "lng": data["longitude"],
            "place_name": data["storage_place"] or data["location_detail"]
                          or f'{data["province"]} {data["district"]}',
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
                for order, photo in enumerate(photos, 1):
                    cursor.execute(
                        "INSERT INTO item_photos (item_id, image_url, sort_order, content_type, image_data) "
                        "VALUES (%s, %s, %s, %s, %s)",
                        (item_id, photo["url"], order, photo["content_type"], photo["data"]),
                    )
                commit_started = True
                connection.commit()
                return {"id": item_id, "title": data["title"], "reportType": data["report_type"],
                        "occurredDate": data["occurred_date"].isoformat(), "photoUrls": photo_urls}
        except ItemRepositoryError as error:
            raise ItemRepositoryError(outcome_unknown=commit_started, timed_out=error.timed_out,
                                      errno=error.errno, detail=error.detail) from error
