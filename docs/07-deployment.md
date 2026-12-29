# 07 – Running SlágerSor on a server (reverse proxy, domain, data)

Status: prepared, not yet deployed. This document explains how the application is
built to run behind a reverse proxy on a **dedicated domain**, how the databases are
kept in a **separate repository** (so the code repo stays small), and how to move
everything to another machine.

## 1. Pieces

| Piece | Where | Notes |
| --- | --- | --- |
| **Application code** | this repository (`gume/SlagerSor`) | Python package `slagersor`, console (`/`), party game (`/play`), collector CLI. |
| **Catalog data** | separate **private** repository [`gume/SlagerSor-data`](https://github.com/gume/SlagerSor-data) (see §4) | SQLite databases, the global song cache and (optionally) preview clips. Never committed to the code repo (`data/` is git-ignored). |
| **Reverse proxy** | nginx / Caddy / Traefik on the server | TLS, the domain name, and forwarding to `slagersor-web` on `127.0.0.1:8765`. |
| **Application process** | `slagersor-web` (uvicorn) | Systemd service or container; only listens on localhost. |

The public URL only depends on the proxy. The app is happy behind:

* a dedicated domain at the root (`https://slager.example.com/` and `/play`);
* a sub-path (`https://example.com/slagersor/`) using `SLAGERSOR_ROOT_PATH`;
* plain HTTP on a private network (development).

No host name, port or origin is hard-coded in the frontend: pages reference assets and
API endpoints with absolute paths (`/assets/...`, `/api/...`, `/play/assets/...`), so the
proxy forwards the domain root as-is.

## 2. Configuration for a proxy deployment

`.env` (never commit it; `.env` is git-ignored):

```bash
SLAGERSOR_USER_AGENT=SlagerSor/0.1 ( https://github.com/gume/SlagerSor )
SLAGERSOR_DATA_DIR=/srv/slagersor/data        # checkout of the data repo
SLAGERSOR_DATABASE_URL=sqlite:////srv/slagersor/data/databases/billboard.db
SLAGERSOR_WEB_HOST=127.0.0.1                  # only the proxy talks to it
SLAGERSOR_WEB_PORT=8765
# Behind a proxy (only enable when nothing but the proxy can reach the port):
SLAGERSOR_PROXY_HEADERS=1                     # trust X-Forwarded-For/Proto/Host
SLAGERSOR_FORWARDED_ALLOW_IPS=127.0.0.1       # the proxy's address ("*" for docker)
# Optional: when the app is mounted under a path prefix
# SLAGERSOR_ROOT_PATH=/slagersor
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `SLAGERSOR_WEB_HOST` / `SLAGERSOR_WEB_PORT` | `127.0.0.1` / `8765` | uvicorn bind address. |
| `SLAGERSOR_PROXY_HEADERS` | `0` | trust `X-Forwarded-*` headers (client IP, scheme, host). |
| `SLAGERSOR_FORWARDED_ALLOW_IPS` | `127.0.0.1` | which proxy addresses are trusted. |
| `SLAGERSOR_ROOT_PATH` | empty | path prefix when mounted under a sub-path. |
| `SLAGERSOR_WEB_LOG_LEVEL` | `info` | uvicorn log level. |
| `SLAGERSOR_LOG_FILE` | `<data_dir>/logs/slagersor.log` | persistent rotating application log (identify/LLM/Discogs/YouTube errors, API jobs, warnings). |
| `SLAGERSOR_LOG_LEVEL` | `INFO` | application log level for the persistent file. |
| `SLAGERSOR_WEB_LOG` | `<checkout>/data/logs/web.log` | process stdout/stderr log written by `start.sh`. |
| `SLAGERSOR_CORS_ORIGINS` | empty | comma list; normally not needed. |

Interactive API docs are served at `/api/docs` (OpenAPI at `/api/openapi.json`), which
also helps when checking a proxy setup.

### Logs

The web server and CLI write to one persistent, rotating log file
(`data/logs/slagersor.log` by default, 5 MB × 5 backups). Set `SLAGERSOR_LOG_FILE` to
move it. Identify requests, LLM parsing/provider failures, Discogs/YouTube fallbacks,
chart-year applies and uncaught exceptions include song/request context so problems can
be analyzed later; secrets and request bodies/tokens are never logged. `start.sh` also
writes the raw process output to `data/logs/web.log` (override with
`SLAGERSOR_WEB_LOG`). Both live under the git-ignored `data/` directory.

## 3. Reverse proxy examples

**nginx** (dedicated domain, TLS terminated by certbot):

```nginx
server {
    listen 443 ssl http2;
    server_name slager.example.com;
    # ssl_certificate ...; ssl_certificate_key ...;

    client_max_body_size 20m;

    location / {
        proxy_pass http://127.0.0.1:8765;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
        proxy_read_timeout 300s;   # clip downloads / repairs can be slow
    }
}
```

**Caddy** (automatic HTTPS):

```
slager.example.com {
    reverse_proxy 127.0.0.1:8765
}
```

**Sub-path** (`https://example.com/slagersor/`):

```nginx
location /slagersor/ {
    proxy_pass http://127.0.0.1:8765/;
    proxy_set_header X-Forwarded-Prefix /slagersor;
    # ... same headers as above
}
```

Start the app with `SLAGERSOR_ROOT_PATH=/slagersor` so redirects and generated URLs
include the prefix.

## 4. The data repository

The databases are versioned separately and pulled on the server:
<https://github.com/gume/SlagerSor-data> (private; clone over SSH with an account that
has access, e.g. deploy keys).

