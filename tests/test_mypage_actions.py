import pytest
from concurrent.futures import ThreadPoolExecutor

from app import create_app


@pytest.fixture
def app():
    return create_app({"TESTING": True, "SECRET_KEY": "mypage-test-key", "SEED_TEST_USERS": True,
                       "DB_HOST": "", "DB_NAME": "", "DB_USER": "", "DB_PASSWORD": ""})


def login(client, name="test1234", password="test1234!"):
    return client.post("/api/auth/login", json={"loginId": name, "password": password})


HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def test_password_authentication_validation_and_old_sessions(app):
    client = app.test_client()
    other_session = app.test_client()
    payload = {"currentPassword": "test1234!", "newPassword": "newpass9!"}
    assert client.post('/api/auth/password', json=payload, headers=HEADERS).status_code == 401
    assert login(client).status_code == 200
    assert login(other_session).status_code == 200
    assert client.post('/api/auth/password', json=payload).status_code == 403
    assert client.post('/api/auth/password', json=payload, headers={**HEADERS, 'Origin': 'https://evil.test'}).status_code == 403
    assert client.post('/api/auth/password', json={**payload, 'currentPassword': 'wrong'}, headers=HEADERS).status_code == 400
    assert client.post('/api/auth/password', json={**payload, 'newPassword': 'bad'}, headers=HEADERS).status_code == 400
    assert client.post('/api/auth/password', json=payload, headers=HEADERS).status_code == 200
    assert client.get('/api/auth/me').status_code == 200
    assert other_session.get('/api/auth/me').status_code == 401
    assert login(app.test_client(), password='test1234!').status_code == 401
    assert login(app.test_client(), password='newpass9!').status_code == 200


def test_withdraw_only_current_user_and_related_routes(app):
    client = app.test_client()
    other = app.test_client()
    assert login(client).status_code == 200
    assert login(other, 'eum2026', 'eum2026!!').status_code == 200
    routes = app.extensions['route_service'].routes
    own = routes.create(1, 'mine', 1, 2, {})
    theirs = routes.create(2, 'other', 1, 2, {})
    assert client.post('/api/auth/withdraw', json={'password':'wrong'}, headers=HEADERS).status_code == 400
    assert client.post('/api/auth/withdraw', json={'password':'test1234!'}).status_code == 403
    assert client.post('/api/auth/withdraw', json={'password':'test1234!', 'userId': 2}, headers=HEADERS).status_code == 200
    assert client.get('/api/auth/me').status_code == 401
    assert routes.find(1, own.id) is None
    assert routes.find(2, theirs.id) is not None
    assert other.get('/api/auth/me').status_code == 200
    assert client.post('/api/auth/withdraw', json={'password':'test1234!'}, headers=HEADERS).status_code == 401


def test_inquiries_use_session_identity_and_do_not_cache(app):
    class FakeItems:
        def my_inquiries(self, user_id):
            return [{'id': user_id, 'title': 'private'}]
    app.extensions['item_service'].repository = FakeItems()
    client = app.test_client()
    assert client.get('/api/items/inquiries/mine').status_code == 401
    login(client)
    response = client.get('/api/items/inquiries/mine?userId=2')
    assert response.status_code == 200
    assert response.get_json()['inquiries'] == [{'id': 1, 'title': 'private'}]
    assert response.headers['Cache-Control'] == 'no-store'


def test_password_repository_rejects_stale_concurrent_writes(app):
    users = app.extensions['auth_service'].users
    original = users.find_by_id(1).password_hash
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda new: users.replace_password(1, original, new), ['hash-a', 'hash-b']))
    assert sorted(outcomes) == [False, True]


def test_inquiries_database_error_is_not_empty_result(app):
    from app.repositories.mysql_item_repository import ItemRepositoryError

    class BrokenItems:
        def my_inquiries(self, user_id):
            raise ItemRepositoryError(timed_out=True)

    app.extensions['item_service'].repository = BrokenItems()
    client = app.test_client()
    login(client)
    response = client.get('/api/items/inquiries/mine')
    assert response.status_code == 503
    assert response.get_json()['code'] == 'DB_TIMEOUT'
