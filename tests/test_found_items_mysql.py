"""EUM_MYSQL_INTEGRATION=1로 실제 MySQL의 기존 습득물·등록·매칭 연결을 검증합니다."""
import io
import os
from uuid import uuid4

import mysql.connector
from PIL import Image
import pytest

from app import create_app

pytestmark = pytest.mark.skipif(
    os.environ.get("EUM_MYSQL_INTEGRATION") != "1", reason="실제 MySQL 통합 테스트를 선택한 경우에만 실행"
)


@pytest.fixture
def mysql_app():
    app = create_app({"TESTING": True})
    repo = app.extensions["item_service"].repository
    assert repo is not None
    assert repo is app.extensions["found_item_repository"]
    login_id = "dbtest1" + uuid4().hex[:10]
    try:
        user = app.extensions["auth_service"].register(login_id, "Dbtest123!")
        yield app, repo, user
    finally:
        with mysql.connector.connect(**repo._settings) as connection, connection.cursor() as cursor:
            cursor.execute(
                "SELECT DISTINCT p.image_url FROM item_photos p JOIN found_items f ON f.id = p.item_id "
                "JOIN users u ON u.id = f.user_id WHERE u.login_id = %s",
                (login_id,),
            )
            photos = [url for (url,) in cursor.fetchall()]
            cursor.execute("DELETE FROM found_items WHERE user_id IN (SELECT id FROM users WHERE login_id = %s)", (login_id,))
            repo._remove_unused_assets(cursor, photos)
            cursor.execute("DELETE FROM users WHERE login_id IN (%s, %s)", (login_id, login_id + "i"))
            connection.commit()


def _photo():
    output = io.BytesIO()
    Image.new("RGB", (4, 4), "blue").save(output, "PNG")
    output.seek(0)
    return output, "photo.png"


