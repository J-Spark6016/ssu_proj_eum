"""이동 경로 입력 검사와 저장 로직."""
from __future__ import annotations

import math

from ..repositories.route_repository import Route, RouteRepository

MAX_ROUTES_PER_USER = 20
MAX_POINTS = 20000        # 경로(paths)의 전체 점 수
MAX_SEGMENTS = 5000       # paths, activities 각각의 구간 수
MAX_VISITS = 500
MAX_NAME_LENGTH = 50
DEFAULT_NAME = "이동 경로"


class RouteError(Exception):
    """화면에 그대로 보여줄 수 있는 경로 오류."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _invalid(message: str = "경로 데이터 형식이 올바르지 않아요.") -> RouteError:
    return RouteError(400, "INVALID_ROUTE", message)


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _time(value):
    if value is None:
        return None
    if not _is_num(value) or value < 0:
        raise _invalid()
    return int(value)


def _coord(lat, lng) -> tuple[float, float]:
    if not (_is_num(lat) and _is_num(lng) and -90 <= lat <= 90 and -180 <= lng <= 180):
        raise _invalid()
    return round(float(lat), 5), round(float(lng), 5)  # 소수 5자리 ≈ 1m. 용량을 줄입니다.


def _point(raw) -> list:
    if not isinstance(raw, (list, tuple)) or len(raw) not in (2, 3):
        raise _invalid()
    lat, lng = _coord(raw[0], raw[1])
    return [lat, lng, _time(raw[2]) if len(raw) == 3 else None]


def normalize_route_data(payload: dict) -> dict:
    """paths/activities/visits를 검사하고 정리해 저장 형식으로 돌려줍니다."""
    paths_in = payload.get("paths", [])
    activities_in = payload.get("activities", [])
    visits_in = payload.get("visits", [])
    if not all(isinstance(x, list) for x in (paths_in, activities_in, visits_in)):
        raise _invalid()
    if len(paths_in) > MAX_SEGMENTS or len(activities_in) > MAX_SEGMENTS or len(visits_in) > MAX_VISITS:
        raise RouteError(413, "ROUTE_TOO_LARGE", "경로가 너무 길어요. 기간을 줄여서 다시 시도해주세요.")

    total = 0
    paths = []
    for seg in paths_in:
        if not isinstance(seg, list) or len(seg) < 2:
            raise _invalid()
        total += len(seg)
        if total > MAX_POINTS:
            raise RouteError(413, "ROUTE_TOO_LARGE", "경로가 너무 길어요. 기간을 줄여서 다시 시도해주세요.")
        paths.append([_point(p) for p in seg])

    activities = []
    for act in activities_in:
        if not isinstance(act, dict) or not isinstance(act.get("points"), list) or len(act["points"]) != 2:
            raise _invalid()
        mode = act.get("mode")
        if mode is not None and (not isinstance(mode, str) or len(mode) > 40):
            raise _invalid()
        activities.append({"mode": mode, "points": [_point(p) for p in act["points"]]})

    visits = []
    for v in visits_in:
        if not isinstance(v, dict):
            raise _invalid()
        lat, lng = _coord(v.get("lat"), v.get("lng"))
        kind = v.get("type")
        if kind is not None and (not isinstance(kind, str) or len(kind) > 40):
            raise _invalid()
        visits.append({"lat": lat, "lng": lng, "start": _time(v.get("start")), "end": _time(v.get("end")), "type": kind})

    if not (paths or activities or visits):
        raise RouteError(400, "EMPTY_ROUTE", "저장할 경로가 비어 있어요.")
    return {"paths": paths, "activities": activities, "visits": visits}


class RouteService:
    def __init__(self, routes: RouteRepository) -> None:
        self.routes = routes

    def save(self, user_id: int, payload: dict) -> Route:
        data = normalize_route_data(payload)

        name = payload.get("name")
        name = name.strip() if isinstance(name, str) else ""
        if len(name) > MAX_NAME_LENGTH:
            raise _invalid(f"경로 이름은 {MAX_NAME_LENGTH}자 이내로 입력해주세요.")

        start, end = payload.get("rangeStart"), payload.get("rangeEnd")
        if not (_is_int(start) and _is_int(end) and 0 < start <= end):
            raise _invalid("경로 기간이 올바르지 않아요.")

        if len(self.routes.list_summaries(user_id)) >= MAX_ROUTES_PER_USER:
            raise RouteError(409, "TOO_MANY_ROUTES", f"저장할 수 있는 경로는 최대 {MAX_ROUTES_PER_USER}개예요. 기존 경로를 삭제해주세요.")

        return self.routes.create(user_id, name or DEFAULT_NAME, start, end, data)

    def list(self, user_id: int) -> list[Route]:
        return self.routes.list_summaries(user_id)

    def get(self, user_id: int, route_id: int) -> Route:
        route = self.routes.find(user_id, route_id)
        if route is None:
            raise RouteError(404, "ROUTE_NOT_FOUND", "경로를 찾을 수 없어요.")
        return route

    def delete(self, user_id: int, route_id: int) -> None:
        if not self.routes.delete(user_id, route_id):
            raise RouteError(404, "ROUTE_NOT_FOUND", "경로를 찾을 수 없어요.")
