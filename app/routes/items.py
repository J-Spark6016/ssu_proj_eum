"""습득물 API (/api/items). 로그인 없이 쓸 수 있습니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, province, district, lat, lng, foundAt, foundAtMs, distanceM}] }
  GET /api/items?type=&province=&district=&category=&startDate=&endDate=   목록 화면 검색 (습득일 최신순, 최대 200건)
      → { items: [...] }   type: "" 전체 / "found" 습득물 / "lost" 분실물(아직 저장소 없음 → 빈 목록)
  GET /api/items/filters  필터 선택지 → { regions: {시·도: [시·군·구, ...]}, categories: [...] }

실패 응답: { "code", "message" }
"""
import math
from datetime import date

from flask import Blueprint, current_app, jsonify, request

from ..repositories.found_item_repository import ItemFilters
from ..repositories.user_repository import UserRepositoryTimeoutError
from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items

bp = Blueprint("items", __name__, url_prefix="/api/items")

# 등록 화면(items/register.html)의 물건 종류와 같은 목록
CATEGORIES = ["지갑", "휴대폰", "이어폰", "가방", "우산", "의류", "기타"]
ITEM_TYPES = ("", "found", "lost")


def _error(status: int, code: str, message: str):
    return jsonify(code=code, message=message), status


def _number(raw, low: float, high: float):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and low <= value <= high else None


@bp.get("/nearby")
def nearby():
    lat = _number(request.args.get("lat"), -90, 90)
    lng = _number(request.args.get("lng"), -180, 180)
    if lat is None or lng is None:
        return _error(400, "INVALID_LOCATION", "위치 정보가 올바르지 않아요.")
    radius = DEFAULT_RADIUS_M if "radius" not in request.args else _number(request.args["radius"], MIN_RADIUS_M, MAX_RADIUS_M)
    if radius is None:
        return _error(400, "INVALID_RADIUS", f"반경은 {MIN_RADIUS_M}~{MAX_RADIUS_M}m 사이로 입력해주세요.")

    # 내 위치를 시간 조건이 없는 방문 지점 하나로 보고 경로 매칭과 같은 계산을 합니다.
    here = {"visits": [{"lat": lat, "lng": lng, "start": None, "end": None, "type": None}]}
    items = match_items(here, current_app.extensions["found_item_repository"], radius)
    return jsonify(radius=radius, items=items)


def _text(name: str, max_length: int = 20):
    value = request.args.get(name, "").strip()
    return value if len(value) <= max_length else None


def _date(name: str):
    raw = request.args.get(name, "").strip()
    if not raw:
        return ""
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return None


@bp.get("")
def search():
    item_type = request.args.get("type", "")
    if item_type not in ITEM_TYPES:
        return _error(400, "INVALID_TYPE", "물품 유형이 올바르지 않아요.")
    province, district, category = _text("province"), _text("district"), _text("category")
    if None in (province, district, category):
        return _error(400, "INVALID_FILTER", "필터 값이 너무 길어요.")
    start, end = _date("startDate"), _date("endDate")
    if start is None or end is None:
        return _error(400, "INVALID_DATE", "날짜 형식이 올바르지 않아요.")
    if start and end and start > end:
        return _error(400, "INVALID_DATE_RANGE", "종료일은 시작일과 같거나 이후여야 해요.")

    if item_type == "lost":
        # 분실물 저장소는 아직 없습니다. 생기면 여기서 함께 조회해 합칩니다.
        return jsonify(items=[])
    filters = ItemFilters(province=province, district=district, category=category,
                          start=start or None, end=end or None)
    try:
        items = current_app.extensions["found_item_repository"].search(filters)
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    return jsonify(items=[{**i.to_public_dict(), "type": "found"} for i in items])


@bp.get("/filters")
def filters():
    try:
        pairs = current_app.extensions["found_item_repository"].regions()
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    regions: dict[str, list[str]] = {}
    for province, district in pairs:
        districts = regions.setdefault(province, [])
        if district and district not in districts:
            districts.append(district)
    return jsonify(regions=regions, categories=CATEGORIES)
