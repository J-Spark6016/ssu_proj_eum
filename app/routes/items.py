"""분실·습득물 API (/api/items). 등록 및 등록 확인은 로그인이 필요합니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, province, district, lat, lng, foundAt, foundAtMs, distanceM}] }
  GET /api/items?keyword=&type=&province=&district=&category=&startDate=&endDate=   목록 화면 검색 (발생일 최신순, 최대 200건)
      → { items: [...] }   type: "" 전체 / "found" 습득물 / "lost" 분실물
  GET /api/items/filters  필터 선택지 → { regions: {시·도: [시·군·구, ...]}, categories: [...] }
  POST /api/items                        multipart 등록 → 201 {item}
  GET /api/items/<id>                    작성자의 등록 확인 → {item}
  GET /api/items/public/<id>             공개 물품 상세 → {item}
  GET /api/items/photos/<filename>       업로드 사진
  GET /api/items?mine=1                  작성자의 등록 목록
  GET /api/items/<id>/edit               작성자의 수정 양식 값과 변경 확인값
  PATCH /api/items/<id>                  작성자의 multipart 수정
  POST /api/items/<id>/resolve           작성자의 반환·찾기 완료 처리
  DELETE /api/items/<id>                 작성자의 게시글 삭제
  GET, POST /api/items/<id>/inquiries    참여자 문의 조회 및 문의 보내기
  POST /api/items/<id>/inquiries/<inquiry_id>/reply  작성자의 문의 답변

실패 응답: { "code", "message" }
"""
import math
from datetime import date

from flask import Blueprint, Response, abort, current_app, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

from ..repositories.found_item_repository import ItemFilters
from ..repositories.mysql_item_repository import ItemRepositoryError
from ..repositories.user_repository import UserRepositoryTimeoutError
from ..services.item_service import CATEGORIES, PHOTO_NAME_PATTERN, ItemError
from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items
from ..services.public_items import SEOUL_NAME, SEOUL_SOURCE, PublicDataError, PublicDataNotConfigured
from .auth import session_user

bp = Blueprint("items", __name__, url_prefix="/api/items")

ITEM_TYPES = ("", "found", "lost")
SORT_ORDERS = ("latest", "oldest", "name")


def _user_id():
    user = session_user()
    if user is None:
        raise ItemError(401, "NOT_LOGGED_IN", "로그인 후 등록해 주세요.")
    return user.id


@bp.errorhandler(ItemError)
def handle_item_error(error):
    return jsonify(code=error.code, message=error.message, field=error.field), error.status


@bp.errorhandler(ItemRepositoryError)
@bp.errorhandler(UserRepositoryTimeoutError)
def handle_item_database_error(error):
    current_app.logger.warning("Item database request failed in %s: errno=%s", request.endpoint, getattr(error, "errno", None))
    if request.method == "POST":
        return _error(503, "DB_UNAVAILABLE", "DB 응답을 확인하지 못했어요. 잠시 후 같은 화면에서 다시 시도해 주세요.")
    if isinstance(error, UserRepositoryTimeoutError) or error.timed_out:
        return _error(503, "DB_TIMEOUT", "데이터베이스 응답이 늦어지고 있어요. 잠시 후 다시 시도해 주세요.")
    return _error(503, "DB_UNAVAILABLE", "데이터베이스 응답을 확인하지 못했어요. 잠시 후 다시 시도해 주세요.")


@bp.errorhandler(RequestEntityTooLarge)
def handle_item_too_large(error):
    return _error(413, "UPLOAD_TOO_LARGE", "사진은 최대 5장, 한 장당 10MB까지 등록할 수 있어요.")


def _check_origin():
    if request.headers.get("X-Requested-With") != "XMLHttpRequest":
        raise ItemError(403, "INVALID_ORIGIN", "물품 화면에서 다시 요청해 주세요.")
    origin = request.headers.get("Origin")
    if origin and origin != request.host_url.rstrip("/"):
        raise ItemError(403, "INVALID_ORIGIN", "물품 화면에서 다시 요청해 주세요.")