```
gume/SlagerSor-data
├── README.md                 # what each database is, versions, how to refresh
├── databases/
│   ├── billboard.db
│   ├── uk.db
│   ├── de.db
│   ├── hungarian.db
│   └── slagersor.db          # the hand-curated own catalog
├── global_songs.db           # shared enrichment cache
├── game/sessions.db          # optional: game sessions (or keep it local)
└── clips/                    # optional preview clips (large; maybe Git LFS)
```

Rules used by the application:

* one catalog per file in `data/databases/<name>.db`; the name is what the console and
  the game show (`GET /api/databases`);
* `data/active_database.json` (console selection) and `data/game/` are runtime state —
  do not commit them, restore them from a backup if needed;
* the global cache (`global_songs.db`) is safe to copy; it only repeats work that other
  databases already did;
* a data refresh is a `git pull` in the data checkout followed by a browser refresh (no
  app restart needed; the game reads databases per request and re-reads them when the
  file changes).

A small helper script in the data repo (`scripts/refresh.sh`) can run the collector
(`slagersor-collect charts import`, `lists import`, `global sync`) and then commit the
updated SQLite files, so the server only needs `git pull`.

## 5. Moving to another machine

1. On the old machine: `git push` the code and the data repository; copy `.env` (it
   holds the provider tokens — treat it as a secret) and, if wanted, `data/cache/` and
   `data/clips/`.
2. On the new machine:
   ```bash
   git clone git@github.com:gume/SlagerSor.git /srv/slagersor
   git clone git@github.com:gume/SlagerSor-data.git /srv/slagersor/data
   cd /srv/slagersor && python3 -m venv .venv && .venv/bin/pip install -e ./backend
   cp /path/to/.env .env        # then adjust paths inside it
   .venv/bin/slagersor-collect db list      # registration sanity check
   .venv/bin/slagersor-web                  # or a systemd unit
   ```
   `slagersor-web` runs the Alembic migrations of the active database and seeds genres
   at startup, so an older data checkout is upgraded in place.
3. Point the reverse proxy at `127.0.0.1:8765`, set the domain, enable
   `SLAGERSOR_PROXY_HEADERS`.
4. Check `https://<domain>/`, `/play`, `/api/health` and `/api/docs`.

Systemd unit sketch:

```ini
[Unit]
Description=SlágerSor web console and game
After=network.target

[Service]
WorkingDirectory=/srv/slagersor
EnvironmentFile=/srv/slagersor/.env
ExecStart=/srv/slagersor/.venv/bin/slagersor-web
Restart=always
User=slagersor

[Install]
WantedBy=multi-user.target
```

## 6. Operational notes

* **Jobs and the game share a lock:** long collection jobs make the setup screen wait;
  the game never switches the active database.
* **Provider limits:** MusicBrainz 1 req/s, Deezer 0.15 s, Discogs ~1 req/s, LLM calls
  are cached and rate-limited (2 s). Behind a proxy nothing changes for the providers.
* **Disk:** preview clips (`data/clips/`) are the only large local audio; the cache
  (`data/cache/`) can be deleted at any time.
* **Security:** the console has no authentication yet (planned); keep it behind the
  reverse proxy on a private network or add basic auth in the proxy until the login
  exists. Provider tokens live only in `.env`.

## 2.1 The selected database is stored as an absolute path

`data/active_database.json` remembers the console's database selection with the
**absolute** SQLite path plus the file name. If the checkout (or the data folder) is
moved, the app looks for the same file name in the current `data/databases` folder and
keeps the selection; if that file is gone too it falls back to
`SLAGERSOR_DATABASE_URL` and never creates an empty catalog in place of the old one.
For a fixed production setup put the real catalog in `.env`
(`SLAGERSOR_DATABASE_URL=sqlite:////srv/…/data/databases/<name>.db`): a default that
points at a missing file results in an empty sandbox catalog.
