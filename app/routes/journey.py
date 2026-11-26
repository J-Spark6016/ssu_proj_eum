"""이동 경로 API (/api/routes). 저장·조회·삭제는 로그인이 필요하고, 경로 주변 습득물 매칭은 로그인 없이도 쓸 수 있습니다.

  GET    /api/routes                       내 경로 목록        → { routes: [요약] }
  POST   /api/routes                       경로 저장           → 201 { route: 요약 }
  GET    /api/routes/<id>                  경로 하나(전체 데이터) → { route }
  DELETE /api/routes/<id>                  경로 삭제           → { ok: true }
  GET    /api/routes/<id>/matches?radius=  저장된 경로 주변 습득물 → { radius, items }
  POST   /api/routes/matches               저장하지 않은 경로 주변 습득물 → { radius, items }

실패 응답: { "code", "message" }
"""
from flask import Blueprint, current_app, jsonify, request

from ..repositories.user_repository import UserRepositoryTimeoutError
from ..repositories.mysql_item_repository import ItemRepositoryError
from ..services.match_service import DEFAULT_RADIUS_M, MAX_RADIUS_M, MIN_RADIUS_M, match_items
from ..services.route_service import RouteError, RouteService, normalize_route_data
from .auth import session_user

bp = Blueprint("journey", __name__, url_prefix="/api/routes")

MAX_BODY_BYTES = 3 * 1024 * 1024


def _service() -> RouteService:
    return current_app.extensions["route_service"]


def _error(status: int, code: str, message: str):
    return jsonify(code=code, message=message), status


def _user_id() -> int:
    user = session_user()
    if user is None:
        raise RouteError(401, "NOT_LOGGED_IN", "로그인이 필요합니다.")
    return user.id


def _json_body() -> dict:
    if request.content_length and request.content_length > MAX_BODY_BYTES:
        raise RouteError(413, "ROUTE_TOO_LARGE", "경로가 너무 길어요. 기간을 줄여서 다시 시도해주세요.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise RouteError(400, "INVALID_ROUTE", "경로 데이터 형식이 올바르지 않아요.")
    return data


def _radius(raw) -> float:
    try:
        radius = float(raw) if raw is not None else DEFAULT_RADIUS_M
    except (TypeError, ValueError):
        radius = float("nan")
    if not (MIN_RADIUS_M <= radius <= MAX_RADIUS_M):
        raise RouteError(400, "INVALID_RADIUS", f"반경은 {MIN_RADIUS_M}~{MAX_RADIUS_M}m 사이로 입력해주세요.")
    return radius


def _matches_response(data: dict, radius: float):
    repo = current_app.extensions["found_item_repository"]
    return jsonify(radius=radius, items=match_items(data, repo, radius))


@bp.errorhandler(RouteError)
def handle_route_error(error: RouteError):
    return _error(error.status, error.code, error.message)


@bp.errorhandler(UserRepositoryTimeoutError)
def handle_db_timeout(_detail: UserRepositoryTimeoutError):
    current_app.logger.warning("Route database timed out in %s", request.endpoint)
    return _error(503, "DB_TIMEOUT", "데이터베이스 응답이 늦어지고 있어요. 잠시 후 다시 시도해주세요.")


@bp.errorhandler(ItemRepositoryError)
def handle_item_database_error(_detail: ItemRepositoryError):
    current_app.logger.warning("Found item database request failed in %s", request.endpoint)
    return _error(503, "DB_UNAVAILABLE", "습득물 DB에 연결하지 못했어요. 잠시 후 다시 시도해주세요.")


@bp.get("")
def list_routes():
    routes = _service().list(_user_id())
    return jsonify(routes=[r.to_summary_dict() for r in routes])


@bp.post("")
def save_route():
    user_id = _user_id()
    route = _service().save(user_id, _json_body())
    return jsonify(route=route.to_summary_dict()), 201


@bp.post("/matches")
def match_unsaved_route():
    body = _json_body()
    radius = _radius(body.get("radius"))
    return _matches_response(normalize_route_data(body), radius)


@bp.get("/<int:route_id>")
def get_route(route_id: int):
    return jsonify(route=_service().get(_user_id(), route_id).to_full_dict())


@bp.delete("/<int:route_id>")
def delete_route(route_id: int):
    _service().delete(_user_id(), route_id)
    return jsonify(ok=True)


@bp.get("/<int:route_id>/matches")
def match_saved_route(route_id: int):
    radius = _radius(request.args.get("radius"))
    route = _service().get(_user_id(), route_id)
    return _matches_response(route.data, radius)
