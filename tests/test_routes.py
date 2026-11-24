"""이동 경로 저장·조회·삭제 및 경로 주변 습득물 매칭 API 테스트. 실행: python -m pytest"""
from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.repositories.mysql_item_repository import ItemRepositoryError

KST = timezone(timedelta(hours=9))


def ms(month, day, hour, minute):
    return int(datetime(2026, month, day, hour, minute, tzinfo=KST).timestamp() * 1000)


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SEED_TEST_USERS": True,
        "SEED_SAMPLE_ITEMS": True,
        "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": "",
    })
    return app.test_client()


def login(client, login_id="test1234", password="test1234!"):
    res = client.post("/api/auth/login", json={"loginId": login_id, "password": password})
    assert res.status_code == 200
    return client


def test_route_matching_handles_found_item_database_failure(client, monkeypatch):
    def unavailable(*_bounds):
        raise ItemRepositoryError()

    monkeypatch.setattr(client.application.extensions["found_item_repository"], "list_in_bbox", unavailable)
    response = client.post("/api/routes/matches", json={
        "visits": [{"lat": 37.5, "lng": 126.9, "start": None, "end": None}], "radius": 300,
    })
    assert response.status_code == 503
    assert response.get_json()["code"] == "DB_UNAVAILABLE"


def sample_route(**overrides):
    """11/10 흑석역 → 노량진역으로 이동한 뒤 노량진역에서 14:15~15:45에 머문 경로."""
    route = {
        "name": "노량진 가던 길",
        "rangeStart": ms(11, 10, 0, 0),
        "rangeEnd": ms(11, 10, 23, 59),
        "paths": [[[37.5088, 126.9636, ms(11, 10, 13, 55)], [37.5133, 126.9425, ms(11, 10, 14, 15)]]],
        "activities": [],
        "visits": [{"lat": 37.5133, "lng": 126.9425, "start": ms(11, 10, 14, 15), "end": ms(11, 10, 15, 45), "type": "UNKNOWN"}],
    }
    route.update(overrides)
    return route


def titles(res):
    return {item["title"] for item in res.get_json()["items"]}


# ── 저장·조회·삭제 ───────────────────────────────────────────
def test_routes_require_login(client):
    assert client.get("/api/routes").status_code == 401
    assert client.post("/api/routes", json=sample_route()).status_code == 401
    assert client.get("/api/routes/1").status_code == 401
    assert client.delete("/api/routes/1").status_code == 401
    assert client.get("/api/routes/1/matches").status_code == 401


def test_save_list_get_delete(client):
    login(client)
    res = client.post("/api/routes", json=sample_route())
    assert res.status_code == 201
    saved = res.get_json()["route"]
    assert saved["name"] == "노량진 가던 길" and saved["id"] == 1
    assert "paths" not in saved  # 요약에는 경로 데이터가 없다

    listing = client.get("/api/routes").get_json()["routes"]
    assert [r["id"] for r in listing] == [1]

    full = client.get("/api/routes/1").get_json()["route"]
    assert full["paths"][0][1] == [37.5133, 126.9425, ms(11, 10, 14, 15)]
    assert full["visits"][0]["type"] == "UNKNOWN"

    assert client.delete("/api/routes/1").status_code == 200
    assert client.get("/api/routes/1").status_code == 404
    assert client.get("/api/routes").get_json()["routes"] == []


def test_default_name_and_rounding(client):
    login(client)
    payload = sample_route(name="  ")
    payload["paths"] = [[[37.512345678, 126.939387654, None], [37.5, 126.9, None]]]
    saved = client.post("/api/routes", json=payload).get_json()["route"]
    assert saved["name"] == "이동 경로"
    assert client.get(f"/api/routes/{saved['id']}").get_json()["route"]["paths"][0][0] == [37.51235, 126.93939, None]


def test_users_cannot_see_each_others_routes(client):
    login(client)
    client.post("/api/routes", json=sample_route())
    client.post("/api/auth/logout")

    client.post("/api/auth/signup", json={"loginId": "other1234", "password": "other1234!"})
    login(client, "other1234", "other1234!")
    assert client.get("/api/routes").get_json()["routes"] == []
    assert client.get("/api/routes/1").status_code == 404
    assert client.delete("/api/routes/1").status_code == 404
    assert client.get("/api/routes/1/matches").status_code == 404

    client.post("/api/auth/logout")
    login(client)
    assert client.get("/api/routes/1").status_code == 200  # 원래 주인의 경로는 그대로


