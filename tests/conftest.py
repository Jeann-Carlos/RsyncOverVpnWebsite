import pytest

from apps import create_app, db
from apps.config import Config


@pytest.fixture
def results_dir(tmp_path):
    path = tmp_path / 'results'
    path.mkdir()
    return path


@pytest.fixture
def make_app(tmp_path, results_dir):
    created = []

    def factory(**overrides):
        class TestConfig(Config):
            TESTING = True
            WTF_CSRF_ENABLED = False
            SECRET_KEY = 'test-secret-key'
            SQLALCHEMY_DATABASE_URI = 'sqlite:///' + str(tmp_path / 'test.db')
            ALLOW_REGISTRATION = True
            INGEST_ON_REQUEST = False
            RESULTS_DIR = str(results_dir)

        for key, value in overrides.items():
            setattr(TestConfig, key, value)
        app = create_app(TestConfig)
        created.append(app)
        return app

    yield factory
    for app in created:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, username='alice', email='alice@example.com', password='password123'):
    return client.post('/register', data={
        'username': username, 'email': email, 'password': password, 'register': 'Register',
    })


def login(client, username='alice', password='password123'):
    return client.post('/login', data={'username': username, 'password': password, 'login': 'Login'})


def write_scan(results_dir, client_ip, host_ip, ports, mac=None, finished=True):
    """Write a minimal nmap report the way the client scripts leave it after rsync."""
    scans = results_dir / client_ip / 'results' / host_ip / 'scans'
    scans.mkdir(parents=True, exist_ok=True)
    lines = [
        '# Nmap 7.94 scan initiated as: nmap -sC -sV -p- {}'.format(host_ip),
        'Nmap scan report for {}'.format(host_ip),
        'Not shown: 65533 closed tcp ports (reset)',
        'PORT    STATE SERVICE VERSION',
    ]
    for port, protocol, state, name in ports:
        lines.append('{}/{}  {}  {}  Example 1.0'.format(port, protocol, state, name))
        lines.append('|_{}-info: banner text with 99/tcp inside'.format(name))
    if mac:
        lines.append('MAC Address: {} (Example Vendor)'.format(mac))
    (scans / '_full_tcp_nmap.txt').write_text('\n'.join(lines) + '\n')
    if finished:
        finish(results_dir, client_ip)


def finish(results_dir, client_ip):
    (results_dir / 'finished').mkdir(exist_ok=True)
    (results_dir / 'finished' / client_ip).write_text('')
