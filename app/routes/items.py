"""습득물 API (/api/items). 로그인 없이 쓸 수 있습니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, lat, lng, foundAt, foundAtMs, distanceM}] }

실패 응답: { "code", "message" }
"""
import math

from flask import Blueprint, current_app, jsonify, request

from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items

bp = Blueprint("items", __name__, url_prefix="/api/items")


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
