"""로그인 API 테스트. 실행: python -m pytest"""
import pytest
from mysql.connector.errors import ConnectionTimeoutError

from app import create_app


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SEED_TEST_USERS": True,
        "DB_HOST": "",
        "DB_NAME": "",
        "DB_USER": "",
        "DB_PASSWORD": "",
    })
    return app.test_client()


def login(client, login_id, password):
    return client.post("/api/auth/login", json={"loginId": login_id, "password": password})


def test_signup_does_not_issue_recovery_codes(client):
    result = client.post("/api/auth/signup", json={"loginId": "newuser1", "password": "newpass1!"})
    assert result.status_code == 201 and set(result.get_json()) == {"user"}
    assert client.post("/api/auth/recovery-code", json={}).status_code == 404


def test_login_success_sets_session(client):
    res = login(client, "test1234", "test1234!")
    assert res.status_code == 200
    assert res.get_json()["user"] == {"id": 1, "loginId": "test1234", "nickname": "테스트"}
    assert "password" not in str(res.get_json()).lower()

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["user"]["loginId"] == "test1234"


def test_wrong_password(client):
    res = login(client, "test1234", "wrong-pass1!")
    assert res.status_code == 401
    assert res.get_json()["code"] == "INVALID_CREDENTIALS"


def test_unknown_user_gets_same_message(client):
    wrong_pw = login(client, "test1234", "wrong-pass1!").get_json()
    unknown = login(client, "nobody99", "whatever1!").get_json()
    assert unknown == wrong_pw


def test_missing_fields(client):
    res = login(client, "", "")
    assert res.status_code == 400
    assert res.get_json()["code"] == "MISSING_FIELDS"


def test_login_reports_mysql_timeout(monkeypatch):
    def time_out(**settings):
        assert settings["connection_timeout"] == 25
        raise ConnectionTimeoutError("test timeout")

    monkeypatch.setattr("mysql.connector.connect", time_out)
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "test-session-secret",
        "DB_HOST": "mysql.example.test",
        "DB_NAME": "main",
        "DB_USER": "test",
        "DB_PASSWORD": "test",
        "DB_CONNECT_TIMEOUT": "25",
    })
    response = login(app.test_client(), "test1234", "test1234!")
    assert response.status_code == 503
    assert response.get_json()["code"] == "DB_TIMEOUT"


def test_logout_clears_session(client):
    login(client, "test1234", "test1234!")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401


def test_me_without_login(client):
    assert client.get("/api/auth/me").status_code == 401


def test_pages_served_but_source_hidden(client):
    assert client.get("/app/templates/auth/login.html").status_code == 200
    assert client.get("/app/static/js/pages/login.js").status_code == 200
    assert client.get("/app/__init__.py").status_code == 404
    assert client.get("/app/routes/auth.py").status_code == 404
    assert client.get("/app/templates/../routes/auth.py").status_code == 404
    assert client.get("/app/static/%2e%2e/__init__.py").status_code == 404


@pytest.mark.parametrize("endpoint", ["login", "signup"])
def test_auth_rejects_json_arrays(client, endpoint):
    response = client.post(f"/api/auth/{endpoint}", json=["unexpected"])
    assert response.status_code == 400


# ── 회원가입 ──────────────────────────────────────────────────
def signup(client, login_id, password):
    return client.post("/api/auth/signup", json={"loginId": login_id, "password": password})


def test_check_id(client):
    assert client.get("/api/auth/check-id?loginId=newuser1").get_json() == {"available": True}
    assert client.get("/api/auth/check-id?loginId=test1234").get_json() == {"available": False}


def test_check_id_invalid_format(client):
    res = client.get("/api/auth/check-id?loginId=AB")
    assert res.status_code == 400
    assert res.get_json()["code"] == "INVALID_LOGIN_ID"


def test_signup_then_login(client):
    res = signup(client, "newuser1", "newpass1!")
    assert res.status_code == 201
    assert res.get_json()["user"]["loginId"] == "newuser1"
    assert login(client, "newuser1", "newpass1!").status_code == 200


def test_signup_duplicate(client):
    res = signup(client, "test1234", "another1!")
    assert res.status_code == 409
    assert res.get_json()["code"] == "DUPLICATE_LOGIN_ID"


@pytest.mark.parametrize("password", ["short1!", "nospecial123", "nonumber!!", "has space1 !"])
def test_signup_invalid_password(client, password):
    res = signup(client, "newuser2", password)
    assert res.status_code == 400
    assert res.get_json()["code"] == "INVALID_PASSWORD"


def test_signup_invalid_id(client):
    res = signup(client, "UPPER123", "newpass1!")
    assert res.status_code == 400
    assert res.get_json()["code"] == "INVALID_LOGIN_ID"
