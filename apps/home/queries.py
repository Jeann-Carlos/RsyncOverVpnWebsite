"""Read-only queries behind the dashboard pages.

Every function takes a CLIENT_ID that the caller has already checked belongs to
the current user, and returns plain lists so the templates can unpack rows.
"""

from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import aliased

from apps import db
from apps.authentication.models import Client, Host, HostLog, Service, ServiceLog


def _rows(statement):
    return [list(row) for row in db.session.execute(statement)]


def _latest_two(statement):
    """The two most recent distinct timestamps from a one-column select."""
    values = db.session.execute(statement.distinct().order_by(statement.selected_columns[0].desc())
                                .limit(2)).scalars().all()
    latest = values[0] if values else None
    previous = values[1] if len(values) > 1 else None
    return latest, previous


def servers_template_handler(user):
    """[CLIENT_ID, IP_VPN, hosts, services, alerts] for the server the user may see."""
    if user.CLIENT_ID is None:
        return []
    rows = _rows(
        select(Client.CLIENT_ID, Client.IP_VPN,
               func.count(Host.HOST_ID.distinct()),
               func.count(Service.SERVICIOS_ID.distinct()))
        .select_from(Client)
        .outerjoin(Host, Host.CLIENT_ID == Client.CLIENT_ID)
        .outerjoin(Service, Service.HOST_ID == Host.HOST_ID)
        .where(Client.CLIENT_ID == user.CLIENT_ID)
        .group_by(Client.CLIENT_ID, Client.IP_VPN)
    )
    for row in rows:
        hosts, added, removed = server_alert_template_handler(row[0])
        row.append(len(hosts) + len(added) + len(removed))
    return rows


def server_alert_template_handler(client_id):
    """What changed between the client's last two scans.

    Returns (hosts, added_services, removed_services):
      hosts:    [HOST_IP, MAC, STATUS, TIMESTAMP] new or changed in the latest scan
      services: [HOST_IP, PORT, PROTOCOL, NAME, STATUS, TIMESTAMP]
    With only one scan, everything in it counts as new.
    """
    latest, previous = _latest_two(
        select(HostLog.TIMESTAMP)
        .join(Host, Host.HOST_ID == HostLog.HOST_ID)
        .where(Host.CLIENT_ID == client_id)
    )
    hosts = []
    if latest is not None:
        now, before = aliased(HostLog), aliased(HostLog)
        statement = (
            select(Host.HOST_IP, now.HADDRS, now.STATUS, now.TIMESTAMP)
            .join(now, now.HOST_ID == Host.HOST_ID)
            .where(Host.CLIENT_ID == client_id, now.TIMESTAMP == latest)
            .order_by(Host.HOST_IP)
        )
        if previous is not None:
            unchanged = (
                select(before.LOG_ID)
                .where(before.HOST_ID == now.HOST_ID,
                       before.TIMESTAMP == previous,
                       before.STATUS.is_not_distinct_from(now.STATUS),
                       before.HADDRS.is_not_distinct_from(now.HADDRS))
            )
            statement = statement.where(~unchanged.exists())
        hosts = _rows(statement)

    latest, previous = _latest_two(
        select(ServiceLog.TIMESTAMP)
        .join(Service, Service.SERVICIOS_ID == ServiceLog.SERVICIOS_ID)
        .join(Host, Host.HOST_ID == Service.HOST_ID)
        .where(Host.CLIENT_ID == client_id)
    )
    added = _service_difference(client_id, latest, previous) if latest is not None else []
    removed = _service_difference(client_id, previous, latest) if previous is not None else []
    return hosts, added, removed


