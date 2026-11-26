"""서울시 대중교통 습득물의 공개 목록을 조회합니다."""

from datetime import date
from functools import lru_cache
import json
from time import monotonic
from urllib.parse import quote
from urllib.request import Request, urlopen

from .public_locations import public_location_query, public_position


SEOUL_SOURCE = "seoul"
SEOUL_NAME = "서울시 대중교통"
SEOUL_SOURCE_URL = "https://data.seoul.go.kr/dataList/OA-15490/A/1/datasetView.do"
SEOUL_API = "http://openapi.seoul.go.kr:8088"
SEOUL_LIMIT = 300
PAGE_SIZE = 20
_READ_LIMIT = 2 * 1024 * 1024


class PublicDataError(Exception):
    pass


class PublicDataNotConfigured(PublicDataError):
    pass


def _download(url):
    try:
        with urlopen(Request(url, headers={"User-Agent": "EUM public items"}), timeout=12) as response:
            payload = response.read(_READ_LIMIT + 1)
    except (OSError, ValueError):
        # 인증키가 포함된 URL은 클라이언트와 로그에 노출하지 않습니다.
        raise PublicDataError() from None
    if len(payload) > _READ_LIMIT:
        raise PublicDataError()
    return payload


def _json(url):
    try:
        payload = json.loads(_download(url))
    except (ValueError, UnicodeError):
        raise PublicDataError() from None
    if not isinstance(payload, dict):
        raise PublicDataError()
    return payload


def _text(value):
    return value.strip() if isinstance(value, str) else str(value) if isinstance(value, int) else ""


def _date(value):
    raw = _text(value).split(" ", 1)[0].split("T", 1)[0]
    try:
        return date.fromisoformat(raw.replace(".", "-")).isoformat()
    except ValueError:
        return ""


def _count(value):
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        return 0


def _seoul_item(row):
    return {
        "id": _text(row.get("LOST_MNG_NO")), "title": _text(row.get("LOST_NM")),
        "category": _text(row.get("LOST_KND")), "status": _text(row.get("LOST_STTS")),
        "date": _date(row.get("REG_YMD")), "dateLabel": "등록일", "type": "found",
        "placeName": _text(row.get("CSTD_PLC")), "placeLabel": "보관 장소",
        "organization": _text(row.get("RCPL")),
    }


def _matches(item, terms, start, end):
    searchable = " ".join(item[field] for field in ("title", "category", "placeName", "organization")).casefold()
    return all(term.casefold() in searchable for term in terms) and (
        not (start or end) or item["date"] and (not start or item["date"] >= start) and (not end or item["date"] <= end)
    )


def _inside(point, bounds):
    if bounds is None:
        return True
    lat, lng = point
    south, north, west, east = bounds
    return south <= lat <= north and (west <= lng <= east if west <= east else lng >= west or lng <= east)


def _public_item(row):
    item = {**row, "id": f'{SEOUL_SOURCE}:{row["id"]}', "source": SEOUL_SOURCE,
            "sourceName": SEOUL_NAME, "sourceUrl": SEOUL_SOURCE_URL}
    position = public_position(row)
    if position:
        (item["lat"], item["lng"]), item["locationLabel"] = position
    else:
        item["locationQuery"] = public_location_query(row)
        if item["locationQuery"]:
            item["locationLabel"] = "보관 장소명 기준" if item["locationQuery"] == row["placeName"] else "수령 업체명 기준"
    return item


class PublicItemService:
    def __init__(self, seoul_key):
        self.seoul_key = seoul_key.strip()

    @lru_cache(maxsize=8)
    def _seoul(self, _cache_window):
        if not self.seoul_key or "://" in self.seoul_key:
            raise PublicDataNotConfigured()
        url = f"{SEOUL_API}/{quote(self.seoul_key, safe='')}/json/lostArticleInfo/1/{SEOUL_LIMIT}/"
        data = _json(url)
        result = data.get("RESULT")
        if isinstance(result, dict) and result.get("CODE") == "INFO-200":
            return []
        dataset = data.get("lostArticleInfo") or {}
        if not isinstance(dataset, dict):
            raise PublicDataError()
        result = dataset.get("RESULT")
        code = result.get("CODE") if isinstance(result, dict) else None
        if code == "INFO-200":
            return []
        rows = dataset.get("row", [])
        if code != "INFO-000" or not isinstance(rows, list):
            raise PublicDataError()
        items = [_seoul_item(row) for row in rows if isinstance(row, dict)]
        return [item for item in items if item["id"] and item["title"]]

    def get(self, public_id):
        rows = self._seoul(int(monotonic() // 180))
        return next((_public_item(row) for row in rows if f'{SEOUL_SOURCE}:{row["id"]}' == public_id), None)

    def list(self, page, keyword, start, end, sort="latest"):
        rows = self._seoul(int(monotonic() // 180))
        terms = keyword.split()
        filtered = [row for row in rows if _matches(row, terms, start, end)]
        if sort == "name":
            filtered.sort(key=lambda item: (item["title"].casefold(), item["id"]))
        else:
            filtered.sort(key=lambda item: (item["date"], _count(item["id"]), item["id"]), reverse=sort == "latest")
        items = filtered[(page - 1) * PAGE_SIZE:page * PAGE_SIZE]
        return {"items": [_public_item(item) for item in items], "page": page, "hasMore": page * PAGE_SIZE < len(filtered)}

    def map_list(self, start, end, bounds):
        positioned = []
        for item in self.list(1, "", start, end)["items"]:
            if "lat" not in item or _inside((item["lat"], item["lng"]), bounds):
                positioned.append(item)
        return {"items": positioned}
