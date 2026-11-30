# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

from importlib import import_module

from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


def register_extensions(app):
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)


def register_blueprints(app):
    for module_name in ('authentication', 'home'):
        module = import_module('apps.{}.routes'.format(module_name))
        app.register_blueprint(module.blueprint)


def register_commands(app):
    from apps.commands import assign_client_command, ingest_scans_command
    app.cli.add_command(ingest_scans_command)
    app.cli.add_command(assign_client_command)


def configure_database(app):
    # Flask 3 removed before_first_request: create missing tables once at startup.
    with app.app_context():
        db.create_all()


def create_app(config):
    app = Flask(__name__)
    app.config.from_object(config)
    if not app.config.get('SECRET_KEY_FROM_ENV', True):
        app.logger.warning('SECRET_KEY is not set; using a random key for this run.')
    register_extensions(app)
    register_blueprints(app)
    register_commands(app)
    configure_database(app)
    return app