def _service_difference(client_id, in_scan, not_in_scan):
    """Service states recorded at `in_scan` with no identical state at `not_in_scan`."""
    log, other = aliased(ServiceLog), aliased(ServiceLog)
    statement = (
        select(Host.HOST_IP, Service.PORT, Service.PROTOCOL, log.NOMBRE, log.STATUS, log.TIMESTAMP)
        .join(Service, Service.SERVICIOS_ID == log.SERVICIOS_ID)
        .join(Host, Host.HOST_ID == Service.HOST_ID)
        .where(Host.CLIENT_ID == client_id, log.TIMESTAMP == in_scan)
        .order_by(Host.HOST_IP, cast(Service.PORT, Integer))
    )
    if not_in_scan is not None:
        same = (
            select(other.SERVICIOS_ID)
            .where(other.SERVICIOS_ID == log.SERVICIOS_ID,
                   other.TIMESTAMP == not_in_scan,
                   other.STATUS.is_not_distinct_from(log.STATUS),
                   other.NOMBRE.is_not_distinct_from(log.NOMBRE))
        )
        statement = statement.where(~same.exists())
    return _rows(statement)


def find_host(client_id, host_ip):
    return db.session.execute(
        select(Host).filter_by(CLIENT_ID=client_id, HOST_IP=host_ip)
    ).scalar_one_or_none()


def client_services_template_handler(host_id):
    """(latest state per service, full history) as [NAME, TIMESTAMP, STATUS, PORT, PROTOCOL]."""
    newest_first = func.row_number().over(
        partition_by=ServiceLog.SERVICIOS_ID,
        order_by=ServiceLog.TIMESTAMP.desc(),
    ).label('newest_first')
    ranked = (
        select(ServiceLog.NOMBRE, ServiceLog.TIMESTAMP, ServiceLog.STATUS,
               Service.PORT, Service.PROTOCOL, newest_first)
        .join(Service, Service.SERVICIOS_ID == ServiceLog.SERVICIOS_ID)
        .where(Service.HOST_ID == host_id)
        .subquery()
    )
    latest = _rows(
        select(ranked.c.NOMBRE, ranked.c.TIMESTAMP, ranked.c.STATUS, ranked.c.PORT, ranked.c.PROTOCOL)
        .where(ranked.c.newest_first == 1)
        .order_by(cast(ranked.c.PORT, Integer))
    )
    history = _rows(
        select(ServiceLog.NOMBRE, ServiceLog.TIMESTAMP, ServiceLog.STATUS,
               Service.PORT, Service.PROTOCOL)
        .join(Service, Service.SERVICIOS_ID == ServiceLog.SERVICIOS_ID)
        .where(Service.HOST_ID == host_id)
        .order_by(ServiceLog.TIMESTAMP.desc(), cast(Service.PORT, Integer))
    )
    return latest, history


def client_template_handler(client_id):
    """Hosts behind one client.

    Returns (hosts, latest_status):
      hosts:         [HOST_IP, times seen, services]
      latest_status: [HOST_IP, MAC, last seen, status]; hosts missing from the
                     latest scan are reported as such instead of 'online'.
    """
    hosts = _rows(
        select(Host.HOST_IP,
               func.count(HostLog.LOG_ID.distinct()),
               func.count(Service.SERVICIOS_ID.distinct()))
        .outerjoin(HostLog, HostLog.HOST_ID == Host.HOST_ID)
        .outerjoin(Service, Service.HOST_ID == Host.HOST_ID)
        .where(Host.CLIENT_ID == client_id)
        .group_by(Host.HOST_ID, Host.HOST_IP)
        .order_by(Host.HOST_IP)
    )

    newest_first = func.row_number().over(
        partition_by=HostLog.HOST_ID,
        order_by=(HostLog.TIMESTAMP.desc(), HostLog.LOG_ID.desc()),
    ).label('newest_first')
    ranked = (
        select(Host.HOST_IP, HostLog.HADDRS, HostLog.TIMESTAMP, HostLog.STATUS, newest_first)
        .join(HostLog, HostLog.HOST_ID == Host.HOST_ID)
        .where(Host.CLIENT_ID == client_id)
        .subquery()
    )
    latest_status = _rows(
        select(ranked.c.HOST_IP, ranked.c.HADDRS, ranked.c.TIMESTAMP, ranked.c.STATUS)
        .where(ranked.c.newest_first == 1)
        .order_by(ranked.c.HOST_IP)
    )
    if latest_status:
        last_scan = max(row[2] for row in latest_status)
        for row in latest_status:
            if row[2] != last_scan:
                row[3] = 'not in latest scan'
    return hosts, latest_status
