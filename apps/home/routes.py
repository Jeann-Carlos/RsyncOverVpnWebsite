from flask import abort, current_app, redirect, render_template, url_for
from flask_login import current_user, login_required

from apps import db
from apps.authentication.models import Client
from apps.home import blueprint, serverprocess
from apps.home.queries import (
    client_services_template_handler,
    client_template_handler,
    find_host,
    server_alert_template_handler,
    servers_template_handler,
)


def owned_client_or_404(server):
    """Return the client with VPN address `server` if the current user may see it."""
    client = db.session.execute(db.select(Client).filter_by(IP_VPN=server)).scalar_one_or_none()
    if client is None or current_user.CLIENT_ID != client.CLIENT_ID:
        abort(404)
    return client


@blueprint.route('/servers')
@login_required
def index():
    """Servers the logged-in user can see. Loads finished scans first when enabled."""
    if current_app.config.get('INGEST_ON_REQUEST', True):
        try:
            serverprocess.ingest_finished_scans(current_app.config['RESULTS_DIR'])
        except Exception:
            db.session.rollback()
            current_app.logger.exception('Loading scan results failed')

    server_host_data = servers_template_handler(current_user)
    return render_template('home/servers.html', segment='servers',
                           server_host_data=server_host_data)


@blueprint.route('/servers/<server>')
@login_required
def server_template(server):
    """Hosts found behind one server, with their latest status."""
    client = owned_client_or_404(server)
    client_host_data, client_log_host_data = client_template_handler(client.CLIENT_ID)
    return render_template('home/server.html', segment='servers', server=server,
                           client_host_data=client_host_data,
                           client_log_host_data=client_log_host_data)


@blueprint.route('/servers/<server>/alerts')
@login_required
def server_alerts_template(server):
    """What changed between the last two scans of one server."""
    client = owned_client_or_404(server)
    latest, added, removed = server_alert_template_handler(client.CLIENT_ID)
    return render_template('home/alerts.html', segment='servers', server=server,
                           latest_server_alert_data=latest,
                           added_server_services_alert_data=added,
                           removed_server_services_alert_data=removed)


@blueprint.route('/servers/<server>/<clientip>')
@login_required
def client_services_template(server, clientip):
    """Open ports of one host, latest state first, then the full history."""
    client = owned_client_or_404(server)
    host = find_host(client.CLIENT_ID, clientip)
    if host is None:
        abort(404)
    latest, history = client_services_template_handler(host.HOST_ID)
    return render_template('home/client_services.html', segment='servers',
                           server=server, clientip=clientip,
                           client_latest_services_data=latest,
                           client_all_services_data=history)


@blueprint.route('/login.html')
def login_redirection():
    return redirect(url_for('authentication_blueprint.login'))


@blueprint.route('/register.html')
def register_redirection():
    return redirect(url_for('authentication_blueprint.register'))
