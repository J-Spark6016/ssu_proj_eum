"""습득물 API (/api/items). 로그인 없이 쓸 수 있습니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, province, district, lat, lng, foundAt, foundAtMs, distanceM}] }
  GET /api/items?keyword=&type=&province=&district=&category=&startDate=&endDate=   목록·검색 화면 (습득일 최신순, 최대 200건)
      keyword: 띄어쓰기로 나눈 단어가 모두 물품명·분류·보관 장소에 들어 있는 물건 (예: "검정 지갑")
      → { items: [...] }   type: "" 전체(습득·분실을 날짜 최신순으로 합침) / "found" 습득물 / "lost" 분실물
      습득물: {..., type: "found", foundAt, foundAtMs, hasTime, foundPlace, photoUrl}
      분실물: {id, type: "lost", title, category, status, placeName(분실 장소), province, district,
              lat, lng, lostAt, lostAtMs, hasTime, photoUrl}
  GET /api/items/filters  필터 선택지 → { regions: {시·도: [시·군·구, ...]}, categories: [...] }

  POST /api/items/found   습득물 등록 (로그인 필요, multipart/form-data) → 201 { item: {..., registrationNumber} }
  POST /api/items/lost    분실물 등록 (로그인 필요, multipart/form-data) → 201 { item: {..., registrationNumber} }
      필드 이름은 등록 화면 input의 name과 같습니다. 사진은 photos(최대 5장), 좌표는 lat/lng(선택).
      입력 오류: 400 { code: "INVALID_FIELD", field: "<input id>", message }
  GET /api/items/photos/<id>  사진 파일

실패 응답: { "code", "message" }
"""
import math
from datetime import date

from flask import Blueprint, current_app, jsonify, request, session

from ..repositories.found_item_repository import ItemFilters
from ..repositories.user_repository import UserRepositoryTimeoutError
from ..services.item_registration import CATEGORIES, RegistrationError, parse_found, parse_lost, read_photos
from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items

bp = Blueprint("items", __name__, url_prefix="/api/items")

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
    keyword = _text("keyword", 50)
    if None in (province, district, category, keyword):
        return _error(400, "INVALID_FILTER", "필터 값이 너무 길어요.")
    start, end = _date("startDate"), _date("endDate")
    if start is None or end is None:
        return _error(400, "INVALID_DATE", "날짜 형식이 올바르지 않아요.")
    if start and end and start > end:
        return _error(400, "INVALID_DATE_RANGE", "종료일은 시작일과 같거나 이후여야 해요.")

    filters = ItemFilters(province=province, district=district, category=category,
                          start=start or None, end=end or None, keyword=keyword)
    try:
        found = [] if item_type == "lost" else current_app.extensions["found_item_repository"].search(filters)
        lost = [] if item_type == "found" else current_app.extensions["lost_item_repository"].search(filters)
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    items = sorted(found + lost, key=lambda i: i.occurred_at, reverse=True)[: filters.limit]
    # 분실물의 to_public_dict()에는 type: "lost"가 들어 있어 기본값 "found"를 덮어씁니다.
    return jsonify(items=[{"type": "found", **i.to_public_dict()} for i in items])


@bp.get("/filters")
def filters():
    try:
        pairs = sorted(set(current_app.extensions["found_item_repository"].regions())
                       | set(current_app.extensions["lost_item_repository"].regions()))
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    regions: dict[str, list[str]] = {}
    for province, district in pairs:
        districts = regions.setdefault(province, [])
        if district and district not in districts:
            districts.append(district)
    return jsonify(regions=regions, categories=CATEGORIES)


# ── 등록 ────────────────────────────────────────────────────

@bp.errorhandler(413)
def handle_too_large(_error_detail):
    return _error(413, "TOO_LARGE", "사진 용량이 너무 커요. 사진 수를 줄여서 다시 시도해 주세요.")


def _register(item_type: str):
    user_id = session.get("user_id")
    if user_id is None:
        return _error(401, "NOT_LOGGED_IN", "로그인 후 등록할 수 있어요.")
    parse = parse_found if item_type == "found" else parse_lost
    try:
        new = parse(request.form, user_id)
        photos = read_photos(request.files.getlist("photos"))
    except RegistrationError as error:
        return jsonify(code="INVALID_FIELD", field=error.field, message=error.message), error.status
    repository = current_app.extensions[f"{item_type}_item_repository"]
    try:
        item = repository.create(new, photos)
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    prefix = "F" if item_type == "found" else "L"
    return jsonify(item={**item.to_public_dict(), "type": item_type,
                         "registrationNumber": f"{prefix}-{item.id:06d}"}), 201


@bp.post("/found")
def register_found():
    return _register("found")


@bp.post("/lost")
def register_lost():
    return _register("lost")


@bp.get("/photos/<int:photo_id>")
def photo(photo_id: int):
    try:
        found = current_app.extensions["item_photo_repository"].get(photo_id)
    except UserRepositoryTimeoutError:
        return _error(503, "DB_TIMEOUT", "서버가 깨어나는 중이에요. 잠시 후 다시 시도해 주세요.")
    if found is None:
        return _error(404, "PHOTO_NOT_FOUND", "사진을 찾을 수 없어요.")
    response = current_app.response_class(found.data, mimetype=found.content_type)
    response.headers["Cache-Control"] = "public, max-age=86400"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
