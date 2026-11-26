"""등록 API의 검증·접근 제어·중복 제출·사진 DB 저장을 검증합니다."""
import io
from uuid import uuid4

import pytest
from PIL import Image

from app import create_app
from app.repositories.mysql_item_repository import ItemRepositoryError


class RecordingRepository:
    def __init__(self):
        self.rows = {}
        self.failure = None

    def find(self, user_id, item_id):
        stored = self.rows.get(item_id)
        return stored["item"] if stored and stored["user_id"] == user_id else None

    def find_submission(self, user_id, key):
        return next((row["item"] for row in self.rows.values()
                     if row["user_id"] == user_id and row["data"]["submission_key"] == key), None)

    def create(self, user_id, data, photos):
        if self.failure:
            raise self.failure
        item = {"id": len(self.rows) + 1, "title": data["title"], "reportType": data["report_type"],
                "occurredDate": data["occurred_date"].isoformat(), "photoUrls": [p["url"] for p in photos]}
        self.rows[item["id"]] = {"user_id": user_id, "data": data, "item": item, "photos": photos}
        return item

    def find_photo(self, image_url):
        for row in self.rows.values():
            for photo in row["photos"]:
                if photo["url"] == image_url:
                    return photo["content_type"], photo["data"]
        return None


def registration_data(report_type="lost"):
    data = {"submission-key": str(uuid4()), "report-type": report_type, "item-name": "검정 지갑",
            "category": "지갑", "description": "검정색 반지갑", f"{report_type}-date": "2026-11-19",
            "province": "서울특별시", "district": "동작구", "contact-name": "등록 테스트",
            "contact-phone": "010-0000-0000", "consent": "on"}
    if report_type == "found":
        data.update(custody="institution", **{"storage-place": "역무실", "visibility": "private"})
    return data


def photo():
    output = io.BytesIO()
    Image.new("RGB", (4, 4), "blue").save(output, "PNG")
    output.seek(0)
    return output, "photo.png"


@pytest.fixture
def registration_app(tmp_path):
    app = create_app({"TESTING": True, "SEED_TEST_USERS": True,
                      "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": "",
                      "ITEM_UPLOAD_DIR": str(tmp_path / "photos")})
    app.extensions["item_service"].repository = RecordingRepository()
    return app


@pytest.fixture
def registered_client(registration_app):
    client = registration_app.test_client()
    assert client.post("/api/auth/login", json={"loginId": "test1234", "password": "test1234!"}).status_code == 200
    return client


def submit(client, data):
    return client.post("/api/items", data=data, content_type="multipart/form-data",
                       headers={"X-Requested-With": "XMLHttpRequest"})


def test_registration_requires_login(registration_app):
    assert submit(registration_app.test_client(), registration_data()).status_code == 401


def test_registration_rejects_cross_site_request(registered_client):
    response = registered_client.post("/api/items", data=registration_data(),
                                      headers={"X-Requested-With": "XMLHttpRequest", "Origin": "https://elsewhere.test"})
    assert response.status_code == 403


@pytest.mark.parametrize("report_type", ["lost", "found"])
def test_registration_maps_form_to_owner_and_photo(registration_app, registered_client, report_type):
    data = registration_data(report_type)
    data.update(photos=photo(), user_id="999")
    result = submit(registered_client, data)
    assert result.status_code == 201
    item = result.get_json()["item"]
    assert item["reportType"] == report_type
    stored = registration_app.extensions["item_service"].repository.rows[item["id"]]
    assert stored["user_id"] == 1
    assert stored["data"]["occurred_time"] is None
    assert stored["data"]["contact_visibility"] == "private"
    served = registered_client.get(item["photoUrls"][0])
    assert served.mimetype == "image/png"
    assert served.data == stored["photos"][0]["data"]  # DB에 저장된 바이트를 그대로 내려줌
    assert registered_client.get(f'/api/items/{item["id"]}').get_json()["item"] == item
    other = registration_app.test_client()
    other.post("/api/auth/login", json={"loginId": "eum2026", "password": "eum2026!!"})
    assert other.get(f'/api/items/{item["id"]}').status_code == 404
    assert "contact_phone" not in str(item)


def test_retry_returns_original_registration(registration_app, registered_client):
    data = registration_data()
    first = submit(registered_client, data)
    second = submit(registered_client, data)
    assert second.get_json() == first.get_json()
    assert len(registration_app.extensions["item_service"].repository.rows) == 1


