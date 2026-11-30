# Rsync over VPN: Network Reconnaissance Dashboard

[![CI](https://github.com/Jeann-Carlos/RsyncOverVpnWebsite/actions/workflows/ci.yml/badge.svg)](https://github.com/Jeann-Carlos/RsyncOverVpnWebsite/actions/workflows/ci.yml)

Undergraduate research project (University of Puerto Rico, Río Piedras) on reaching restricted networks without opening them to the internet. A client machine inside the restricted network connects out to an OpenVPN server, scans its local network with AutoRecon/nmap, and sends the results back over the tunnel with restricted rsync (`rrsync`). This repository is the server-side web dashboard: it loads the finished scans into MariaDB and shows each owner the hosts, open services, and changes between scans for their network.

```
 restricted network                          VPN server
 ┌──────────────────────┐   OpenVPN tunnel   ┌─────────────────────────────────────┐
 │ client: AutoRecon    │ ─────────────────► │ rrsync user: results/<client_ip>/…  │
 │ scans the local LAN  │   rsync (rrsync)   │ results/finished/<client_ip> marker │
 └──────────────────────┘                    │            │                        │
                                             │            ▼                        │
                                             │ Flask dashboard ──► MariaDB         │
                                             └─────────────────────────────────────┘
```

## Features

- **Per-owner access:** each account is linked to one VPN client and can only see that client's network. Other servers return 404.
- **Scan ingestion:** finished results are parsed from `_full_tcp_nmap.txt` (open ports, protocol, state, service name, and MAC address) and stored per host. Each client is loaded in one transaction, and its `finished` marker is removed only after the commit.
- **Change alerts:** compares the last two scans and lists hosts that are new or changed, services that appeared, and services that disappeared.
- **Host history:** times each host was seen, the latest state of every service, and the full service history.
- **Two ways to load scans:** automatically when the servers page is opened, or from cron with `flask --app run ingest-scans`.
- **Hardened sign-in:** hashed passwords (PBKDF2-HMAC-SHA512), CSRF protection on every form, session reset at login, and optional closed registration.

## Tech stack

Python 3.12+, Flask 3, Flask-Login, Flask-WTF, SQLAlchemy 2, MariaDB (PyMySQL) or SQLite, Gunicorn, nginx, Docker Compose, pytest, GitHub Actions. The UI is based on the Argon Dashboard template by Creative Tim / AppSeed.

## Getting started

### Local (SQLite)

```bash
git clone https://github.com/Jeann-Carlos/RsyncOverVpnWebsite.git
cd RsyncOverVpnWebsite
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # set SECRET_KEY; leave DB_NAME empty for SQLite
flask --app run run --debug
```

Open http://127.0.0.1:5000, create an account, then link it to a VPN client:

```bash
flask --app run assign-client <username> <client_vpn_ip>
```

### Docker Compose (MariaDB + Gunicorn + nginx)

```bash
cp .env.example .env               # set SECRET_KEY and DB_PASS
docker compose up -d --build
docker compose exec app flask --app run assign-client <username> <client_vpn_ip>
```

The dashboard is served on port 85. `RESULTS_DIR_HOST` is the folder the clients rsync into; it is mounted read-write at `/results` so finished markers can be removed. The container runs as UID 1000, so that user needs write access to `results/finished/`.

### Loading scans from cron

Set `INGEST_ON_REQUEST=False` and run the loader on a schedule instead, for example every 3 minutes:

```cron
*/3 * * * * cd /opt/RsyncOverVpnWebsite && .venv/bin/flask --app run ingest-scans >> /var/log/rsync-ingest.log 2>&1
```

### Results layout

The client scripts leave this layout in `RESULTS_DIR`:

```
results/
├── finished/<client_vpn_ip>                                  # empty file: scan complete
└── <client_vpn_ip>/results/<host_ip>/scans/_full_tcp_nmap.txt
```

The VPN, rrsync, and client scan scripts (OpenVPN installer, AutoRecon wrapper, crontab, and disk quota setup) are part of the separate research repository and are not included here.

## Configuration

Settings are read from environment variables or `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | random per run | Signs sessions and CSRF tokens. Set it in production. |
| `DEBUG` | `False` | Debug mode. Never enable in production. |
| `DATABASE_URL` | none | Full SQLAlchemy URL. Overrides the `DB_*` settings. |
| `DB_ENGINE`, `DB_NAME`, `DB_HOST`, `DB_PORT`, `DB_USERNAME`, `DB_PASS` | `mysql`, none, `localhost`, `3306`, `root`, none | MariaDB/MySQL connection. Without `DB_NAME`, a local SQLite file is used. |
| `RESULTS_DIR` | `/home/client_rrsync/results` | Folder the clients rsync into. |
| `INGEST_ON_REQUEST` | `True` | Load finished scans when the servers page is opened. |
| `ALLOW_REGISTRATION` | `True` | Set to `False` once your accounts exist. |
| `SESSION_COOKIE_SECURE` | `False` | Set to `True` when served over HTTPS. |

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The tests cover sign-in and registration, CSRF, per-owner access, scan parsing and ingestion, and the alert comparison. They use a temporary SQLite database and a generated results folder, so no MariaDB server is needed. CI runs them on Python 3.12 and 3.14.

## Project structure

```
apps/
├── __init__.py            # app factory, extensions, CLI registration
├── config.py              # settings from the environment
├── commands.py            # flask ingest-scans / assign-client
├── authentication/        # users, sign-in, registration, data models
├── home/
│   ├── routes.py          # dashboard pages with ownership checks
│   ├── queries.py         # read-only reports (hosts, services, alerts)
│   └── serverprocess.py   # parses and loads finished scan results
├── static/                # Argon Dashboard assets
└── templates/
tests/                     # pytest suite
docker-compose.yml, Dockerfile, gunicorn-cfg.py, nginx/
```

## Credits and license

Research project by Jeann Carlos Hernández Franco at the University of Puerto Rico, Río Piedras. The dashboard UI is built on [Argon Dashboard Flask](https://github.com/app-generator/argon-dashboard-flask) by Creative Tim / AppSeed, released under the MIT License (see `LICENSE.md`).
