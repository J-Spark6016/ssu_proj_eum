"""내 위치 주변 습득물 API 테스트. 실행: python -m pytest"""
import pytest

from app import create_app
from app.repositories.mysql_item_repository import ItemRepositoryError

NORYANGJIN = (37.5133, 126.9425)  # 노량진역


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True, "SEED_TEST_USERS": True, "SEED_SAMPLE_ITEMS": True,
        "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": "",
    })
    return app.test_client()


def nearby(client, lat=NORYANGJIN[0], lng=NORYANGJIN[1], **extra):
    params = {"lat": lat, "lng": lng, **extra}
    return client.get("/api/items/nearby", query_string=params)


def titles(res):
    return [i["title"] for i in res.get_json()["items"]]


def test_nearby_works_without_login_and_uses_default_radius(client):
    res = nearby(client)
    assert res.status_code == 200
    assert res.get_json()["radius"] == 300
    names = titles(res)
    assert "검정 가죽 지갑" in names
    assert "하늘색 텀블러" in names          # 지금 그 자리에 있는 물건이므로 습득 시각과 상관없이 보인다
    assert "검은 뿔테 안경" not in names      # 강남 — 멀다
    assert "열쇠 꾸러미" not in names         # 약 540m


def test_nearby_sorted_by_distance_with_fields(client):
    items = nearby(client).get_json()["items"]
    assert [i["distanceM"] for i in items] == sorted(i["distanceM"] for i in items)
    for key in ("id", "title", "category", "status", "placeName", "lat", "lng", "foundAt", "foundAtMs", "distanceM"):
        assert key in items[0]


def test_nearby_radius(client):
    assert "열쇠 꾸러미" in titles(nearby(client, radius=700))
    assert titles(nearby(client, radius=50)) != titles(nearby(client, radius=2000))


def test_nearby_far_from_everything_is_empty(client):
    assert nearby(client, lat=35.1796, lng=129.0756).get_json()["items"] == []  # 부산


def test_nearby_database_failure_returns_retryable_error(client, monkeypatch):
    def unavailable(*_bounds):
        raise ItemRepositoryError()

    monkeypatch.setattr(client.application.extensions["found_item_repository"], "list_in_bbox", unavailable)
    response = nearby(client)
    assert response.status_code == 503
    assert response.get_json()["code"] == "DB_UNAVAILABLE"


@pytest.mark.parametrize("params", [
    {"lat": "abc", "lng": 126.9}, {"lat": 91, "lng": 126.9}, {"lat": 37.5, "lng": 181},
    {"lat": "nan", "lng": 126.9}, {"lng": 126.9}, {"lat": 37.5},
])
def test_invalid_location(client, params):
    res = client.get("/api/items/nearby", query_string=params)
    assert res.status_code == 400 and res.get_json()["code"] == "INVALID_LOCATION"


@pytest.mark.parametrize("radius", ["0", "10", "99999", "abc", "-1", "inf"])
def test_invalid_radius(client, radius):
    res = nearby(client, radius=radius)
    assert res.status_code == 400 and res.get_json()["code"] == "INVALID_RADIUS"
