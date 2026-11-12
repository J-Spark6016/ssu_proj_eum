"""이동 경로 주변의 습득물을 찾습니다.

조건: 습득물이 경로(선분·방문 지점)에서 radius_m 이내이고, 사용자가 그 근처를 지난 뒤에 습득된 것.
(사용자가 지나가기 전에 이미 습득된 물건은 그 사용자가 잃어버린 것일 수 없으므로 제외합니다.)
"""
from __future__ import annotations

import math

from ..repositories.found_item_repository import FoundItem, FoundItemRepository

METERS_PER_DEG = 111_320.0
MIN_RADIUS_M = 50
MAX_RADIUS_M = 2000
DEFAULT_RADIUS_M = 300


def _segments(data: dict):
    """(lat1, lng1, t1, lat2, lng2, t2) 선분 목록. 방문 지점은 길이 0인 선분으로 다룹니다."""
    for path in data.get("paths", []):
        for a, b in zip(path, path[1:]):
            yield a[0], a[1], a[2], b[0], b[1], b[2]
    for act in data.get("activities", []):
        a, b = act["points"]
        yield a[0], a[1], a[2], b[0], b[1], b[2]
    for v in data.get("visits", []):
        # 방문은 머문 시간 동안 어느 때든 잃어버릴 수 있으므로 도착 시각(start)을 기준으로 삼습니다.
        yield v["lat"], v["lng"], v["start"], v["lat"], v["lng"], v["start"]


def _bbox(data: dict) -> tuple[float, float, float, float] | None:
    lats, lngs = [], []
    for lat1, lng1, _t1, lat2, lng2, _t2 in _segments(data):
        lats += (lat1, lat2)
        lngs += (lng1, lng2)
    return (min(lats), max(lats), min(lngs), max(lngs)) if lats else None


def _distance_and_time(item: FoundItem, segments: list, radius_m: float):
    """경로에서 radius_m 이내이면서 습득 시각이 지나간 시각 이후인 가장 가까운 지점의 (거리 m, 지나간 시각 ms)."""
    kx = METERS_PER_DEG * math.cos(math.radians(item.lat))
    found_ms = item.found_at_ms
    best = None
    for lat1, lng1, t1, lat2, lng2, t2 in segments:
        ax, ay = (lng1 - item.lng) * kx, (lat1 - item.lat) * METERS_PER_DEG
        bx, by = (lng2 - item.lng) * kx, (lat2 - item.lat) * METERS_PER_DEG
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        u = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
        dist = math.hypot(ax + u * dx, ay + u * dy)
        if dist > radius_m or (best is not None and dist >= best[0]):
            continue
        if t1 is not None and t2 is not None:
            t = t1 + u * (t2 - t1)
        else:
            t = t1 if t1 is not None else t2
        if t is not None and found_ms < t:
            continue
        best = (dist, t)
    return best


def match_items(data: dict, repo: FoundItemRepository, radius_m: float) -> list[dict]:
    box = _bbox(data)
    if box is None:
        return []
    min_lat, max_lat, min_lng, max_lng = box
    pad_lat = radius_m / METERS_PER_DEG
    pad_lng = radius_m / (METERS_PER_DEG * math.cos(math.radians((min_lat + max_lat) / 2)))
    candidates = repo.list_in_bbox(min_lat - pad_lat, max_lat + pad_lat, min_lng - pad_lng, max_lng + pad_lng)

    segments = list(_segments(data))
    results = []
    for item in candidates:
        found = _distance_and_time(item, segments, radius_m)
        if found is None:
            continue
        dist, passed_ms = found
        results.append({**item.to_public_dict(), "distanceM": round(dist), "passedAtMs": None if passed_ms is None else int(passed_ms)})
    results.sort(key=lambda r: (r["distanceM"], -r["foundAtMs"]))
    return results