@pytest.mark.parametrize("mutate", [
    lambda r: r.update(paths="x"),
    lambda r: r.update(paths=[[[37.5, 126.9, None]]]),                      # 한 점짜리 구간
    lambda r: r.update(paths=[[[91, 126.9, None], [37.5, 126.9, None]]]),    # 위도 범위 밖
    lambda r: r.update(paths=[[["a", 126.9, None], [37.5, 126.9, None]]]),
    lambda r: r.update(activities=[{"mode": "WALKING", "points": [[37.5, 126.9, None]]}]),
    lambda r: r.update(visits=[{"lat": 37.5, "lng": 999, "start": None, "end": None}]),
    lambda r: r.update(rangeStart=5, rangeEnd=1),
    lambda r: r.update(rangeStart="1", rangeEnd=2),
    lambda r: r.update(name="가" * 51),
    lambda r: r.update(paths=[], activities=[], visits=[]),
])
def test_invalid_payloads_are_rejected(client, mutate):
    login(client)
    payload = sample_route()
    mutate(payload)
    res = client.post("/api/routes", json=payload)
    assert res.status_code == 400
    assert res.get_json()["code"] in ("INVALID_ROUTE", "EMPTY_ROUTE")


def test_not_json_is_rejected(client):
    login(client)
    assert client.post("/api/routes", data="nope").status_code == 400


def test_too_many_points_is_rejected(client):
    login(client)
    seg = [[37.5, 126.9 + i * 1e-5, None] for i in range(2500)]
    res = client.post("/api/routes", json=sample_route(paths=[seg] * 9))  # 22,500점
    assert res.status_code == 413
    assert res.get_json()["code"] == "ROUTE_TOO_LARGE"


def test_route_count_limit(client):
    login(client)
    for _ in range(20):
        assert client.post("/api/routes", json=sample_route()).status_code == 201
    res = client.post("/api/routes", json=sample_route())
    assert res.status_code == 409 and res.get_json()["code"] == "TOO_MANY_ROUTES"


# ── 경로 주변 습득물 매칭 ───────────────────────────────────────
def test_matches_unsaved_route_without_login(client):
    res = client.post("/api/routes/matches", json=sample_route())
    assert res.status_code == 200
    names = titles(res)
    assert "검정 가죽 지갑" in names          # 노량진역 방문 중 근처에서 습득
    assert "파란색 장우산" in names           # 흑석역 근처, 지나간 뒤 습득
    assert "검은 뿔테 안경" not in names      # 강남: 멀다
    assert "노트북 파우치" not in names       # 홍대: 멀다
    assert "하늘색 텀블러" not in names       # 경로를 지나가기 전에 습득됨 (11/9)
    assert "열쇠 꾸러미" not in names         # 기본 반경 300m 밖


def test_matches_sorted_by_distance_and_have_fields(client):
    items = client.post("/api/routes/matches", json=sample_route()).get_json()["items"]
    distances = [i["distanceM"] for i in items]
    assert distances == sorted(distances)
    first = items[0]
    for key in ("id", "title", "category", "status", "placeName", "lat", "lng", "foundAt", "distanceM", "passedAtMs"):
        assert key in first


def test_radius_changes_results(client):
    wide = client.post("/api/routes/matches", json=sample_route(radius=700))
    assert "열쇠 꾸러미" in titles(wide)
    narrow = client.post("/api/routes/matches", json=sample_route(radius=50))
    assert "열쇠 꾸러미" not in titles(narrow)


def test_item_found_before_user_passed_is_excluded(client):
    # 같은 장소지만 사용자가 11/12에 지나갔다면 11/10 15:10에 습득된 지갑은 해당 없음
    route = sample_route(
        paths=[[[37.5088, 126.9636, ms(11, 12, 13, 55)], [37.5133, 126.9425, ms(11, 12, 14, 15)]]],
        visits=[{"lat": 37.5133, "lng": 126.9425, "start": ms(11, 12, 14, 15), "end": ms(11, 12, 15, 45), "type": None}],
    )
    assert "검정 가죽 지갑" not in titles(client.post("/api/routes/matches", json=route))


def test_line_segment_matches_between_endpoints(client):
    # 동서로 긴 직선(위도 37.51, 경도 126.93~126.97). 두 끝점은 3km 넘게 떨어져 있지만
    # 흑석역 우산(37.5090, 126.9632)은 선 바로 옆(약 110m)이라 잡혀야 한다.
    route = sample_route(
        paths=[], visits=[],
        activities=[{"mode": "IN_PASSENGER_VEHICLE", "points": [[37.5100, 126.9300, ms(11, 10, 9, 0)], [37.5100, 126.9700, ms(11, 10, 9, 30)]]}],
    )
    items = client.post("/api/routes/matches", json=route).get_json()["items"]
    umbrella = next(i for i in items if i["title"] == "파란색 장우산")
    assert 80 <= umbrella["distanceM"] <= 140


@pytest.mark.parametrize("radius", [0, 10, 99999, "abc", -5])
def test_invalid_radius(client, radius):
    res = client.post("/api/routes/matches", json=sample_route(radius=radius))
    assert res.status_code == 400 and res.get_json()["code"] == "INVALID_RADIUS"


def test_matches_for_saved_route(client):
    login(client)
    client.post("/api/routes", json=sample_route())
    res = client.get("/api/routes/1/matches?radius=300")
    assert res.status_code == 200
    assert "검정 가죽 지갑" in titles(res)
    assert client.get("/api/routes/1/matches?radius=5").status_code == 400
    assert "열쇠 꾸러미" in titles(client.get("/api/routes/1/matches?radius=700"))
