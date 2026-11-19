"""분실물·습득물 등록 API 테스트. 실행: python -m pytest"""
import io

import pytest

from app import create_app

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100  # 앞부분만 JPEG 형식인 가짜 사진
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture
def app():
    return create_app({
        "TESTING": True, "SEED_TEST_USERS": True, "SEED_SAMPLE_ITEMS": True,
        "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": "",
    })


@pytest.fixture
def client(app):
    client = app.test_client()
    res = client.post("/api/auth/login", json={"loginId": "test1234", "password": "test1234!"})
    assert res.status_code == 200
    return client


def found_form(**overrides):
    form = {
        "item-name": "빨간 우산", "category": "우산", "description": "손잡이에 스티커",
        "found-date": "2026-11-15", "found-time": "14:30", "province": "서울특별시", "district": "동작구",
        "found-place": "숭실대입구역 3번 출구", "custody": "institution", "storage-place": "숭실대입구역 역무실",
        "contact-name": "홍길동", "contact-phone": "010-1234-5678", "contact-email": "",
        "visibility": "private", "consent": "on", "lat": "37.4963", "lng": "126.9535",
    }
    form.update(overrides)
    return {k: v for k, v in form.items() if v is not None}


def lost_form(**overrides):
    form = {
        "item-name": "남색 카드지갑", "category": "지갑", "description": "학생증 들어 있음",
        "lost-date": "2026-11-14", "lost-time": "", "province": "서울특별시", "district": "동작구",
        "lost-place": "", "contact-name": "김이음", "contact-phone": "01098765432",
        "contact-email": "eum@example.com", "consent": "on",
    }
    form.update(overrides)
    return {k: v for k, v in form.items() if v is not None}


def post(client, path, form, photos=()):
    data = dict(form)
    data["photos"] = [(io.BytesIO(p), f"p{i}.jpg") for i, p in enumerate(photos)]
    return client.post(path, data=data, content_type="multipart/form-data")


# ── 습득물 ──────────────────────────────────────────────────

def test_register_found_saves_item_and_shows_in_list_and_nearby(client, app):
    res = post(client, "/api/items/found", found_form(), photos=[JPEG, PNG])
    assert res.status_code == 201
    item = res.get_json()["item"]
    assert item["title"] == "빨간 우산" and item["type"] == "found"
    assert item["status"] == "기관 보관" and item["placeName"] == "숭실대입구역 역무실"
    assert item["foundPlace"] == "숭실대입구역 3번 출구"
    assert item["foundAt"].startswith("2026-11-15T14:30") and item["hasTime"] is True
    assert item["registrationNumber"] == f"F-{item['id']:06d}"
    assert "contactPhone" not in item and "010" not in str(item)  # 연락처는 응답에 없음

    # 연락처는 저장됨 (하이픈 제거)
    name, phone, email, public, user_id = app.extensions["found_item_repository"].contacts[item["id"]]
    assert (name, phone, email, public, user_id) == ("홍길동", "01012345678", "", False, 1)

    listed = client.get("/api/items", query_string={"keyword": "빨간 우산"}).get_json()["items"]
    assert [i["id"] for i in listed] == [item["id"]]
    near = client.get("/api/items/nearby", query_string={"lat": 37.4963, "lng": 126.9535}).get_json()["items"]
    assert item["id"] in [i["id"] for i in near]

    photo = client.get(item["photoUrl"])
    assert photo.status_code == 200 and photo.mimetype == "image/jpeg" and photo.data == JPEG


def test_found_without_time_or_coordinates(client):
    res = post(client, "/api/items/found", found_form(**{"found-time": "", "lat": None, "lng": None}))
    assert res.status_code == 201
    item = res.get_json()["item"]
    assert item["hasTime"] is False and item["lat"] is None and item["photoUrl"] is None
    # 좌표가 없으면 지도 주변 검색에는 나오지 않지만 목록에는 나옵니다.
    near = client.get("/api/items/nearby", query_string={"lat": 37.4963, "lng": 126.9535}).get_json()["items"]
    assert item["id"] not in [i["id"] for i in near]
    assert item["id"] in [i["id"] for i in client.get("/api/items?type=found").get_json()["items"]]


@pytest.mark.parametrize("field, value", [
    ("item-name", ""), ("item-name", "가" * 101), ("category", "자동차"), ("description", ""),
    ("found-date", ""), ("found-date", "2999-01-01"), ("found-time", "25:00"), ("province", "서울"),
    ("district", ""), ("storage-place", ""), ("custody", "friend"), ("contact-name", ""),
    ("contact-phone", "1234"), ("contact-email", "not-an-email"), ("visibility", "all"), ("consent", None),
])
def test_found_invalid_field(client, field, value):
    res = post(client, "/api/items/found", found_form(**{field: value}))
    assert res.status_code == 400
    body = res.get_json()
    assert body["code"] == "INVALID_FIELD" and body["field"] in (field, "found-time") and body["message"]


def test_invalid_coordinates_are_ignored(client):
    res = post(client, "/api/items/found", found_form(lat="abc", lng="999"))
    assert res.status_code == 201 and res.get_json()["item"]["lat"] is None


def test_photo_checks(client):
    res = post(client, "/api/items/found", found_form(), photos=[b"GIF89a..."])
    assert res.status_code == 400 and res.get_json()["field"] == "photos"
    res = post(client, "/api/items/found", found_form(), photos=[JPEG] * 6)
    assert res.status_code == 400 and res.get_json()["field"] == "photos"
    assert client.get("/api/items/photos/9999").status_code == 404


def test_register_requires_login(app):
    anonymous = app.test_client()
    for path, form in (("/api/items/found", found_form()), ("/api/items/lost", lost_form())):
        res = post(anonymous, path, form)
        assert res.status_code == 401 and res.get_json()["code"] == "NOT_LOGGED_IN"


# ── 분실물 ──────────────────────────────────────────────────

def test_register_lost_and_list(client, app):
    res = post(client, "/api/items/lost", lost_form(), photos=[JPEG])
    assert res.status_code == 201
    item = res.get_json()["item"]
    assert item["type"] == "lost" and item["status"] == "찾는 중" and item["registrationNumber"] == "L-000001"
    assert item["lostAt"].startswith("2026-11-14T00:00") and item["hasTime"] is False
    assert app.extensions["lost_item_repository"].contacts[1] == ("김이음", "01098765432", "eum@example.com", 1)

    lost_only = client.get("/api/items?type=lost").get_json()["items"]
    assert [i["title"] for i in lost_only] == ["남색 카드지갑"]
    assert client.get("/api/items?type=found&keyword=카드지갑").get_json()["items"][0]["type"] == "found"

    # 전체 목록은 습득·분실을 날짜 최신순으로 합칩니다.
    everything = client.get("/api/items").get_json()["items"]
    assert {"found", "lost"} <= {i["type"] for i in everything}
    dates = [i.get("lostAt") or i["foundAt"] for i in everything]
    assert dates == sorted(dates, reverse=True)

    assert client.get("/api/items/filters").get_json()["regions"]["서울특별시"] == ["강남구", "동작구", "마포구"]


def test_lost_invalid_field(client):
    res = post(client, "/api/items/lost", lost_form(**{"lost-date": "2026-13-01"}))
    assert res.status_code == 400 and res.get_json()["field"] == "lost-date"
