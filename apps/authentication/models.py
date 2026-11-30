# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

from flask_login import UserMixin

from apps import db, login_manager
from apps.authentication.util import hash_pass


class Users(db.Model, UserMixin):

    __tablename__ = 'usuarios'

    id = db.Column(db.Integer, primary_key=True)
    USERNAME = db.Column(db.String(64), unique=True, nullable=False)
    EMAIL = db.Column(db.String(64), unique=True, nullable=False)
    PASSWORD = db.Column(db.String(300), nullable=False)
    # The client (VPN server) this account may see. Empty until an admin assigns one.
    CLIENT_ID = db.Column(db.Integer, db.ForeignKey('clientes.CLIENT_ID'), nullable=True)

    def __init__(self, username, email, password, client_id=None):
        self.USERNAME = username
        self.EMAIL = email
        self.PASSWORD = hash_pass(password)
        self.CLIENT_ID = client_id

    def __repr__(self):
        return str(self.USERNAME)


class Client(db.Model):
    """A client machine inside a restricted network, known by its VPN address."""
    __tablename__ = 'clientes'
    CLIENT_ID = db.Column(db.Integer, primary_key=True)
    IP_VPN = db.Column(db.String(64), unique=True, nullable=False)


class Host(db.Model):
    """A device found by a client's scan."""
    __tablename__ = 'host'
    __table_args__ = (db.UniqueConstraint('HOST_IP', 'CLIENT_ID'),)
    HOST_ID = db.Column(db.Integer, primary_key=True)
    HOST_IP = db.Column(db.String(64), nullable=False)
    CLIENT_ID = db.Column(db.Integer, db.ForeignKey('clientes.CLIENT_ID'), nullable=False)


class Service(db.Model):
    """An open port on a host."""
    __tablename__ = 'servicios'
    __table_args__ = (db.UniqueConstraint('HOST_ID', 'PORT', 'PROTOCOL'),)
    SERVICIOS_ID = db.Column(db.Integer, primary_key=True)
    PORT = db.Column(db.String(64), nullable=False)
    PROTOCOL = db.Column(db.String(64), nullable=False)
    HOST_ID = db.Column(db.Integer, db.ForeignKey('host.HOST_ID'), nullable=False)


class HostLog(db.Model):
    """One host seen in one scan."""
    __tablename__ = 'logs'
    LOG_ID = db.Column(db.Integer, primary_key=True)
    HOST_ID = db.Column(db.Integer, db.ForeignKey('host.HOST_ID'), nullable=False)
    STATUS = db.Column(db.String(300))
    HADDRS = db.Column(db.String(300))
    TIMESTAMP = db.Column(db.DateTime, server_default=db.func.now(), nullable=False)


class ServiceLog(db.Model):
    """One service state seen in one scan."""
    __tablename__ = 'log_servicios'
    SERVICIOS_ID = db.Column(db.Integer, db.ForeignKey('servicios.SERVICIOS_ID'), primary_key=True)
    TIMESTAMP = db.Column(db.DateTime, primary_key=True, server_default=db.func.now())
    STATUS = db.Column(db.String(64))
    NOMBRE = db.Column(db.String(64))


@login_manager.user_loader
def user_loader(user_id):
    try:
        return db.session.get(Users, int(user_id))
    except (TypeError, ValueError):
        return None
