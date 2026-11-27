"""이동 경로 모델, 저장소 인터페이스 및 로컬 개발용 메모리 저장소."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from threading import Lock


@dataclass
class Route:
    id: int
    user_id: int
    name: str
    range_start: int  # 경로 기간 시작 (epoch ms)
    range_end: int    # 경로 기간 끝 (epoch ms)
    # {"paths": [[[lat, lng, t], ...]], "activities": [{"mode", "points"}], "visits": [{"lat", "lng", "start", "end", "type"}]}
    # 목록용 조회(list_summaries)에서는 비어 있을 수 있습니다.
    data: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)

    def to_summary_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "rangeStart": self.range_start,
            "rangeEnd": self.range_end,
            "createdAt": self.created_at.isoformat(timespec="seconds"),
        }

    def to_full_dict(self) -> dict:
        return {**self.to_summary_dict(), **self.data}


class RouteRepository(ABC):
    """모든 조회·삭제는 user_id로 소유자를 확인합니다. 남의 경로는 없는 것처럼 취급합니다."""

    @abstractmethod
    def create(self, user_id: int, name: str, range_start: int, range_end: int, data: dict) -> Route: ...

    @abstractmethod
    def list_summaries(self, user_id: int) -> list[Route]:
        """최신순 목록. data는 채우지 않아도 됩니다."""

    @abstractmethod
    def find(self, user_id: int, route_id: int) -> Route | None: ...

    @abstractmethod
    def delete(self, user_id: int, route_id: int) -> bool: ...


class MemoryRouteRepository(RouteRepository):
    """서버 메모리에 경로를 보관합니다. 서버를 재시작하면 사라집니다."""

    def __init__(self) -> None:
        self._routes: dict[int, Route] = {}
        self._next_id = 1
        self._lock = Lock()

    def create(self, user_id, name, range_start, range_end, data) -> Route:
        with self._lock:
            route = Route(self._next_id, user_id, name, range_start, range_end, data)
            self._routes[route.id] = route
            self._next_id += 1
            return route

    def list_summaries(self, user_id) -> list[Route]:
        mine = [r for r in self._routes.values() if r.user_id == user_id]
        return sorted(mine, key=lambda r: r.id, reverse=True)

    def find(self, user_id, route_id) -> Route | None:
        route = self._routes.get(route_id)
        return route if route and route.user_id == user_id else None

    def delete(self, user_id, route_id) -> bool:
        with self._lock:
            if self.find(user_id, route_id) is None:
                return False
            del self._routes[route_id]
            return True

    def delete_all_for_user(self, user_id):
        with self._lock:
            for route_id in [r.id for r in self._routes.values() if r.user_id == user_id]:
                del self._routes[route_id]
