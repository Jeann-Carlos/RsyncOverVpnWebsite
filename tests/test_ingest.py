from apps import db
from apps.authentication.models import Client, Host, HostLog, Service, ServiceLog
from apps.home.serverprocess import ingest_finished_scans, parse_mac, parse_services
from tests.conftest import finish, write_scan

MAC = 'AA:BB:CC:00:11:22'


def count(model):
    return db.session.execute(db.select(db.func.count()).select_from(model)).scalar()


def test_parse_services_skips_script_output_and_duplicates():
    text = (
        'PORT    STATE SERVICE VERSION\n'
        '22/tcp  open  ssh     OpenSSH 9.6\n'
        '|_ssh-hostkey: 2048 aa:bb (RSA) 80/tcp\n'
        '80/tcp  open  http\n'
        '22/tcp  open  ssh     OpenSSH 9.6\n'
        '53/udp  open|filtered domain\n'
    )
    assert parse_services(text) == [
        {'port': '22', 'protocol': 'tcp', 'status': 'open', 'name': 'ssh'},
        {'port': '80', 'protocol': 'tcp', 'status': 'open', 'name': 'http'},
        {'port': '53', 'protocol': 'udp', 'status': 'open|filtered', 'name': 'domain'},
    ]


def test_parse_mac():
    assert parse_mac('MAC Address: {} (Vendor)'.format(MAC)) == MAC
    assert parse_mac('no address here') is None


def test_ingest_loads_rows_and_removes_marker(app, results_dir):
    write_scan(results_dir, '10.8.0.2', '192.168.1.10',
               [('22', 'tcp', 'open', 'ssh'), ('80', 'tcp', 'open', 'http')], mac=MAC)
    write_scan(results_dir, '10.8.0.2', '192.168.1.11', [('443', 'tcp', 'open', 'https')])

    with app.app_context():
        summary = ingest_finished_scans(str(results_dir))
        assert summary == {'clients': 1, 'hosts': 2}
        assert count(Client) == 1
        assert count(Host) == 2
        assert count(Service) == 3
        assert count(ServiceLog) == 3
        logs = db.session.execute(db.select(HostLog).order_by(HostLog.HOST_ID)).scalars().all()
        assert [log.HADDRS for log in logs] == [MAC, None]
        assert {log.STATUS for log in logs} == {'online'}
        assert len({log.TIMESTAMP for log in logs}) == 1

    assert not (results_dir / 'finished' / '10.8.0.2').exists()


def test_second_scan_reuses_hosts_and_services(app, results_dir):
    write_scan(results_dir, '10.8.0.2', '192.168.1.10', [('22', 'tcp', 'open', 'ssh')])
    with app.app_context():
        ingest_finished_scans(str(results_dir))
        finish(results_dir, '10.8.0.2')
        ingest_finished_scans(str(results_dir))
        assert count(Host) == 1
        assert count(Service) == 1
        assert count(ServiceLog) == 2
        times = db.session.execute(db.select(HostLog.TIMESTAMP)).scalars().all()
        assert len(set(times)) == 2


def test_unfinished_clients_are_not_loaded(app, results_dir):
    write_scan(results_dir, '10.8.0.2', '192.168.1.10', [('22', 'tcp', 'open', 'ssh')],
               finished=False)
    with app.app_context():
        assert ingest_finished_scans(str(results_dir)) == {'clients': 0, 'hosts': 0}
        assert count(Host) == 0


def test_missing_folders_do_not_crash(app, results_dir, tmp_path):
    with app.app_context():
        assert ingest_finished_scans(str(tmp_path / 'nowhere')) == {'clients': 0, 'hosts': 0}
        finish(results_dir, '10.8.0.9')  # marker without results
        (results_dir / '10.8.0.3' / 'results' / '192.168.1.5').mkdir(parents=True)
        finish(results_dir, '10.8.0.3')  # host folder without a scan file
        ingest_finished_scans(str(results_dir))
        assert count(Host) == 0


def test_unexpected_marker_names_are_ignored(app, results_dir):
    write_scan(results_dir, '10.8.0.2', '192.168.1.10', [('22', 'tcp', 'open', 'ssh')],
               finished=False)
    (results_dir / 'finished').mkdir()
    (results_dir / 'finished' / '.hidden').write_text('')
    with app.app_context():
        assert ingest_finished_scans(str(results_dir)) == {'clients': 0, 'hosts': 0}
    assert (results_dir / 'finished' / '.hidden').exists()