@pytest.mark.parametrize("field,value", [("consent", ""), ("category", "invalid"),
    ("lost-date", "2026-02-30"), ("lost-time", "25:00"), ("item-name", "a" * 101),
    ("contact-phone", "bad"), ("contact-email", "bad"), ("province", "invalid")])
def test_invalid_registration_keeps_db_and_files_empty(registration_app, registered_client, field, value):
    data = registration_data()
    data[field] = value
    data["photos"] = photo()
    response = submit(registered_client, data)
    assert response.status_code == 400
    assert response.get_json()["field"] == field
    assert not registration_app.extensions["item_service"].repository.rows
    assert not registration_app.extensions["item_service"].upload_dir.exists()  # 폴더에는 쓰지 않음


@pytest.mark.parametrize("photos", [lambda: [(io.BytesIO(b"not a photo"), "fake.png")],
    lambda: [photo() for _ in range(6)], lambda: [(io.BytesIO(b"x" * (10 * 1024 * 1024 + 1)), "big.png")]])
def test_rejects_invalid_photos(registration_app, registered_client, photos):
    data = registration_data()
    data["photos"] = photos()
    response = submit(registered_client, data)
    assert response.status_code == 400
    assert response.get_json()["field"] == "photos"
    assert not registration_app.extensions["item_service"].repository.rows


@pytest.mark.parametrize("failure", [ItemRepositoryError(), ItemRepositoryError(outcome_unknown=True)])
def test_db_failure_writes_no_photo_files(registration_app, registered_client, failure):
    service = registration_app.extensions["item_service"]
    service.repository.failure = failure
    data = registration_data()
    data["photos"] = photo()
    assert submit(registered_client, data).status_code == 503
    assert not service.upload_dir.exists()


def test_photos_are_stored_in_db_not_in_upload_folder(registration_app, registered_client):
    data = registration_data()
    data["photos"] = [photo(), photo()]
    item = submit(registered_client, data).get_json()["item"]
    stored = registration_app.extensions["item_service"].repository.rows[item["id"]]["photos"]
    assert [p["url"] for p in stored] == item["photoUrls"]
    assert all(p["content_type"] == "image/png" and p["data"].startswith(b"\x89PNG") for p in stored)
    assert not registration_app.extensions["item_service"].upload_dir.exists()


def test_large_photo_is_resized_and_metadata_removed(registration_app, registered_client):
    big = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "TestCamera"
    Image.new("RGB", (4000, 3000), "red").save(big, "JPEG", exif=exif)
    big.seek(0)
    data = registration_data()
    data["photos"] = (big, "big.jpg")
    item = submit(registered_client, data).get_json()["item"]
    content_type, content = registration_app.extensions["item_service"].repository.find_photo(item["photoUrls"][0])
    assert content_type == "image/jpeg"
    with Image.open(io.BytesIO(content)) as saved:
        assert max(saved.size) == 2048
        assert not saved.getexif()


def test_legacy_photo_in_upload_folder_is_still_served(registration_app, registered_client):
    folder = registration_app.extensions["item_service"].upload_dir
    folder.mkdir(parents=True)
    content, _ = photo()
    (folder / ("a" * 32 + ".png")).write_bytes(content.getvalue())
    response = registered_client.get("/api/items/photos/" + "a" * 32 + ".png")
    assert response.status_code == 200 and response.mimetype == "image/png"
    assert registered_client.get("/api/items/photos/" + "b" * 32 + ".png").status_code == 404


def test_completion_pages_use_registration_api(registered_client):
    for page in ("register.html", "register-lost.html"):
        response = registered_client.get("/app/templates/items/" + page)
        assert b'type="submit"' in response.data and b'js/api/items.js' in response.data
    for page in ("register-complete.html", "register-lost-complete.html"):
        response = registered_client.get("/app/templates/items/" + page)
        assert b'items-register-complete.js' in response.data


@pytest.mark.parametrize("lat, lng, expected", [
    ("37.4963211", "126.9535102", (37.4963211, 126.9535102)),  # 등록 화면이 상세 장소를 좌표로 바꿔 보낸 값
    (None, None, (None, None)),                                 # 좌표 변환 실패 → 좌표 없이 저장
    ("abc", "126.9", (None, None)), ("91", "126.9", (None, None)), ("nan", "126.9", (None, None)),
])
def test_registration_stores_geocoded_coordinates(registration_app, registered_client, lat, lng, expected):
    data = registration_data("found")
    if lat is not None:
        data.update(lat=lat, lng=lng)
    item = submit(registered_client, data).get_json()["item"]
    stored = registration_app.extensions["item_service"].repository.rows[item["id"]]["data"]
    assert (stored["latitude"], stored["longitude"]) == expected