def test_registration_and_matching_use_the_same_found_items(mysql_app):
    app, repo, user = mysql_app
    client = app.test_client()
    assert client.post("/api/auth/login", json={"loginId": user.login_id, "password": "Dbtest123!"}).status_code == 200
    saved = {}
    for report_type in ("lost", "found"):
        form = {
            "submission-key": str(uuid4()), "report-type": report_type,
            "item-name": "DB 통합 검증 " + report_type, "category": "지갑",
            "description": "자동 검증용 데이터", f"{report_type}-date": "2026-11-19",
            "province": "서울특별시", "district": "동작구", "contact-name": "검증 계정",
            "contact-phone": "010-0000-0000", "consent": "on",
        }
        if report_type == "found":
            form.update(custody="institution", visibility="public", latitude="37.00123", longitude="126.00123",
                        **{"storage-place": "테스트 보관 장소"})
        response = client.post(
            "/api/items", data={**form, "photos": _photo()}, content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert response.status_code == 201, response.get_json()
        item = response.get_json()["item"]
        assert item["reportType"] == report_type and item["occurredDate"] == "2026-11-19"
        assert client.get(item["photoUrls"][0]).mimetype == "image/png"
        assert client.get(f'/api/items/{item["id"]}').get_json()["item"] == item
        retry = client.post(
            "/api/items", data=form, content_type="multipart/form-data",
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        assert retry.get_json()["item"] == item
        assert repo.find(999999999, item["id"]) is None

        visitor = app.test_client()
        public = visitor.get("/api/items", query_string={
            "type": report_type, "province": "서울특별시", "district": "동작구", "category": "지갑",
            "startDate": "2026-11-19", "endDate": "2026-11-19", "keyword": "DB 검증",
        })
        assert public.status_code == 200, public.get_json()
        listed = public.get_json()["items"]
        assert all(entry["type"] == report_type for entry in listed)
        report = next(entry for entry in listed if entry["id"] == item["id"])
        assert (report["lat"], report["lng"]) == ((37.00123, 126.00123) if report_type == "found" else (None, None))
        assert report["photoUrl"] == item["photoUrls"][0]
        assert not any(key in report for key in ("contact", "contactPhone", "contact_phone"))
        detail = visitor.get(f'/api/items/public/{item["id"]}').get_json()["item"]
        assert detail["description"] == form["description"]
        assert detail["photoUrls"] == item["photoUrls"]
        if report_type == "found":
            assert detail["contact"]["phone"] == form["contact-phone"]
        else:
            assert "contact" not in detail
        with mysql.connector.connect(**repo._settings) as connection, connection.cursor(dictionary=True) as cursor:
            cursor.execute("SELECT report_type, user_id, occurred_time, lat, lng FROM found_items WHERE id = %s", (item["id"],))
            row = cursor.fetchone()
            assert row["report_type"] == report_type and row["user_id"] == user.id
            assert row["occurred_time"] is None
            if report_type == "lost":
                cursor.execute("UPDATE found_items SET lat = %s, lng = %s WHERE id = %s AND user_id = %s",
                               (37.00123, 126.00123, item["id"], user.id))
                connection.commit()
        saved[report_type] = item["id"]

    listing = client.get("/api/items", query_string={"keyword": "DB 통합 검증"}).get_json()["items"]
    assert set(saved.values()) <= {item["id"] for item in listing}
    regions = client.get("/api/items/filters").get_json()["regions"]
    assert "동작구" in regions["서울특별시"]

    response = client.get("/api/items/nearby?lat=37.00123&lng=126.00123&radius=50")
    assert response.status_code == 200
    nearby = response.get_json()["items"]
    assert saved["found"] in {item["id"] for item in nearby}
    assert saved["lost"] not in {item["id"] for item in nearby}
    found = next(item for item in nearby if item["id"] == saved["found"])
    assert found["placeName"] == "테스트 보관 장소" and found["province"] == "서울특별시"
    assert "contact_phone" not in found and "contactPhone" not in found
    matches = client.post("/api/routes/matches", json={
        "visits": [{"lat": 37.00123, "lng": 126.00123, "start": None, "end": None}], "radius": 50,
    })
    assert matches.status_code == 200, matches.get_json()
    assert saved["found"] in {item["id"] for item in matches.get_json()["items"]}
    assert saved["lost"] not in {item["id"] for item in matches.get_json()["items"]}

    item_id = saved["found"]
    assert visitor.get("/api/items?mine=1").status_code == 401
    assert {entry["id"] for entry in client.get("/api/items?mine=1").get_json()["items"]} == set(saved.values())
    assert visitor.get(f"/api/items/{item_id}/edit").status_code == 401
    edit = client.get(f"/api/items/{item_id}/edit").get_json()["item"]
    form = {name: value or "" for name, value in edit["fields"].items()}
    form.update({"item-name": "수정한 DB 검증 지갑", "report-type": "found", "revision": edit["revision"],
                 "retained-photo": edit["photoUrls"][0], "consent": "on"})
    headers = {"X-Requested-With": "XMLHttpRequest"}
    assert visitor.patch(f"/api/items/{item_id}", data=form, content_type="multipart/form-data", headers=headers).status_code == 401
    response = client.patch(f"/api/items/{item_id}", data={**form, "photos": _photo()},
                            content_type="multipart/form-data", headers=headers)
    assert response.status_code == 200, response.get_json()
    assert client.patch(f"/api/items/{item_id}", data=form, content_type="multipart/form-data", headers=headers).status_code == 409
    detail = visitor.get(f"/api/items/public/{item_id}").get_json()["item"]
    assert detail["title"] == "수정한 DB 검증 지갑"
    assert detail["photoUrls"][:1] == edit["photoUrls"] and len(detail["photoUrls"]) == 2
    assert all(visitor.get(url).mimetype == "image/png" for url in detail["photoUrls"])
    inbox = f"/api/items/{item_id}/inquiries"
    assert visitor.get(inbox).status_code == 401
    sender = app.test_client()
    credentials = {"loginId": user.login_id + "i", "password": "Dbtest123!"}
    assert sender.post("/api/auth/signup", json=credentials).status_code == 201
    assert sender.post("/api/auth/login", json=credentials).status_code == 200
    assert sender.get(f"/api/items/{item_id}/edit").status_code == 404
    assert sender.get("/api/items?mine=1").get_json()["items"] == []
    assert sender.post(inbox, json={"message": "물품을 확인하고 싶어요."}, headers=headers).status_code == 201
    assert sender.post(inbox, json={"message": "중복 문의"}, headers=headers).status_code == 409
    inquiries = client.get(inbox).get_json()
    assert inquiries["isOwner"] and inquiries["inquiries"][0]["message"] == "물품을 확인하고 싶어요."
    reply = f'{inbox}/{inquiries["inquiries"][0]["id"]}/reply'
    assert sender.post(reply, json={"message": "권한이 없는 답변"}, headers=headers).status_code == 404
    assert client.post(reply, json={"message": "안내 데스크에서 확인하세요."}, headers=headers).status_code == 200
    assert sender.get(inbox).get_json()["inquiries"][0]["reply"] == "안내 데스크에서 확인하세요."
    assert visitor.post(f"/api/items/{item_id}/resolve", headers=headers).status_code == 401
    assert client.post(f"/api/items/{item_id}/resolve", headers=headers).get_json()["status"] == "반환완료"
    active = client.get("/api/items", query_string={"active": "1", "keyword": "DB 통합 검증"}).get_json()["items"]
    assert item_id not in {entry["id"] for entry in active}
    shared_photo = edit["photoUrls"][0]
    with mysql.connector.connect(**repo._settings) as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO item_photos (item_id, image_url, sort_order) VALUES (%s, %s, 2)",
                       (saved["lost"], shared_photo))
        connection.commit()
    assert visitor.delete(f"/api/items/{item_id}", headers=headers).status_code == 401
    assert client.delete(f"/api/items/{item_id}", headers=headers).status_code == 200
    assert visitor.get(f"/api/items/public/{item_id}").status_code == 404
    assert client.get(detail["photoUrls"][1]).status_code == 404
    assert client.get(shared_photo).mimetype == "image/png"
    assert client.delete(f'/api/items/{saved["lost"]}', headers=headers).status_code == 200
    assert client.get(shared_photo).status_code == 404
    with mysql.connector.connect(**repo._settings) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM item_photo_assets WHERE image_url IN (%s, %s)", tuple(detail["photoUrls"]))
        assert cursor.fetchone()[0] == 0


def test_existing_sample_records_work_without_owner_or_contact(mysql_app):
    _app, repo, _user = mysql_app
    with mysql.connector.connect(**repo._settings) as connection, connection.cursor(dictionary=True) as cursor:
        cursor.execute("SELECT id, lat, lng, found_at FROM found_items WHERE user_id IS NULL AND report_type = 'found' "
                       "AND lat IS NOT NULL AND lng IS NOT NULL AND status NOT IN ('resolved', '반환완료')")
        old_rows = cursor.fetchall()
    items = {item.id: item for item in repo.list_in_bbox(-90, 90, -180, 180)}
    for old in old_rows:
        item = items[old["id"]]
        assert item.lat == float(old["lat"]) and item.lng == float(old["lng"])
        assert item.found_at.replace(tzinfo=None) == old["found_at"]
        assert item.found_at.utcoffset().total_seconds() == 9 * 3600


def test_list_shows_cover_photo_of_registered_item(mysql_app):
    app, repo, user = mysql_app
    client = app.test_client()
    assert client.post("/api/auth/login", json={"loginId": user.login_id, "password": "Dbtest123!"}).status_code == 200
    form = {
        "submission-key": str(uuid4()), "report-type": "found", "item-name": "대표 사진 목록 검증",
        "category": "지갑", "description": "자동 검증용 데이터", "found-date": "2026-11-19",
        "province": "서울특별시", "district": "동작구", "contact-name": "검증 계정",
        "contact-phone": "010-0000-0000", "consent": "on", "custody": "institution",
        "storage-place": "테스트 보관 장소", "photos": [_photo(), _photo()],
    }
    created = client.post("/api/items", data=form, content_type="multipart/form-data",
                          headers={"X-Requested-With": "XMLHttpRequest"}).get_json()["item"]
    listed = client.get("/api/items", query_string={"keyword": "대표 사진 목록 검증"}).get_json()["items"]
    assert [item["photoUrl"] for item in listed] == [created["photoUrls"][0]]  # 첫 번째 사진이 대표 사진
    assert client.get(listed[0]["photoUrl"]).mimetype == "image/png"
