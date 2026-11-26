"""분실·습득물 API (/api/items). 등록 및 등록 확인은 로그인이 필요합니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, province, district, lat, lng, foundAt, foundAtMs, distanceM}] }
  GET /api/items?keyword=&type=&province=&district=&category=&startDate=&endDate=   목록·검색 화면 (발생일 최신순, 최대 200건)
      keyword: 띄어쓰기로 나눈 단어가 모두 물품명·분류·장소에 들어 있는 물건 (예: "검정 지갑")
      → { items: [...] }   type: "" 전체 / "found" 습득물 / "lost" 분실물, photoUrl: 대표 사진 주소 또는 null
      &minLat=&maxLat=&minLng=&maxLng=  (선택) 지도 화면 범위 안에서 좌표가 있는 물건만. 네 값을 함께 보냅니다.
  GET /api/items/filters  필터 선택지 → { regions: {시·도: [시·군·구, ...]}, categories: [...] }
  POST /api/items                        multipart 등록 → 201 {item}
  GET /api/items/<id>                    작성자의 등록 확인 → {item}
  GET /api/items/photos/<filename>       업로드 사진 (DB의 item_photos.image_data, 없으면 예전 서버 폴더)

실패 응답: { "code", "message" }
"""
import math
import re
from datetime import date

from flask import Blueprint, Response, abort, current_app, jsonify, request, send_from_directory, session
from werkzeug.exceptions import RequestEntityTooLarge

from ..repositories.found_item_repository import ItemFilters
from ..repositories.mysql_item_repository import ItemRepositoryError
from ..repositories.user_repository import UserRepositoryTimeoutError
from ..services.item_service import CATEGORIES, ItemError
from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items

bp = Blueprint("items", __name__, url_prefix="/api/items")

ITEM_TYPES = ("", "found", "lost")


def _user_id():
    user_id = session.get("user_id")
    user = current_app.extensions["auth_service"].get_user(user_id) if user_id else None
    if user is None:
        raise ItemError(401, "NOT_LOGGED_IN", "로그인 후 등록해 주세요.")
    return user.id


@bp.errorhandler(ItemError)
def handle_item_error(error):
    return jsonify(code=error.code, message=error.message, field=error.field), error.status


@bp.errorhandler(ItemRepositoryError)
@bp.errorhandler(UserRepositoryTimeoutError)
def handle_item_database_error(error):
    if isinstance(error, ItemRepositoryError):
        # 원인을 서버 터미널에 남깁니다. 1054(없는 칸)면 DB 업그레이드(scripts/migrate_003_item_photos_blob.sql)가 필요합니다.
        current_app.logger.warning("Item database request failed in %s: errno=%s %s",
                                   request.endpoint, error.errno, error.detail)
    else:
        current_app.logger.warning("Item database request failed in %s", request.endpoint)
    if request.method == "POST":
        return _error(503, "DB_UNAVAILABLE", "DB 응답을 확인하지 못했어요. 잠시 후 같은 화면에서 다시 등록해 주세요.")
    if isinstance(error, UserRepositoryTimeoutError) or error.timed_out:
        return _error(503, "DB_TIMEOUT", "데이터베이스 응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요.")
    return _error(503, "DB_UNAVAILABLE", "데이터베이스 응답을 확인하지 못했어요. 잠시 후 다시 시도해 주세요.")


@bp.errorhandler(RequestEntityTooLarge)
def handle_item_too_large(error):
    return _error(413, "UPLOAD_TOO_LARGE", "사진은 최대 5장, 한 장당 10MB까지 등록할 수 있어요.")


@bp.post("")
def register_item():
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        return _error(403, "INVALID_ORIGIN", "등록 화면에서 다시 요청해 주세요.")
    origin = request.headers.get("Origin")
    if origin and origin != request.host_url.rstrip("/"):
        return _error(403, "INVALID_ORIGIN", "등록 화면에서 다시 요청해 주세요.")
    user_id = _user_id()
    if request.mimetype != "multipart/form-data":
        return _error(415, "INVALID_CONTENT_TYPE", "등록 정보는 폼 형식으로 보내주세요.")
    try:
        item = current_app.extensions["item_service"].register(user_id, request.form, request.files.getlist("photos"))
    except OSError:
        current_app.logger.warning("Item photo storage is unavailable")
        return _error(503, "PHOTO_STORAGE_UNAVAILABLE", "사진을 저장하지 못했어요. 잠시 후 다시 등록해 주세요.")
    return jsonify(item=item), 201


@bp.get("/<int:item_id>")
def registration_detail(item_id):
    return jsonify(item=current_app.extensions["item_service"].get(_user_id(), item_id))


@bp.get("/photos/<filename>")
def item_photo(filename):
    if not re.fullmatch(r"[0-9a-f]{32}\.(jpg|png)", filename):
        abort(404)
    stored = current_app.extensions["item_service"].photo(filename)
    if stored:
        content_type, data = stored
        response = Response(data, mimetype=content_type)
        # 사진 주소는 사진마다 새로 만들고 내용이 바뀌지 않으므로 오래 캐시해도 됩니다.
        response.headers["Cache-Control"] = "public, max-age=86400"
    else:
        # DB에 사진 데이터가 없으면 예전 방식으로 서버 폴더에 저장된 사진을 찾습니다.
        response = send_from_directory(current_app.config["ITEM_UPLOAD_DIR"], filename, max_age=86400)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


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
    province, district, category = _text("province", 30), _text("district", 50), _text("category", 30)
    keyword = _text("keyword", 50)
    if None in (province, district, category, keyword):
        return _error(400, "INVALID_FILTER", "필터 값이 너무 길어요.")
    start, end = _date("startDate"), _date("endDate")
    if start is None or end is None:
        return _error(400, "INVALID_DATE", "날짜 형식이 올바르지 않아요.")
    if start and end and start > end:
        return _error(400, "INVALID_DATE_RANGE", "종료일은 시작일과 같거나 이후여야 해요.")

    bbox_keys = ("minLat", "maxLat", "minLng", "maxLng")
    bbox = None
    if any(request.args.get(key) for key in bbox_keys):
        min_lat, max_lat = (_number(request.args.get(k), -90, 90) for k in bbox_keys[:2])
        min_lng, max_lng = (_number(request.args.get(k), -180, 180) for k in bbox_keys[2:])
        if None in (min_lat, max_lat, min_lng, max_lng) or min_lat > max_lat or min_lng > max_lng:
            return _error(400, "INVALID_BOUNDS", "지도 범위가 올바르지 않아요.")
        bbox = (min_lat, max_lat, min_lng, max_lng)

    filters = ItemFilters(province=province, district=district, category=category,
                          start=start or None, end=end or None, report_type=item_type,
                          keyword=keyword, bbox=bbox)
    items = current_app.extensions["found_item_repository"].search(filters)
    return jsonify(items=[{**item.to_public_dict(), "type": item.report_type} for item in items])


@bp.get("/filters")
def filters():
    pairs = current_app.extensions["found_item_repository"].regions()
    regions: dict[str, list[str]] = {}
    for province, district in pairs:
        districts = regions.setdefault(province, [])
        if district and district not in districts:
            districts.append(district)
    return jsonify(regions=regions, categories=CATEGORIES)
