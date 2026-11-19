"""분실·습득물 API (/api/items). 등록 및 등록 확인은 로그인이 필요합니다.

  GET /api/items/nearby?lat=&lng=&radius=  내 위치 주변 습득물 (반경 50~2000m, 기본 300m)
      → { radius, items: [{id, title, category, status, placeName, lat, lng, foundAt, foundAtMs, distanceM}] }

실패 응답: { "code", "message" }
  POST /api/items                        multipart 등록 → 201 {item}
  GET /api/items/<id>                    작성자의 등록 확인 → {item}
  GET /api/items/photos/<filename>       업로드 사진
"""
import math
import re

from flask import Blueprint, abort, current_app, jsonify, request, send_from_directory, session
from werkzeug.exceptions import RequestEntityTooLarge

from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items
from ..services.item_service import ItemError
from ..repositories.mysql_item_repository import ItemRepositoryError
from ..repositories.user_repository import UserRepositoryTimeoutError

bp = Blueprint("items", __name__, url_prefix="/api/items")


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
    current_app.logger.warning("Item database request failed in %s", request.endpoint)
    return _error(503, "DB_UNAVAILABLE", "DB 응답을 확인하지 못했어요. 잠시 후 같은 화면에서 다시 등록해 주세요.")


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
