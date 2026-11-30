"""Command line tasks: flask --app run <command>."""

import click
from flask import current_app
from flask.cli import with_appcontext

from apps import db
from apps.authentication.models import Client, Users
from apps.home.serverprocess import ingest_finished_scans


@click.command('ingest-scans')
@with_appcontext
def ingest_scans_command():
    """Load finished scan results into the database (for cron)."""
    summary = ingest_finished_scans(current_app.config['RESULTS_DIR'])
    click.echo('Loaded {clients} client(s) and {hosts} host scan(s).'.format(**summary))


@click.command('assign-client')
@with_appcontext
@click.argument('username')
@click.argument('vpn_ip')
def assign_client_command(username, vpn_ip):
    """Let USERNAME see the server with the VPN address VPN_IP."""
    user = db.session.execute(db.select(Users).filter_by(USERNAME=username)).scalar_one_or_none()
    if user is None:
        raise click.ClickException('No user named {}.'.format(username))
    client = db.session.execute(db.select(Client).filter_by(IP_VPN=vpn_ip)).scalar_one_or_none()
    if client is None:
        client = Client(IP_VPN=vpn_ip)
        db.session.add(client)
        db.session.flush()
    user.CLIENT_ID = client.CLIENT_ID
    db.session.commit()
    click.echo('{} can now see server {}.'.format(username, vpn_ip))
