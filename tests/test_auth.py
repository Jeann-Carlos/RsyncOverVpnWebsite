from apps import db
from apps.authentication.models import Users
from tests.conftest import login, register


def test_register_login_logout(client):
    response = register(client)
    assert b'Account created' in response.data

    response = login(client)
    assert response.status_code == 302
    assert response.headers['Location'].endswith('/servers')
    assert client.get('/servers').status_code == 200

    response = client.get('/logout')
    assert response.headers['Location'].endswith('/login')
    assert client.get('/servers').status_code == 302


def test_password_is_hashed(app, client):
    register(client)
    with app.app_context():
        user = db.session.execute(db.select(Users).filter_by(USERNAME='alice')).scalar_one()
        assert user.PASSWORD != 'password123'
        assert len(user.PASSWORD) > 64


def test_wrong_password_is_rejected(client):
    register(client)
    response = login(client, password='not-the-password')
    assert response.status_code == 200
    assert b'Wrong username or password' in response.data
    assert client.get('/servers').status_code == 302


def test_duplicate_username_and_email(client):
    register(client)
    response = register(client, email='other@example.com')
    assert b'Username already registered' in response.data
    response = register(client, username='bob')
    assert b'Email already registered' in response.data


def test_short_password_is_rejected(app, client):
    response = register(client, password='short')
    assert b'Check the form' in response.data
    with app.app_context():
        assert db.session.execute(db.select(Users)).first() is None


def test_pages_require_login(client):
    for url in ('/servers', '/servers/10.8.0.2', '/servers/10.8.0.2/alerts'):
        response = client.get(url)
        assert response.status_code == 302
        assert '/login' in response.headers['Location']


def test_username_in_request_does_not_log_in(client):
    """The old request_loader logged anyone in who sent a known username."""
    register(client)
    response = client.get('/servers', query_string={'username': 'alice'},
                          headers={'Authorization': 'alice'})
    assert response.status_code == 302


def test_registration_can_be_disabled(make_app):
    client = make_app(ALLOW_REGISTRATION=False).test_client()
    assert client.get('/register').status_code == 404
    assert register(client).status_code == 404


def test_csrf_is_enforced(make_app):
    client = make_app(WTF_CSRF_ENABLED=True).test_client()
    assert login(client).status_code == 400
