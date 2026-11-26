"""공공 교통시설 좌표에서 보관 장소와 수령 업체를 찾습니다."""

import csv
from functools import lru_cache
import gzip
from pathlib import Path
import re
from unicodedata import normalize
from urllib.parse import urlencode


LOCATION_FILE = Path(__file__).resolve().parents[1] / "data" / "public_transport_locations.csv.gz"
_UNSPECIFIED_PLACES = {
    "미상", "미기재", "미입력", "없음", "기타", "회사", "회사내", "사무실", "영업소",
    "차고지", "본사", "역앞", "정류소", "정류장", "정류장옆",
}


def _key(name):
    key = "".join(normalize("NFKC", name).casefold().split())
    return key.removesuffix("정류소") + "정류장" if key.endswith("정류소") else key


@lru_cache(maxsize=1)
def _locations():
    locations = {}
    with gzip.open(LOCATION_FILE, "rt", encoding="utf-8", newline="") as rows:
        for name, latitude, longitude in csv.reader(rows):
            key = _key(name)
            point = (float(latitude), float(longitude))
            # 같은 이름으로 여러 좌표가 알려진 장소는 후보에서 제외합니다.
            locations[key] = point if locations.get(key, point) == point else None
    return locations


def public_position(item):
    locations = _locations()
    for field, label in (("placeName", "보관 장소 기준"), ("organization", "수령 업체 기준")):
        point = locations.get(_key(item[field]))
        if point is not None:
            return point, label
    return None


def public_search_url(item):
    for field in ("placeName", "organization"):
        place = item[field]
        if not re.fullmatch(r"[가-힣A-Za-z0-9 ().·-]{2,100}", place):
            continue
        if _key(place) in _UNSPECIFIED_PLACES:
            continue
        if re.search(r"0\d{1,2}[ .()-]*\d{3,4}[ .()-]*\d{4}|\d{9,}", place):
            continue
        query = urlencode({"api": "1", "query": place})
        return f"https://www.google.com/maps/search/?{query}"
    return ""