@bp.post("")
def register_item():
    _check_origin()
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


@bp.get("/<int:item_id>/edit")
def editable_item(item_id):
    item = current_app.extensions["item_service"].editable(_user_id(), item_id)
    response = jsonify(item=item)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.patch("/<int:item_id>")
def edit_item(item_id):
    _check_origin()
    user_id = _user_id()
    if request.mimetype != "multipart/form-data":
        return _error(415, "INVALID_CONTENT_TYPE", "물품 정보는 폼 형식으로 보내주세요.")
    try:
        current_app.extensions["item_service"].edit(user_id, item_id, request.form, request.files.getlist("photos"))
    except OSError:
        current_app.logger.warning("Item photo storage is unavailable")
        return _error(503, "PHOTO_STORAGE_UNAVAILABLE", "사진을 저장하지 못했어요. 잠시 후 다시 시도해 주세요.")
    return jsonify(ok=True)


@bp.post("/<int:item_id>/resolve")
def resolve_item(item_id):
    _check_origin()
    return jsonify(status=current_app.extensions["item_service"].resolve(_user_id(), item_id))


@bp.delete("/<int:item_id>")
def remove_item(item_id):
    _check_origin()
    current_app.extensions["item_service"].remove(_user_id(), item_id)
    return jsonify(ok=True)


@bp.get("/inquiries/mine")
def my_inquiries():
    response = jsonify(inquiries=current_app.extensions["item_service"].my_inquiries(_user_id()))
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/<int:item_id>/inquiries")
def list_inquiries(item_id):
    response = jsonify(**current_app.extensions["item_service"].inquiries(_user_id(), item_id))
    response.headers["Cache-Control"] = "no-store"
    return response


def _message():
    data = request.get_json(silent=True)
    message = data.get("message") if isinstance(data, dict) else None
    if not isinstance(message, str) or not 1 <= len(message.strip()) <= 500:
        raise ItemError(400, "INVALID_MESSAGE", "메시지는 1~500자로 입력해 주세요.")
    return message.strip()


@bp.post("/<int:item_id>/inquiries")
def send_inquiry(item_id):
    _check_origin()
    current_app.extensions["item_service"].inquire(_user_id(), item_id, _message())
    return jsonify(ok=True), 201


@bp.post("/<int:item_id>/inquiries/<int:inquiry_id>/reply")
def reply_to_inquiry(item_id, inquiry_id):
    _check_origin()
    current_app.extensions["item_service"].reply(_user_id(), item_id, inquiry_id, _message())
    return jsonify(ok=True)


@bp.get("/public/<int:item_id>")
def public_detail(item_id):
    item = current_app.extensions["found_item_repository"].public_detail(item_id)
    if item is None:
        return _error(404, "ITEM_NOT_FOUND", "물품을 찾을 수 없어요.")
    return jsonify(item=item)


@bp.get("/photos/<filename>")
def item_photo(filename):
    if not PHOTO_NAME_PATTERN.fullmatch(filename):
        abort(404)
    stored = current_app.extensions["item_service"].photo(filename)
    if stored is None:
        abort(404)
    content_type, data = stored
    response = Response(data, mimetype=content_type)
    response.headers["Cache-Control"] = "public, max-age=86400"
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


def _bounds():
    fields = ("south", "north", "west", "east")
    if not any(field in request.args for field in fields):
        fields = ("minLat", "maxLat", "minLng", "maxLng")
        if not any(field in request.args for field in fields):
            return None
    bounds = tuple(_number(request.args.get(field), -limit, limit)
                   for field, limit in zip(fields, (90, 90, 180, 180)))
    if None in bounds or bounds[0] > bounds[1]:
        raise ItemError(400, "INVALID_BOUNDS", "지도 범위가 올바르지 않아요.")
    return bounds


