import json

from app import create_app
from app.services import public_items


def _client(**config):
    return create_app({
        "TESTING": True, "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": "",
        "SEED_TEST_USERS": False, "SEOUL_OPEN_DATA_KEY": "",
        **config,
    }).test_client()


def test_seoul_feed_filters_and_uses_only_display_fields(monkeypatch):
    requests = []

    def download(url):
        requests.append(url)
        return json.dumps({"lostArticleInfo": {"RESULT": {"CODE": "INFO-000"}, "row": [
            {"LOST_MNG_NO": 43, "LOST_NM": "검정 지갑", "LOST_STTS": "보관중", "REG_YMD": "20261124",
             "CSTD_PLC": "회사내 분실센터", "RCPL": "테스트교통", "LOST_RGTR_ID": "private-id", "LGS_DTL_CN": "private notes"},
            {"LOST_MNG_NO": 42, "LOST_NM": "파란 우산", "REG_YMD": "20261123"},
        ]}}).encode()

    monkeypatch.setattr(public_items, "_download", download)
    client = _client(SEOUL_OPEN_DATA_KEY="seoul-test")
    seoul = client.get("/api/items/public-feed", query_string={"keyword": "지갑 교통"})
    assert seoul.status_code == 200
    item, = seoul.get_json()["items"]
    assert item["id"] == "seoul:43" and item["type"] == "found" and item["date"] == "2026-11-24"
    assert item["source"] == "seoul"
    assert item["locationQuery"] == "테스트교통" and item["locationLabel"] == "수령 업체명 기준"
    assert b"private" not in seoul.data
    removed = client.get("/api/items/public-feed?source=police")
    assert removed.status_code == 400 and removed.get_json()["code"] == "INVALID_SOURCE"
    url, = requests
    assert url.startswith(public_items.SEOUL_API)


def test_public_map_uses_bundled_coordinates_and_keeps_unmatched_items(monkeypatch):
    def download(url):
        assert url.startswith(public_items.SEOUL_API)
        return json.dumps({"lostArticleInfo": {"RESULT": {"CODE": "INFO-000"}, "row": [
            {"LOST_MNG_NO": 45, "LOST_NM": "지갑", "CSTD_PLC": "노들역"},
            {"LOST_MNG_NO": 44, "LOST_NM": "우산", "CSTD_PLC": "동작역"},
            {"LOST_MNG_NO": 43, "LOST_NM": "가방", "CSTD_PLC": "본동 초등학교 정류소"},
            {"LOST_MNG_NO": 42, "LOST_NM": "모자", "CSTD_PLC": "회사 내", "RCPL": "대원고속 여주영업소"},
            {"LOST_MNG_NO": 41, "LOST_NM": "안경", "CSTD_PLC": "회사 내 02-1234-5678"},
        ]}}).encode()

    monkeypatch.setattr(public_items, "_download", download)
    client = _client(SEOUL_OPEN_DATA_KEY="seoul-test")
    url = "/api/items/public-feed?view=map&south=37.2&north=37.6&west=126.9&east=127.7"
    response = client.get(url)
    wallet, umbrella, bag, cap, glasses = response.get_json()["items"]
    assert response.headers["Cache-Control"] == "no-store"
    assert 37.51 < wallet["lat"] < 37.52 and wallet["locationLabel"] == "보관 장소 기준"
    assert 37.51 < bag["lat"] < 37.52 and bag["locationLabel"] == "보관 장소 기준"
    assert 37.28 < cap["lat"] < 37.30 and cap["locationLabel"] == "수령 업체 기준"
    assert "lat" not in umbrella and "lat" not in glasses
    assert umbrella["locationQuery"] == "동작역"
    assert not glasses["locationQuery"]
    assert all("locationSearchUrl" not in row for row in response.get_json()["items"])
    matches = client.get(url.replace("south=37.2", "south=37.50")).get_json()["items"]
    assert [item["title"] for item in matches] == ["지갑", "우산", "가방", "안경"]


def test_public_sort_and_map_link_work_beyond_first_page(monkeypatch):
    rows = [{"LOST_MNG_NO": i, "LOST_NM": f"지갑 {25 - i:02d}", "REG_YMD": f"202611{i:02d}",
             "CSTD_PLC": "노들역"} for i in range(1, 25)]
    monkeypatch.setattr(public_items, "_download", lambda _: json.dumps(
        {"lostArticleInfo": {"RESULT": {"CODE": "INFO-000"}, "row": rows}}).encode())
    client = _client(SEOUL_OPEN_DATA_KEY="test")
    url = "/api/items/public-feed"
    first = client.get(url + "?sort=oldest").get_json()["items"][0]
    assert first["id"] == "seoul:1"
    last_page = client.get(url + "?page=2&sort=name&keyword=지갑").get_json()["items"]
    assert first == last_page[-1]
    assert client.get(url, query_string={"item": first["id"]}).get_json()["item"] == first
    assert 37.51 < first["lat"] < 37.52
    assert client.get(url + "?item=seoul:missing").status_code == 404
    assert client.get(url + "?sort=oops").status_code == 400


def test_public_api_configuration_and_validation_do_not_affect_community_items():
    client = _client()
    assert client.get("/api/items").status_code == 200
    assert client.get("/api/items/public-feed").get_json()["code"] == "PUBLIC_SOURCE_NOT_CONFIGURED"
    url_as_key = _client(SEOUL_OPEN_DATA_KEY="http://openapi.seoul.go.kr:8088/sample/xml/lostArticleInfo/1/5/")
    assert url_as_key.get("/api/items/public-feed").get_json()["code"] == "PUBLIC_SOURCE_NOT_CONFIGURED"
    assert client.get("/api/items/public-feed?source=unknown").status_code == 400
    assert client.get("/api/items/public-feed?source=seoul&page=no").status_code == 400
    assert client.get("/api/items/public-feed?source=seoul&view=map&south=37").status_code == 400
