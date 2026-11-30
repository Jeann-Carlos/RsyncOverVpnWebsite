# -*- encoding: utf-8 -*-
"""
Copyright (c) 2019 - present AppSeed.us
"""

import os
import secrets
from urllib.parse import quote_plus

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv is optional
    load_dotenv = None

if load_dotenv:
    load_dotenv()


def env_flag(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def database_uri(basedir):
    """DATABASE_URL wins; otherwise build a MariaDB URL from DB_*; otherwise use local SQLite."""
    if os.getenv('DATABASE_URL'):
        return os.getenv('DATABASE_URL')
    if os.getenv('DB_NAME'):
        engine = os.getenv('DB_ENGINE', 'mysql+pymysql')
        if engine in ('mysql', 'mariadb'):
            engine = 'mysql+pymysql'
        return '{}://{}:{}@{}:{}/{}'.format(
            engine,
            quote_plus(os.getenv('DB_USERNAME', 'root')),
            quote_plus(os.getenv('DB_PASS', '')),
            os.getenv('DB_HOST', 'localhost'),
            os.getenv('DB_PORT', '3306'),
            os.getenv('DB_NAME'),
        )
    return 'sqlite:///' + os.path.join(basedir, 'db.sqlite3')


class Config(object):

    basedir = os.path.abspath(os.path.dirname(__file__))

    # Set SECRET_KEY in production. Without it a random key is generated at
    # startup and every session ends when the app restarts.
    SECRET_KEY_FROM_ENV = bool(os.getenv('SECRET_KEY'))
    SECRET_KEY = os.getenv('SECRET_KEY') or secrets.token_hex(32)

    SQLALCHEMY_DATABASE_URI = database_uri(basedir)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {'pool_pre_ping': True}

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = env_flag('SESSION_COOKIE_SECURE')
    REMEMBER_COOKIE_HTTPONLY = True

    # New accounts see no servers until they are linked to a client
    # (flask --app run assign-client USERNAME VPN_IP).
    ALLOW_REGISTRATION = env_flag('ALLOW_REGISTRATION', True)

    # Folder that the clients rsync their scan results into.
    RESULTS_DIR = os.getenv('RESULTS_DIR', '/home/client_rrsync/results')
    # Load finished scans when someone opens the servers page.
    INGEST_ON_REQUEST = env_flag('INGEST_ON_REQUEST', True)


class ProductionConfig(Config):
    DEBUG = False
    REMEMBER_COOKIE_DURATION = 3600


class DebugConfig(Config):
    DEBUG = True


# Load all possible configurations
config_dict = {
    'Production': ProductionConfig,
    'Debug': DebugConfig
}
