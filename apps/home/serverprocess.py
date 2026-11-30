"""Load finished AutoRecon/nmap results that clients rsync to this server.

Layout of RESULTS_DIR (written by the client scripts):

    finished/<client_vpn_ip>                     empty marker: this client's scan is complete
    <client_vpn_ip>/results/<host_ip>/scans/_full_tcp_nmap.txt

Each finished client is loaded in one transaction. Its marker is removed only
after the commit succeeds, so a failed load is retried on the next run.
"""

import logging
import os
import re
import threading
from datetime import datetime, timedelta

from apps import db
from apps.authentication.models import Client, Host, HostLog, Service, ServiceLog

log = logging.getLogger(__name__)

_ingest_lock = threading.Lock()

# "22/tcp   open  ssh   OpenSSH 8.2p1" -> port, protocol, state, service name
PORT_LINE = re.compile(r'^[ \t]*(\d+)/([a-z]+)[ \t]+(\S+)(?:[ \t]+(\S+))?', re.MULTILINE)
MAC_LINE = re.compile(r'MAC Address: ([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})')
# Folder names become database values and page text: allow IPs and hostnames only.
SAFE_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$')
SCAN_FILE = os.path.join('scans', '_full_tcp_nmap.txt')


def parse_services(text):
    """Return one dict per open port line, ignoring repeated port/protocol pairs."""
    services = []
    seen = set()
    for port, protocol, state, name in PORT_LINE.findall(text):
        if (port, protocol) in seen:
            continue
        seen.add((port, protocol))
        services.append({'port': port, 'protocol': protocol,
                         'status': state, 'name': name or 'unknown'})
    return services


def parse_mac(text):
    match = MAC_LINE.search(text)
    return match.group(1) if match else None


def _get_or_create(model, **values):
    obj = db.session.execute(db.select(model).filter_by(**values)).scalar_one_or_none()
    if obj is None:
        obj = model(**values)
        db.session.add(obj)
        db.session.flush()
    return obj


def _scan_time(client):
    """One timestamp for the whole scan, always later than the client's previous scan."""
    now = datetime.now().replace(microsecond=0)
    if client.CLIENT_ID is None:
        return now
    last = db.session.execute(
        db.select(db.func.max(HostLog.TIMESTAMP))
        .join(Host, Host.HOST_ID == HostLog.HOST_ID)
        .where(Host.CLIENT_ID == client.CLIENT_ID)
    ).scalar()
    if last is not None and last >= now:
        return last + timedelta(seconds=1)
    return now


def ingest_client(results_dir, client_ip):
    """Load every host scan of one client. Returns the number of hosts loaded."""
    hosts_dir = os.path.join(results_dir, client_ip, 'results')
    try:
        host_names = sorted(os.listdir(hosts_dir))
    except FileNotFoundError:
        log.warning('No results folder for client %s; skipping.', client_ip)
        return 0

    client = _get_or_create(Client, IP_VPN=client_ip)
    scan_time = _scan_time(client)
    loaded = 0
    for host_ip in host_names:
        if not SAFE_NAME.match(host_ip):
            log.warning('Skipping unexpected folder %r for client %s.', host_ip, client_ip)
            continue
        scan_file = os.path.join(hosts_dir, host_ip, SCAN_FILE)
        try:
            with open(scan_file, encoding='utf-8', errors='replace') as handle:
                text = handle.read()
        except FileNotFoundError:
            log.info('Host %s of client %s has no full TCP scan; skipping.', host_ip, client_ip)
            continue

        host = _get_or_create(Host, HOST_IP=host_ip, CLIENT_ID=client.CLIENT_ID)
        db.session.add(HostLog(HOST_ID=host.HOST_ID, HADDRS=parse_mac(text),
                               STATUS='online', TIMESTAMP=scan_time))
        for found in parse_services(text):
            service = _get_or_create(Service, HOST_ID=host.HOST_ID,
                                     PORT=found['port'], PROTOCOL=found['protocol'])
            db.session.add(ServiceLog(SERVICIOS_ID=service.SERVICIOS_ID, TIMESTAMP=scan_time,
                                      STATUS=found['status'], NOMBRE=found['name']))
        loaded += 1
    return loaded


def ingest_finished_scans(results_dir):
    """Load every client that has a finished marker. Safe to call from a request or cron."""
    summary = {'clients': 0, 'hosts': 0}
    if not _ingest_lock.acquire(blocking=False):
        return summary  # another thread is already loading
    try:
        finished_dir = os.path.join(results_dir, 'finished')
        try:
            markers = sorted(os.listdir(finished_dir))
        except FileNotFoundError:
            return summary

        for client_ip in markers:
            if not SAFE_NAME.match(client_ip):
                log.warning('Skipping unexpected marker %r.', client_ip)
                continue
            try:
                hosts = ingest_client(results_dir, client_ip)
                db.session.commit()
            except Exception:
                db.session.rollback()
                log.exception('Loading results for client %s failed; will retry.', client_ip)
                continue
            try:
                os.remove(os.path.join(finished_dir, client_ip))
            except OSError:
                log.exception('Could not remove the finished marker for %s.', client_ip)
            summary['clients'] += 1
            summary['hosts'] += hosts
        return summary
    finally:
        _ingest_lock.release()
