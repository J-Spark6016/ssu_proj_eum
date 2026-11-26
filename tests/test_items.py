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


# ── 목록 화면 API (/api/items, /api/items/filters) ──────────────────

def search(client, **params):
    return client.get("/api/items", query_string=params)


def test_list_returns_all_found_items_newest_first(client):
    res = search(client)
    assert res.status_code == 200
    items = res.get_json()["items"]
    assert len(items) == 10
    assert [i["foundAtMs"] for i in items] == sorted((i["foundAtMs"] for i in items), reverse=True)
    assert all(i["type"] == "found" for i in items)
    assert items[0]["province"] == "서울특별시"


def test_list_filters_by_region_category_and_dates(client):
    assert titles(search(client, district="마포구")) == ["노트북 파우치"]
    wallets = titles(search(client, category="지갑"))
    assert set(wallets) == {"검정 가죽 지갑", "학생증이 든 카드지갑"}
    # 11월 12일 하루 (종료일 포함)
    assert set(titles(search(client, startDate="2026-11-12", endDate="2026-11-12"))) == {
        "파란색 장우산", "노트북 파우치", "열쇠 꾸러미"}
    assert titles(search(client, province="부산광역시")) == []


def test_list_lost_type_excludes_found_sample_items(client):
    assert search(client, type="lost").get_json()["items"] == []
    assert len(search(client, type="found").get_json()["items"]) == 10


@pytest.mark.parametrize("params, code", [
    ({"type": "x"}, "INVALID_TYPE"),
    ({"startDate": "2026-13-01"}, "INVALID_DATE"),
    ({"startDate": "2026-11-12", "endDate": "2026-11-10"}, "INVALID_DATE_RANGE"),
    ({"category": "가" * 50}, "INVALID_FILTER"),
])
def test_list_rejects_bad_filters(client, params, code):
    res = search(client, **params)
    assert res.status_code == 400
    assert res.get_json()["code"] == code


def test_filter_options(client):
    data = client.get("/api/items/filters").get_json()
    assert data["regions"] == {"서울특별시": ["강남구", "동작구", "마포구"]}
    assert "지갑" in data["categories"]


def test_list_applies_keyword_terms_and_map_bounds(client):
    assert titles(search(client, keyword="지갑 검정")) == ["검정 가죽 지갑"]
    assert titles(search(client, keyword="%")) == []
    assert titles(search(client, south=37.512, north=37.514, west=126.9425, east=126.944)) == ["검정 가죽 지갑"]
    for params in ({"south": 37.512}, {"south": 38, "north": 37, "west": 126, "east": 127}):
        assert search(client, **params).get_json()["code"] == "INVALID_BOUNDS"


def test_public_detail_has_its_own_route(client):
    assert client.get("/api/items/1").status_code == 401
    response = client.get("/api/items/public/1")
    assert response.get_json()["item"]["title"] == "검정 가죽 지갑"
    assert "contact" not in response.get_json()["item"]
    assert client.get("/api/items/public/9999").status_code == 404


def test_keyword_matches_every_word_in_title_category_or_place(client):
    assert set(titles(search(client, keyword="검정 지갑"))) == {"검정 가죽 지갑"}
    assert set(titles(search(client, keyword="지갑"))) == {"검정 가죽 지갑", "학생증이 든 카드지갑"}
    assert "에어팟 프로 케이스" in titles(search(client, keyword="숭실대"))   # 보관 장소로 검색
    assert set(titles(search(client, keyword="우산"))) == {"파란색 장우산"}   # 분류로 검색
    assert titles(search(client, keyword="없는물건")) == []


def test_keyword_combines_with_filters_and_rejects_long_input(client):
    assert titles(search(client, keyword="지갑", startDate="2026-11-11")) == ["학생증이 든 카드지갑"]
    assert search(client, keyword="가" * 101).status_code == 400


def test_sorted_keyword_results(client):
    latest = titles(search(client, keyword="동작구 지갑"))
    assert len(latest) == 2
    assert titles(search(client, keyword="동작구 지갑", sort="oldest")) == latest[::-1]
    assert titles(search(client, keyword="동작구 지갑", sort="name")) == sorted(latest)
    assert search(client, sort="other").status_code == 400


# ── 지도에서 찾기: 지도 화면 범위(bbox) 검색 ──
DONGJAK_BOUNDS = {"minLat": 37.49, "maxLat": 37.52, "minLng": 126.93, "maxLng": 126.97}


def test_search_in_map_bounds_returns_only_items_inside(client):
    res = client.get("/api/items", query_string=DONGJAK_BOUNDS)
    assert res.status_code == 200
    names = titles(res)
    assert "검정 가죽 지갑" in names        # 노량진
    assert "파란색 장우산" in names         # 흑석
    assert "검은 뿔테 안경" not in names    # 강남 — 범위 밖
    assert "노트북 파우치" not in names     # 홍대 — 범위 밖
    for item in res.get_json()["items"]:
        assert 37.49 <= item["lat"] <= 37.52 and 126.93 <= item["lng"] <= 126.97


def test_search_in_map_bounds_combines_with_other_filters(client):
    res = client.get("/api/items", query_string={**DONGJAK_BOUNDS, "category": "지갑"})
    assert sorted(titles(res)) == ["검정 가죽 지갑", "학생증이 든 카드지갑"]


@pytest.mark.parametrize("bounds", [
    {"minLat": 37.49, "maxLat": 37.52, "minLng": 126.93},            # 하나 빠짐
    {**DONGJAK_BOUNDS, "minLat": "abc"},
    {**DONGJAK_BOUNDS, "minLat": 37.6},                              # min > max
    {**DONGJAK_BOUNDS, "maxLng": 200},
])
def test_search_rejects_invalid_map_bounds(client, bounds):
    res = client.get("/api/items", query_string=bounds)
    assert res.status_code == 400
    assert res.get_json()["code"] == "INVALID_BOUNDS"


def test_search_results_include_photo_url_field(client):
    items = client.get("/api/items").get_json()["items"]
    assert items and all("photoUrl" in item for item in items)
    assert all(item["photoUrl"] is None for item in items)  # 샘플 데이터에는 사진이 없음
