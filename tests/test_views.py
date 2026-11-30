import shutil

import pytest

from apps.home.queries import client_template_handler, server_alert_template_handler
from tests.conftest import login, register, write_scan

SERVER = '10.8.0.2'
HOST = '192.168.1.10'
OTHER_HOST = '192.168.1.11'


def cli(app, *args):
    result = app.test_cli_runner().invoke(args=list(args))
    assert result.exit_code == 0, result.output
    return result.output


@pytest.fixture
def owner(app, client, results_dir):
    """alice can see SERVER, which has one finished scan of two hosts."""
    register(client)
    assert 'can now see server' in cli(app, 'assign-client', 'alice', SERVER)
    write_scan(results_dir, SERVER, HOST,
               [('22', 'tcp', 'open', 'ssh'), ('80', 'tcp', 'open', 'http')], mac='AA:BB:CC:00:11:22')
    write_scan(results_dir, SERVER, OTHER_HOST, [('3389', 'tcp', 'open', 'ms-wbt-server')])
    assert 'Loaded 1 client(s) and 2 host scan(s).' in cli(app, 'ingest-scans')
    login(client)
    return client


def test_owner_sees_server_hosts_and_services(owner):
    page = owner.get('/servers')
    assert page.status_code == 200
    assert SERVER.encode() in page.data

    page = owner.get('/servers/' + SERVER)
    assert page.status_code == 200
    assert HOST.encode() in page.data and OTHER_HOST.encode() in page.data

    page = owner.get('/servers/{}/{}'.format(SERVER, HOST))
    assert page.status_code == 200
    assert b'ssh' in page.data and b'http' in page.data

    assert owner.get('/servers/{}/alerts'.format(SERVER)).status_code == 200


def test_unknown_host_is_404(owner):
    assert owner.get('/servers/{}/192.168.1.99'.format(SERVER)).status_code == 404


def test_other_users_cannot_see_the_server(app, owner):
    owner.get('/logout')
    register(owner, username='bob', email='bob@example.com')
    login(owner, username='bob')

    page = owner.get('/servers')
    assert page.status_code == 200
    assert b'No servers are linked' in page.data
    assert SERVER.encode() not in page.data
    assert owner.get('/servers/' + SERVER).status_code == 404
    assert owner.get('/servers/{}/alerts'.format(SERVER)).status_code == 404
    assert owner.get('/servers/{}/{}'.format(SERVER, HOST)).status_code == 404


def test_alerts_compare_the_last_two_scans(app, owner, results_dir):
    with app.app_context():
        hosts, added, removed = server_alert_template_handler(1)
        assert len(hosts) == 2  # first scan: everything is new
        assert removed == []

    # Second scan: port 80 closed, 443 opened, OTHER_HOST gone.
    shutil.rmtree(results_dir / SERVER / 'results' / OTHER_HOST)
    write_scan(results_dir, SERVER, HOST,
               [('22', 'tcp', 'open', 'ssh'), ('443', 'tcp', 'open', 'https')], mac='AA:BB:CC:00:11:22')
    cli(app, 'ingest-scans')

    with app.app_context():
        hosts, added, removed = server_alert_template_handler(1)
        assert hosts == []  # HOST unchanged
        assert [(row[0], row[1], row[3]) for row in added] == [(HOST, '443', 'https')]
        assert [(row[0], row[1], row[3]) for row in removed] == [
            (HOST, '80', 'http'), (OTHER_HOST, '3389', 'ms-wbt-server')]

        host_rows, status_rows = client_template_handler(1)
        assert [row[0] for row in host_rows] == [HOST, OTHER_HOST]
        assert {row[0]: row[3] for row in status_rows} == {
            HOST: 'online', OTHER_HOST: 'not in latest scan'}

    page = owner.get('/servers/{}/alerts'.format(SERVER))
    assert b'https' in page.data and b'No host changes.' in page.data


def test_servers_page_loads_scans_when_enabled(make_app, results_dir):
    app = make_app(INGEST_ON_REQUEST=True)
    client = app.test_client()
    register(client)
    cli(app, 'assign-client', 'alice', SERVER)
    write_scan(results_dir, SERVER, HOST, [('22', 'tcp', 'open', 'ssh')])
    login(client)

    page = client.get('/servers/' + SERVER)
    assert HOST.encode() not in page.data
    client.get('/servers')
    assert not (results_dir / 'finished' / SERVER).exists()
    assert HOST.encode() in client.get('/servers/' + SERVER).data


def test_assign_client_rejects_unknown_user(app):
    result = app.test_cli_runner().invoke(args=['assign-client', 'nobody', SERVER])
    assert result.exit_code != 0
    assert 'No user named nobody' in result.output


def test_error_pages_have_no_external_links(owner):
    page = owner.get('/does-not-exist')
    assert page.status_code == 404
    assert b'appseed.us/support' not in page.data