@bp.get("")
def search():
    sort = request.args.get("sort", "latest")
    if sort not in SORT_ORDERS:
        return _error(400, "INVALID_SORT", "정렬 기준을 확인해 주세요.")
    item_type = request.args.get("type", "")
    if item_type not in ITEM_TYPES:
        return _error(400, "INVALID_TYPE", "물품 유형이 올바르지 않아요.")
    province, district, category = _text("province", 30), _text("district", 50), _text("category", 30)
    keyword = _text("keyword", 100)
    if None in (province, district, category, keyword):
        return _error(400, "INVALID_FILTER", "필터 값이 너무 길어요.")
    start, end = _date("startDate"), _date("endDate")
    if start is None or end is None:
        return _error(400, "INVALID_DATE", "날짜 형식이 올바르지 않아요.")
    if start and end and start > end:
        return _error(400, "INVALID_DATE_RANGE", "종료일은 시작일과 같거나 이후여야 해요.")

    filters = ItemFilters(province=province, district=district, category=category, start=start or None,
                          end=end or None, report_type=item_type, terms=tuple(keyword.split()), bounds=_bounds(),
                          active_only=request.args.get("active") == "1", sort=sort)
    mine = request.args.get("mine") == "1"
    if mine:
        items = current_app.extensions["item_service"].list_owned(_user_id(), filters)
    else:
        items = current_app.extensions["found_item_repository"].search(filters)
    response = jsonify(items=[{**item.to_public_dict(), "type": item.report_type, "locationDetail": item.location_detail}
                              for item in items])
    if mine:
        response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/public-feed")
def public_feed():
    if request.args.get("source", SEOUL_SOURCE) != SEOUL_SOURCE:
        return _error(400, "INVALID_SOURCE", "서울시 대중교통 습득물만 조회할 수 있어요.")
    sort = request.args.get("sort", "latest")
    if sort not in SORT_ORDERS:
        return _error(400, "INVALID_SORT", "정렬 기준을 확인해 주세요.")
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 0
    if not 1 <= page <= 1000:
        return _error(400, "INVALID_PAGE", "페이지 번호를 확인해 주세요.")
    keyword = _text("keyword", 100)
    if keyword is None:
        return _error(400, "INVALID_FILTER", "검색어는 100자 이내로 입력해 주세요.")
    start, end = _date("startDate"), _date("endDate")
    if start is None or end is None or start and end and start > end:
        return _error(400, "INVALID_DATE_RANGE", "검색 기간을 확인해 주세요.")

    service = current_app.extensions["public_item_service"]
    on_map = request.args.get("view") == "map"
    start = start.isoformat() if start else ""
    end = end.isoformat() if end else ""
    try:
        if "item" in request.args:
            item = service.get(request.args["item"])
            if item is None:
                return _error(404, "ITEM_NOT_FOUND", "현재 서울시 자료에서 이 물품을 찾을 수 없어요.")
            result = {"item": item}
        elif on_map:
            result = service.map_list(start, end, _bounds())
        else:
            result = service.list(page, keyword, start, end, sort)
    except PublicDataNotConfigured:
        return _error(503, "PUBLIC_SOURCE_NOT_CONFIGURED", "SEOUL_OPEN_DATA_KEY에 서울 열린데이터광장에서 발급받은 인증키를 입력해 주세요.")
    except PublicDataError:
        return _error(502, "PUBLIC_SOURCE_UNAVAILABLE", f"{SEOUL_NAME} 데이터를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.")
    response = jsonify(**result)
    if on_map:
        response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/filters")
def filters():
    pairs = current_app.extensions["found_item_repository"].regions()
    regions: dict[str, list[str]] = {}
    for province, district in pairs:
        districts = regions.setdefault(province, [])
        if district and district not in districts:
            districts.append(district)
    return jsonify(regions=regions, categories=CATEGORIES)
