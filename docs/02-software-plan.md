# 02 – Software Plan

Status: v0.1 (milestone M1) implements the keyless collection pipeline and the embedded
HTML collection console. The game backend, game UI, rooms, scoring and statistics are
planned for the following milestones. This file is the reference for architecture,
repository layout, data model, API, security, tests, deployment and delivery order.

## 1. Goals and constraints

**What we build**

- A **self-hosted, online-only** mobile-first music timeline party game web app:
  Classic mode and Party mode across three device setups (shared phone, dedicated host +
  personal phones, host + paper/year cards).
- One FastAPI backend package that also runs the song collector CLI and shares the same
  SQLAlchemy models and SQLite database.
- A verified song catalog (MusicBrainz primary, Wikidata/manual corroboration — no
  token-gated sources) and an embedded desktop-friendly collection console to browse,
  play previews, curate and operate the catalog.
- **Streaming-only audio:** every clip is the official 30-second Deezer preview fetched
  at play time. There are no offline packs, no airplane-mode play, no embedded/downloaded
  audio library, no service-worker offline profile and no client-side statistics.
- Anonymous game statistics aggregated server-side per song (planned, doc 04).
- Easy maintenance: one SQLite file + Alembic migrations, one Python process, one
  deployable; the web UI is plain HTML/CSS/JS served by FastAPI with **no Node build
  step**.

**Constraints**

- Python code must run on Python **3.10+**. Node is not required at runtime or build
  time; it is only used optionally for `node --check` on the console script and would be
  needed only for optional browser automation.
- Small scale: a handful of concurrent rooms and single-operator collection jobs on one
  instance; no high-availability requirement.
- **Online only:** players and the console need connectivity to the backend; the game
  needs the backend to reach Deezer for previews. There is no offline fallback by design.
- No player accounts. No personal data beyond ephemeral nicknames shown in a room. The
  v0.1 collection console is unauthenticated and binds to `127.0.0.1` by default; admin
  authentication is required before exposing it or the game backend publicly.
- Unrevealed song identity must never be sent to a guessing client before reveal.
- Keyless sources only for verification: MusicBrainz + Wikidata/manual review. Optional
  helpers that may use a personal token: Discogs (`DISCOGS_PAT`, song identification
  only) and an LLM reviewer (operator key, planned — doc 06 §7). None of them is
  required to collect or play.
- Be a polite API citizen: rate limits, retries with exponential backoff, disk caching.

## 2. Architecture overview

```
                    ┌─────────────────────────────────────────────────────────┐
 Browser            │  FastAPI process (single uvicorn worker)                │
 (desktop console   │                                                         │
  or mobile game)   │  `/` + `/assets/*`  plain HTML/CSS/JS console           │
        │           │  `/api/*`           console REST (v0.1) + game API      │
        │  HTTPS    │  `/api/jobs*`       in-process background job queue     │
        └──────────►│  `/ws/rooms/*`      live game protocol (planned)        │
                    │  `/api/audio/*`     preview proxy/cache (planned)       │
                    │                                                         │
                    │  Collector service + JobManager worker thread           │
                    └───────────────┬───────────────────────┬─────────────────┘
                                    │ SQLAlchemy            │ httpx
                    ┌───────────────▼──────────────┐  ┌─────▼──────────────────────┐
                    │ SQLite (WAL) + Alembic       │  │ Deezer API + preview CDN   │
                    │ songs, tracks, evidence,     │  │ MusicBrainz API            │
                    │ audit, discovery_runs        │  │ Wikidata SPARQL            │
                    │ (stats/game tables planned)  │  └────────────────────────────┘
                    └───────────────▲──────────────┘
                                    │ same models/service
                    ┌───────────────┴──────────────┐
                    │ slagersor-collect (CLI)      │
                    │ discover / enrich / curate   │
                    └──────────────────────────────┘
```

- **Single process, single worker.** Background collection jobs are serialized by one
  in-process worker thread so provider rate limits are respected across all jobs. Live
  rooms (planned) will be in memory with asyncio timers; SQLite + WebSocket fan-out
  assume one process. Horizontal scaling would need a shared room store and is out of
  scope.
- **Job queue.** `slagersor.server.jobs.JobManager` is a FIFO queue with one daemon
  worker, in-memory job state and progress logs (polled by the console).
  `discovery_runs` and `admin_audit` are the durable history; jobs themselves do not
  survive a server restart.
- **Collector and console share one service layer.** The CLI, console API and job worker
  all call `slagersor.collector.service` functions; both clients use the same
  `Collector` provider bundle (rate-limited clients + disk cache).
- **Streaming audio.**
  - *Collection console:* `GET /api/songs` returns the preferred track's `preview_url`;
    the browser streams that Deezer CDN URL directly in an `<audio>` element.
    `POST /api/songs/{id}/refresh-preview` re-fetches the Deezer track by id when a URL
    has expired; `check-audio` validates a preview with a ranged GET.
  - *Game (planned):* the backend maps an opaque, single-round audio token to the round's
    Deezer preview, refreshes the URL from the Deezer track id if needed, fetches bytes
    on demand, caches them briefly in `data/audio-cache/` and streams them with HTTP
    Range support. Clients never receive the Deezer URL or track id before reveal.
  - No audio clips are bundled in the repository, precached, packaged for download or
    distributed as packs.
- **Online-only web UI.** Plain static assets served by FastAPI; no React/Vite build, no
  service worker, no IndexedDB pack storage, no offline game controller.
- **Server-authoritative game (planned).** Clients send intents (lock a gap); the server
  owns the deck, secret song, timers, scoring and reveal. The game engine will be a
  deterministic state machine with injected clock and idempotency keys so it can be unit
  tested.

## 3. Technology choices

| Layer | Choice | Why / alternatives |
| --- | --- | --- |
| Language (backend) | Python 3.10+ | Collector, console API and future game engine share one language. |
| Web framework | FastAPI + Uvicorn | Native async, WebSocket support, Pydantic schemas, lightweight. |
| ORM / DB | SQLAlchemy 2.0 + Alembic; SQLite (WAL) | Single-file DB is easy to back up and inspect; `SLAGERSOR_DATABASE_URL` allows another database later. |
| Validation / config | Pydantic v2 + pydantic-settings | Request/response validation and `.env`-driven settings. |
| Collector CLI | Typer + Rich | Friendly commands, progress and tables; pure Python. |
| HTTP client | httpx | Timeouts, retries, streamed ranged preview checks, test transports (`respx`). |
| Frontend | Plain HTML5 + CSS + vanilla JavaScript | No build step, no framework/runtime dependency; served straight from `backend/slagersor/web/`. Mobile-first game UI and desktop console share the same approach. |
| Styling | Hand-written CSS with custom properties, `color-scheme: light dark`, `prefers-color-scheme`/`prefers-reduced-motion` | Dark/light theming and responsive layout without a CSS toolchain. |
| i18n | UI dictionary in `app.js` + `data-i18n` attributes; bilingual labels from `/api/meta`; choice persisted in `localStorage` | EN/HU first, extensible by adding a dictionary; no i18n runtime dependency. |
| Audio | Browser `<audio>` streaming Deezer preview URLs (console) / backend token proxy (game, planned) | No embedded clips, no offline packs. |
| Tests | pytest, respx, FastAPI `TestClient`; `node --check` for the console script | Fixture-based, no live network. Optional Playwright later for UI smoke tests. |
| Quality | Ruff | Lint/format gates for Python. |
| Packaging | setuptools console scripts `slagersor-collect`, `slagersor-web`; venv editable install | Docker image is planned for the game release. |

Not chosen: React/TypeScript/Vite SPA (unnecessary build chain for a small self-hosted
UI), PWA/service worker/offline packs (dropped requirement), Next.js/SSR, native apps,
PostgreSQL-only (SQLite is sufficient and simpler).

## 4. Repository layout (current)

```
.
├── README.md
├── .env.example
├── docs/                          # documentation (01-05)
├── backend/
│   ├── pyproject.toml             # deps, optional dev deps, pytest/ruff config, scripts
│   ├── alembic.ini
│   ├── migrations/                # Alembic revisions (initial catalog migration)
│   ├── slagersor/
│   │   ├── config.py              # pydantic-settings: env/.env, rate limits, web host/port
│   │   ├── db.py                  # engine/session helpers, reset for tests
│   │   ├── models/__init__.py     # SQLAlchemy models + status/scope/genre constants
│   │   ├── collector/
│   │   │   ├── cli.py             # slagersor-collect Typer app
│   │   │   ├── service.py         # discover/enrich/curate/export/counts logic
│   │   │   ├── http.py            # JSON client: rate limit, retries, disk cache, audio check
│   │   │   ├── deezer.py          # Deezer client + track mapping
│   │   │   ├── musicbrainz.py     # MB client, matching, earliest-release extraction
│   │   │   ├── wikidata.py        # keyless SPARQL cross-check linked by MBID
│   │   │   ├── normalization.py   # text normalisation, similarity, version tags
│   │   │   ├── matching.py        # candidate scoring and selection gates
│   │   │   └── presets.yaml       # curated discovery presets
│   │   ├── server/
│   │   │   ├── main.py            # FastAPI app, console REST, static serving, run()
│   │   │   └── jobs.py            # JobManager single-worker queue + preset loader
│   │   └── web/
│   │       ├── index.html
│   │       └── assets/{styles.css,app.js}
│   └── tests/                     # pytest suite + fakes/fixtures
├── data/                          # gitignored runtime: slagersor.db, caches
├── hungarian_songs.{json,yaml}    # legacy prototype candidate lists (reference input)
├── deezer_play.py, build_hu_bank.py, songs/   # legacy prototypes (not used at runtime)
└── .venv/                         # local virtualenv (gitignored)
```

Planned additions for the game milestones (no `frontend/` Node project): `server/game/`
(timeline, deck, engine, room manager), `server/realtime/` (WebSocket endpoint), game and
statistics routes/services, and shared plain-JS modules under `web/assets/`.

## 5. Data model

All tables use integer surrogate keys unless stated. JSON columns are used only for
immutable snapshots/settings/log payloads. Timestamps are naive UTC. Alembic is the only
way schema changes reach an existing DB.

### 5.1 Catalog (implemented)

**`genres`** (`id`, `slug` unique, `name_en`, `name_hu`) and **`song_genres`**
(`song_id`, `genre_id`, PK both). Seeded slugs (11): `pop`, `rock`, `disco-funk`,
`dance-electronic`, `hiphop-rap`, `rnb-soul`, `folk-world`, `jazz-blues`, `metal`,
`classical-film`, `other`.

**`songs`** – one row per catalog song (a specific recording). Created `unverified` from
a Deezer candidate; promoted after verification.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | int PK | Internal id. |
| `title` | text | Display title (editable). |
| `artist` | text | Display artist (editable). |
| `year` | int nullable | Gameplay year (hint/provisional while not verified). |
| `year_date` | text nullable | Full/partial ISO date from selected evidence (e.g. `1975-10-31`). |
| `year_precision` | text nullable | `day` / `month` / `year` (derived from `year_date`). |
| `year_status` | text | `unverified` / `verified` / `corroborated` / `disputed` / `rejected`. Indexed. |
| `year_locked` | bool | Manual override lock; automatic enrichment never overwrites the year/status. |
| `status_note` | text nullable | Short reason for disputed/rejected/manual decisions. |
| `scope` | text | `hu` or `intl`. Indexed. |
| `active` | bool | Admin switch; only active + verified/corroborated songs are playable. |
| `mb_recording_id` | text nullable | Selected MusicBrainz recording MBID. |
| `mb_release_group_id` | text nullable | Release-group used for the earliest official date. |
| `wikidata_qid` | text nullable | Wikidata item linked to the selected match (corroboration). |
| `created_at`, `updated_at` | datetime | |

**`external_tracks`** – Deezer track candidates attached to a song. Many per song
(original, compilation, remaster duplicates); at most one preferred per song (service
logic + partial unique index on `is_preferred`).

| Column | Notes |
| --- | --- |
| `id` PK, `song_id` FK → songs (cascade) | |
| `provider` | `deezer` for now. |
| `external_id` | Provider track id as text; unique with `provider`. |
| `title`, `artist`, `album` | Raw provider values. |
| `release_date` | Raw provider date (hint only, never gameplay truth). |
| `duration_ms`, `bpm` | Provider values where present. |
| `preview_url` | Latest known preview URL (may expire; refreshed by Deezer track id). |
| `preview_checked_at`, `preview_ok` | Last preview availability check. |
| `is_preferred` | Canonical audio track for the song. |
| `discovered_via` | Human-readable origin, e.g. `deezer:search:…`, `deezer:playlist:…`, `legacy:…`. |
| `raw` JSON nullable | Selected raw Deezer fields (includes `isrc` for display; not the full payload). |
| `created_at`, `updated_at` | |

**`year_evidence`** – one row per provider/source match; unique on
`(song_id, source, external_id)` so re-enrichment is idempotent.

| Column | Notes |
| --- | --- |
| `id` PK, `song_id` FK (cascade) | |
| `source` | `deezer_hint` / `musicbrainz` / `wikidata` / `manual` / `other`. |
| `external_id` | MB recording/release ID, Wikidata QID/date, or `no-match`/`ambiguous`/`legacy`; `manual` uses the date or URL. |
| `source_url` | Evidence URL for manual/reviewer sources or MB/Wikidata URLs. |
| `proposed_year` int nullable, `proposed_date` text nullable | |
| `match_score` float nullable | 0–1 similarity confidence. |
| `detail` text nullable | Human-readable sumary, release group used, rejection reason. |
| `fetched_at`, `created_at` | |

Deezer hint rows are never authoritative. `manual` evidence is authoritative only in
combination with a locked year. Evidence rows are shown side by side in the console.

**`admin_audit`** – `id`, `at`, `actor` (`cli`, `web`, `collector`), `action`, `song_id`
nullable (FK `SET NULL`), `before` JSON nullable, `after` JSON nullable, `note`. Written
on manual edits, overrides, unlocks and bulk updates; displayed newest-first in the song
detail dialog.

**`discovery_runs`** – durable discovery history: `id`, `created_at`, `finished_at`,
`actor`, `mode` (`tracks`/`artist`/`playlist`/`playlist_id`), `query`, `params` JSON,
`status` (`running`/`done`/`error`), `found_count`, `added_songs`, `added_tracks`,
`skipped_count`, `error_count`, `message`. Each `service.discover` call creates one run
(running while in progress, then done or error). Console presets run one `discover` per
playlist query, so each appears as its own run.

### 5.2 Statistics and games (planned, doc 04)

- **`song_stats`** – one row per song: `song_id` PK/FK, `attempts`, `correct`,
  `timeouts`, `aborted_audio_failures`, `response_ms_sum`, `last_attempted_at`,
  `updated_at`. `attempts` counts only committed placements; timeouts are tracked
  separately and excluded from accuracy.
- **`song_mode_stats`** – `(song_id, mode)` PK, same counters split by `classic`/`party`.
- **`attempts`** – append-only event log: `id`, `event_key` unique (`game_uuid:round:seat`),
  `song_id` FK, `mode`, `correct`, `placement_lower_year`, `placement_upper_year`,
  `line_length`, `gap_index`, `gap_count`, `response_ms`, `player_ref` optional random
  UUID, `created_at`.
- **`games`** – finished/aborted game history: `id` UUID PK, `mode`, `setup`, `settings`
  JSON, `rounds_played`, `started_at`, `ended_at`, `outcome`.
- **`game_players`** – `game_id` FK, `seat`, `display_name`, `correct_count`, `rank`,
  `player_ref`.

### 5.3 Statuses and invariants

| Status | Meaning | Playable |
| --- | --- | --- |
| `unverified` | Only non-authoritative hints (usually Deezer date) or no confident match yet. | No |
| `verified` | Year resolved from one confident authoritative source (MusicBrainz) or a manual decision with evidence and note. | **Yes** |
| `corroborated` | MusicBrainz and a keyless second source (Wikidata item linked by MBID) agree on the year, or a reviewer confirms a second source in the note/source URL. | **Yes** |
| `disputed` | MusicBrainz and Wikidata linked to the selected MBID disagree, or matching is too ambiguous to choose. | No |
| `rejected` | Deliberately not usable (no preview, not a song, karaoke/duplicate, policy). | No |

- The model's `Song.playable` property and catalog counts use: `active = true`,
  `year IS NOT NULL`, `year_status IN ('verified','corroborated')` and a preferred
  external track exists. Preview availability is tracked separately
  (`has_preview`/`preview_ok`, `preview=yes|no`/`playable=yes|no` filters) and shown in
  the console; the future game deck additionally requires a working preview.
- `year_locked` is not part of the predicate — locked manual entries are playable when
  their status is `verified` or `corroborated`.
- Collection/verification rules are specified in
  [03-song-collection.md](03-song-collection.md).

## 6. Backend design

### 6.1 Modules

Implemented (v0.1):

- `collector/http.py` – `JsonHttpClient` (per-provider `RateLimiter`, retries,
  exponential backoff, atomic JSON disk cache keyed by hashed request), `ProviderError` /
  `NotFoundError`, and `CachedBytesClient.check_audio` (streamed ranged GET, max 1 KB
  check, never saves clips).
- `collector/deezer.py`, `musicbrainz.py`, `wikidata.py` – thin provider clients and
  payload mapping/extraction.
- `collector/normalization.py`, `matching.py` – title/artist normalisation, version
  tags, similarity, scoring gates, candidate selection/ambiguity.
- `collector/service.py` – all catalog transactions: genre seeding, evidence upsert,
  status recompute, audit snapshots, duplicate detection, track ingestion, discovery
  modes, legacy import, enrichment, manual updates, bulk updates, unlock, preview
  refresh/check, counts, CSV export, `Collector` factory.
- `collector/cli.py` – Typer commands (doc 03 §6).
- `server/jobs.py` – `JobManager` and `load_presets()`.
- `server/main.py` – FastAPI app (`/api/*` console endpoints, `/` + `/assets/*` static
  console, `/api/export.csv`).
- `web/index.html`, `web/assets/{styles.css,app.js}` – collection console.

Planned for the game:

- `server/game/timeline.py` – pure placement validity (`valid_gap`, `valid_gaps`).
- `server/game/deck.py` – filter predicates, seeded deck, seed draw, audio-failure
  replacement.
- `server/game/engine.py` – mode/setup state machines, no I/O, injected clock.
- `server/game/room_manager.py` – in-memory rooms, tokens, locks, timer tasks, WebSocket
  subscriber registry.
- `server/realtime/ws.py` – accept/authenticate, snapshot on connect, fan-out.
- `server/services/audio.py` – preview refresh/proxy/cache + round audio tokens.
- `server/services/stats.py` – idempotent attempt recording, aggregates, difficulty view.
- Planned admin auth/session layer around the existing console endpoints.

### 6.2 Job queue and discovery runs (implemented)

`JobManager` keeps up to 50 recent jobs in memory, newest first. Each job has `id`,
`kind`, `params`, `status` (`queued` → `running` → `done` | `error`), timestamps, `done`,
`total`, `message`, `log` (max 500 lines), `result`, `error`.

| Job kind | Trigger | What it does | Result summary |
| --- | --- | --- | --- |
| `discover` | `POST /api/discover` | Runs one `service.discover` call with the validated parameters (tracks/artist/playlist/playlist_id) and persists a `discovery_runs` row. | `run_id`, mode, found/added/skipped/errors, `new_song_ids`, message |
| `preset` | `POST /api/presets/run` | Loads the preset from `presets.yaml`; runs `service.discover(mode="playlist")` for each `playlist_queries` entry using preset scope/genres/limits; each query creates a discovery run. | `preset`, `added`, `runs[]`, message |
| `enrich` | `POST /api/enrich` | Selects explicit `song_ids` or (unlocked) songs filtered by `statuses`/`scope`, limited by `limit`; calls `service.enrich_song` per song (MusicBrainz + optional Wikidata), keeping batch progress and errors. Locked songs are skipped (`year_locked`). | `processed`, `summary` by status/skip, `errors`, message |
| `check_audio` | `POST /api/check-audio` | Selects explicit ids or up to `limit` songs (optionally `only_missing` ones without a preferred preview URL); ranged GET per preview URL; updates `preview_ok`/`preview_checked_at`. | `checked`, `ok`, `failed[]`, message |

- Jobs are serialized by one worker thread so provider rate limits are global across
  all console work.
- Progress callbacks update `done`/`total`/`message`/`log`; the console polls
  `GET /api/jobs` every 1.3 s while a job is active and shows logs/progress.
- Synchronous endpoints (`PATCH`, unlock, refresh/check preview, bulk, verify) run in the
  request because they are short single-item/small-batch operations.
- Restarting the server loses in-memory job list/logs but not catalog data, audit rows
  or discovery runs. Re-running discover/enrich is idempotent.

### 6.3 Console REST API (implemented, prefix `/api`)

No authentication in v0.1. JSON errors from FastAPI use `{ "detail": ... }`; status codes
are 400 (business validation), 404 (missing song/job/preset), 422 (Pydantic validation),
502 (Deezer provider failure on `refresh-preview`).

| Method | Path | Purpose / key parameters |
| --- | --- | --- |
| GET | `/health` | `{status, db}` liveness + DB check. |
| GET | `/meta` | Bilingual labels for scopes, statuses, genres, presets (description, scope, genres, playlist queries), version, default User-Agent. |
| GET | `/stats` | Catalog summary counts: total, per-status counts, playable, locked, per-scope counts, missing_preview, inactive. |
| GET | `/songs` | Paginated catalog. Filters: `q` (title/artist/external track title/artist/album, case-insensitive), `status` (comma-separated), `scope`, `genre`, `preview=yes|no`, `playable=yes|no`, `active=true|false`, `locked=true|false`. Sort: `id_asc` (default), `id_desc`, `year_asc`, `year_desc`, `artist_asc`, `title_asc`, `updated_desc`, `status_asc`. `page` ≥ 1, `per_page` 1–100 (clamped page within range). Items include year fields, scope, active, playable, genres, preferred `deezer_id`/`album`/`duration_ms`/`preview_url`/`preview_ok`/`has_preview`, `deezer_url`, `evidence_count`, timestamps. |
| GET | `/songs/{id}` | Full detail: the above plus `tracks[]` (id, provider, external/deezer id, title, artist, album, release_date, duration_ms, bpm, isrc from raw, preview_url, preview_ok/checked_at, is_preferred, discovered_via), `evidence[]`, `audits[]` (latest 40 audit rows, newest first). 404 if missing. |
| PATCH | `/songs/{id}` | Partial edit (see `SongPatch`): `title`, `artist`, `scope`, `genres` (replace list), `genres_add`, `genres_remove`, `active`, `status_note`, `year` (1000–2100), `year_date` (`YYYY[-MM[-DD]]`), `year_status`, `year_locked`, `source_url`, `note`. Metadata-only changes never lock the year; changing the year/date or explicitly passing `year_status`/`year_locked`/`source_url`/`note` writes manual evidence and locks per service rules. Audit-logged. 400 on validation error, 404 unknown id. |
| POST | `/songs/{id}/unlock` | Clear `year_locked`, re-resolve year/status from evidence, audit-log. 404 unknown id. |
| POST | `/songs/bulk` | `{song_ids: [..], patch: SongPatch, note?}` (at least one id). Reuses service update per song; returns `{updated, count}`; unknown ids skipped. 400 for invalid patch/no changes, 422 empty ids. |
| POST | `/songs/{id}/refresh-preview` | Re-fetch the preferred Deezer track with `refresh=True`, store fresh `preview_url`, clear `preview_ok`/`preview_checked_at`; returns `{song_id, preview_url}`. 404 missing, 400 no Deezer track, 502 provider error. |
| POST | `/songs/{id}/check-audio` | Ranged GET against the preferred preview URL, store `preview_ok`/`preview_checked_at`; returns `{song_id, ok, detail}` (content type or failure). 404 missing. |
| POST | `/discover` | Enqueue `discover` job. Body: `mode` (`tracks` default, `playlist`, `playlist_id`, `artist`), `query`, `artist`, `track`, `playlist`, `playlist_id`, `scope` (`hu`/`intl`), `genres[]`, `limit` 1–100 (25), `max_playlists` 1–5 (1), `refresh`. Mode-specific inputs required (400 otherwise). |
| POST | `/presets/run` | Enqueue `preset` job: `{preset, refresh?, limit?}`. 404 unknown preset. |
| POST | `/enrich` | Enqueue `enrich` job: `{song_ids?, statuses?, scope?, limit? (1–500), refresh?, wikidata? (true)}`. 400 invalid status value. |
| POST | `/check-audio` | Enqueue `check_audio` job: `{song_ids?, limit? (1–500), only_missing?}`. |
| POST | `/verify` | Synchronously recompute status/year from stored evidence for all songs or `{song_ids}`; skips locked songs; returns `{checked, changed}`. |
| GET | `/jobs` | In-memory job list, newest first. |
| GET | `/jobs/{id}` | One job including progress, log, result/error. 404 unknown. |
| GET | `/runs` | Recent `discovery_runs` (`limit` 1–100, default 20), newest first, with parameters and result counts. |
| GET | `/export.csv` | CSV export of the full catalog with `Content-Disposition: attachment; filename="slagersor-catalog-YYYYMMDD.csv"`; columns: `id,title,artist,year,year_status,year_locked,scope,genres,active,deezer_id,album,preview_url,status_note,mb_recording_id,wikidata_qid`. |

Static console: `GET /` serves `web/index.html`; `/assets/*` serves the CSS/JS;
`GET /favicon.ico` returns 204.

### 6.4 Planned game API and WebSocket protocol

**REST (prefix `/api`)**

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/meta` | none | Extend for game: year bounds, limits, defaults, setup capability, protocol version. |
| POST | `/rooms` | none | Create room: `{mode, setup, settings, host_name}` → `{code, host_token, snapshot}`. |
| POST | `/rooms/{code}/join` | none | Join/reconnect: `{name, player_token?}` → `{seat, player_token, snapshot}`. |
| GET | `/rooms/{code}/snapshot` | room token | Role-filtered snapshot for reconnect. |
| GET | `/audio/{audio_token}` | token capability | Stream the round's Deezer preview; supports HEAD and Range; token single-round. |
| WS | `/ws/rooms/{code}?token=…` | room token | Live game protocol. |

Admin authentication, CSRF and session handling are added around the existing console
and future admin endpoints before public exposure.

**WebSocket protocol**

Endpoint: `wss://host/ws/rooms/{code}?token={host_token|player_token}`. The token
determines role and seat. The server sends a full role-filtered `snapshot` immediately
after connect; later messages are typed events. Every client message has
`{type, action_id, payload}`; every server message has `{type, seq, server_now, payload}`.
`seq` increments per room so clients can detect missed events and request a new snapshot.

Client → server commands:

| Command | Who | Payload | Notes |
| --- | --- | --- | --- |
| `settings.update` | host | partial settings | Lobby only; validated. |
| `player.add` / `player.remove` | host | `{name}` / `{seat}` | Paper roster / lobby seats. |
| `player.ready` | player | `{}` | Optional lobby readiness. |
| `game.start` | host | `{}` | Only when pool/target valid; draws seeds. |
| `round.start` | host | `{}` | Dedicated/paper listening phase; single-phone after handoff. |
| `seat.ready` | active/current seat | `{}` | Dismiss handoff, start placement window. |
| `placement.lock` | seat allowed to place | `{gap_index}` | Validated; idempotent via `action_id`. |
| `host.reveal` | host | `{}` | Paper: reveal now; Party early reveal only if allowed (default off). |
| `result.mark` | host | `{seat, correct}` | Paper roster; records stats only if room opt-in. |
| `round.next` | host | `{}` | Advance after reveal. |
| `audio.failed` | audio device | `{reason}` | Before any lock → replace song; after lock → abandon round. |
| `game.abort` / `game.rematch` | host | `{}` | Abort or same-settings rematch. |
| `snapshot.request` | any | `{}` | Resend snapshot. |

Server events: `snapshot`, `room.updated`, `game.started`, `phase.changed`,
`round.started`, `seat.locked` (count/flags only, never another player's gap),
`round.revealed`, `player.joined`, `player.left`, `timer.synced`, `game.finished`,
`game.aborted`, `error`.

**Secrecy boundary and timers**

- A round secret = `{song_id, title, artist, year, preview source}`. Before reveal,
  guessing clients receive only round number, phase, deadline, audio capability (if they
  are the audio device), and their own line/lock state — no title, artist, year, album,
  Deezer id or preview URL.
- Server deadlines are UTC epoch ms broadcast with `server_now`; on expiry the room lock
  processes a timeout and proceeds. Disconnected players count as not locked; host
  pause/resume is supported in dedicated rooms.
- Idempotency: client commands carry a UUID `action_id`; duplicate actions return the
  current snapshot. Stats use `event_key = "{game_uuid}:{round}:{seat}"` for DB-level
  dedupe.

### 6.5 Audio streaming service

**Collection console (implemented)**

1. The preferred track's `preview_url` (from Deezer track details) is returned by the
   songs API and played directly by the browser (`<audio preload="none">`) with a visible
   play/replay control, progress/seek bar and Deezer link.
2. Preview URLs contain expiring tokens. `POST /api/songs/{id}/refresh-preview` calls
   Deezer `/track/{external_id}` with cache bypass, replaces `preview_url`, clears the
   check state and returns the new URL. The console also offers this from the player bar
   and detail dialog.
3. `check_audio` performs a ranged GET (`Range: bytes=0-1023`) against the URL, accepts
   HTTP 200/206 with a non-empty body and an audio/MPEG content type, and records
   `preview_ok`/`preview_checked_at`. Clips are not saved to disk by the console.
4. `enrich_song` refreshes a missing preview URL from Deezer at the start of enrichment.

**Game proxy (planned, M2)**

1. On round start (or audio failure replacement), the room reserves a single-round
   audio token for the audio role and resolves the preferred Deezer track.
2. `GET /api/audio/{token}`: look up the song; if the preview URL is missing/expired,
   call Deezer `/track/{id}` again; fetch the preview bytes with httpx, enforce content
   type `audio/mpeg` and a ≤ 2 MB limit, cache to `data/audio-cache/{deezer_id}.mp3`
   with a short TTL (e.g. 7 days), and stream with Range support. On upstream failure
   return 502; the client emits `audio.failed`.
3. Tokens are invalidated at reveal/abort/finish. Audio bytes are never committed to git
   or bundled into a downloadable pack. The cache is transient runtime storage, not an
   offline library.
4. Warm the cache on `round.start` for the audio device so playback starts quickly.

### 6.6 Statistics recording (planned, doc 04)

At reveal, for every committed placement in a scored round, one DB transaction inserts
`attempts` (unique `event_key`) and upserts `song_stats`/`song_mode_stats` only if the
insert succeeded. Timeouts increment `timeouts` but not `attempts`. Seeds, aborted
rounds, replaced audio-failure songs and unmarked paper seats create nothing.

## 7. Frontend design

### 7.1 Collection console (implemented)

The console is a single HTML page (`backend/slagersor/web/index.html`) plus one CSS file
and one ES2020 script (`web/assets/app.js`), served from the backend root. No bundler,
framework or runtime dependency.

Layout and behaviour:

- **Top bar:** brand/tagline, EN/HU toggle, CSV export link, refresh button.
- **Stat cards:** clickable summary counts (total, per status, playable, locked, preview
  missing, inactive, per scope) that apply the matching catalog filter.
- **Collect from Deezer card:** curated preset buttons (run as background `preset` jobs);
  discovery form with mode-specific fields (track search query/artist/track title,
  artist top tracks, playlist name, playlist ID/URL), scope, limit, playlists-to-import,
  genre chips and cache-bypass checkbox. Submits `POST /api/discover`.
- **Verify years card:** status checkboxes, scope, limit, Wikidata toggle; buttons to
  enqueue `enrich` and synchronously recompute statuses (`/api/verify`).
- **Background jobs:** active job panel with progress bar, message, expandable log; job
  history list; polls `/api/jobs` every 1.3 s while jobs are active.
- **Song catalog:** search input (debounced), filters for status, scope, genre, preview
  state, playable, active, locked and sort, per-page selector, reset, select-page/all
  checkboxes, bulk bar (set scope, add/remove genre, activate/deactivate, enrich
  selected, check previews, clear), rows with play/edit actions, pagination and empty
  state.
- **Detail dialog:** links (Deezer, MusicBrainz recording, Wikidata), play/refresh/check
  preview buttons, preview state, metadata form (title, artist, scope, genres, active),
  override form (year, date, status, required note, optional source URL, save; unlock
  button when locked), external tracks list, evidence list, and audit history with
  before/after change summaries.
- **Player bar:** persistent bottom `<audio>` player for Deezer previews with
  play/pause, seek, time, Deezer link, refresh-preview button and close; handles autoplay
  rejection and playback errors with a toast.
- **Recent search runs:** durable discovery history with parameters, counts and a
  "run again" action that prefills/submits the same search.
- **i18n & theme:** complete EN/HU dictionary in `app.js` (`data-i18n` static labels,
  `t(key, vars)` dynamic strings), bilingual labels from `/api/meta` for statuses, scopes,
  genres and presets; language persisted in `localStorage` (`slagersor.lang`) and initial
  language from browser locale; dark/light follows the OS via `color-scheme` and CSS
  custom properties (no separate theme toggle).
- **Accessibility:** skip link, semantic landmarks, labelled controls, `aria-live` for
  jobs/toasts, dialog focus management (Escape/backdrop close, focus restore), focus
  rings, reduced-motion media query and ≥44 px touch targets for primary actions.

### 7.2 Planned game web UI

- Same plain HTML/CSS/JS approach, served by FastAPI; no React build, service worker,
  manifest or offline caching. When game pages are added, the console currently at `/`
  can move to a dedicated path (e.g. `/console` or `/admin`) while `/` becomes the game
  home.
- Screens: Home (create/join, language switch), Create/Setup (mode, setup, filters with
  live pool count, options), Join, Room (lobby, handoff, listening/placing, reveal,
  scoreboard, results), Paper host, Results/rematch.
- Vanilla JS modules can share presentational helpers (timeline, gap buttons, song
  cards, audio player, countdown, modal/lobby) and a small state store driven by full
  role-filtered snapshots + deltas over WebSocket. No offline local controller.
- Room/player tokens are kept in memory + `sessionStorage`/`localStorage` keyed by room
  code so reload/reconnect restores the same seat. Reconnect uses exponential backoff,
  the newest snapshot, and stale-seq rejection.
- All countdowns render from `deadline_at - (server_now + elapsed performance.now())`
  and resync on every message.
- Audio playback uses one `HTMLAudioElement` (`playsinline`, `preload="auto"`), started
  from a user gesture (Start/Play); errors/timeouts send `audio.failed`.
- Full keyboard/screen-reader semantics, ≥44 px targets, WCAG AA contrast,
  `prefers-reduced-motion`, and no colour-only signals.

## 8. Security, privacy and operations

- **Secrets:** none are required for collection. `SLAGERSOR_USER_AGENT` (defaults to
  `SlagerSor/0.1 ( https://github.com/gume/SlagerSor )`) identifies the app to
  MusicBrainz/Wikidata. `.env` is gitignored; `.env.example` documents names only. Planned
  game/admin secrets (`SLAGERSOR_SECRET_KEY`, `SLAGERSOR_ADMIN_PASSWORD`) are added with
  auth in M2. No secrets in logs or frontend bundles.
- **Current console exposure:** v0.1 has **no authentication or CSRF protection**. It
  binds to `127.0.0.1` by default and must not be exposed to untrusted networks. Before
  public deployment, M2 adds password login, signed HttpOnly SameSite session cookies,
  CSRF protection, rate-limited login and auth checks on all console/admin endpoints.
- **Input handling:** Pydantic validation and bounds for all API bodies/queries; service
  validation for year/date (`YYYY[-MM[-DD]]`, year 1000–2100), status enums, scope and
  non-empty text. The console escapes every server string with `esc()` before inserting
  HTML; user/server content is never rendered as raw HTML.
- **Transport:** TLS via reverse proxy in production; secure cookies; HSTS at proxy
  (planned deployment).
- **Provider privacy/etiquette:** rate limits (Deezer 0.15 s, MusicBrainz 1.1 s,
  Wikidata 1.1 s between calls by default), retries with backoff, cached GET responses
  and a meaningful User-Agent. No scraping. Provider tokens are optional helpers only
  (Discogs identification, planned LLM review); verification itself needs none.
- **Privacy:** no accounts, email, location or trackers. Game nicknames are ephemeral;
  statistics are aggregate and anonymous (doc 04). There is no client-side statistics
  store and no offline data.
- **Abuse (planned game):** per-IP limits on room creation/joins; max rooms/players per
  instance; message size/rate limits; room cleanup. Room codes from an unambiguous
  alphabet; 256-bit tokens via `secrets.token_urlsafe`; tokens never logged.
- **Backups:** SQLite file can be copied while the server is stopped or via SQLite's
  online backup API; a `scripts/backup.py` helper and scheduled backups are planned for
  the release milestone. CSV/JSON catalog exports are available now via CLI and
  `/api/export.csv`.
- **Logging/health:** uvicorn access logs, `/api/health` DB check, concise CLI/job logs
  without secrets.
- **Dependencies:** dev extras (`pytest`, `respx`, `pytest-cov`); lock file/audit tooling
  and CI are planned for later milestones.

## 9. Testing strategy

**Implemented (v0.1, 54 tests, no live network)**

- `conftest.py` creates a temporary SQLite DB with migrations applied and fresh settings
  via `SLAGERSOR_*` env overrides, then resets engine/settings caches. Fakes for Deezer,
  MusicBrainz, Wikidata, audio checker and a `Collector` wrapper are injected.
- Normalisation/matching: Unicode folding, version-tag compatibility, scoring gates,
  near-tied ambiguity, candidate selection.
- MusicBrainz: earliest official release extraction (skips bootleg/promotion, live/remix
  secondary types; prefers non-compilation on same year; compilation-only flag; entity
  fallback date) and ISRC/search lookup paths.
- HTTP client (respx): rate limiting, retries/backoff on retryable statuses, cache hit
  avoiding network, failures not cached, refresh bypass, audio check handling.
- Service: track ingest/dedupe, discover modes (tracks/playlist/playlist_id/artist),
  errors and run logging, enrichment (ISRC first, title/artist fallback, Wikidata
  agree/mismatch/absent, ambiguous/near-tied releases, compilation-only, hint fallback,
  locked skip, preview refresh), manual override lock/evidence/audit, metadata-only edit,
  unlock recompute, date validation, bulk genre/scope/active, refresh preview, audio
  check, counts, CSV export, genre seed.
- API (`TestClient`): health/meta/stats, listing filters/sort/pagination, detail,
  PATCH/override/unlock/errors, bulk, verify, CSV export, runs, discover validation,
  background jobs with monkeypatched collector (check_audio, preset, enrich including
  locked skip, job 404), sync preview endpoints, static assets/204 favicon.
- JavaScript syntax: `node --check backend/slagersor/web/assets/app.js`.

**Planned**

- Timeline: all boundary combinations (before/between/after, equal years, duplicates).
- Deck: filters, pool-size requirement, seed uniqueness, seeded determinism,
  exhaustion.
- Engine: full scripts for Classic and each Party setup (simultaneous lock, timeout,
  early reveal, sudden death both branches, host pause/resume, disconnects, paper marks,
  audio failure replacement/abandon), duplicate action ids, illegal commands.
- Stats: formula boundary tests, aggregate idempotency, timeout exclusion, paper opt-in,
  rebuild from `attempts`.
- Game integration: FastAPI TestClient + WebSocket rooms, role-filtered snapshots (assert
  no secret fields before reveal), connect/reconnect, token expiry, audio proxy range
  requests against mocked Deezer.
- Browser smoke tests (optional Playwright, backend only): console load/play/edit; game
  flows against a seeded test DB with stubbed audio.

**CI gates (target):** `ruff check`, `pytest`, `node --check` on web scripts; later
game/frontend smoke tests. No live provider calls in tests.

## 10. Deployment and local development

**Local development (current)**

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e "./backend[dev]"
cp .env.example .env
slagersor-collect db upgrade
slagersor-web                 # migrations + genre seed + console at http://127.0.0.1:8765
```

`slagersor-collect` and `slagersor-web` run from the same venv. If package metadata or
assets change, re-run `pip install -e "./backend"`. `data/` holds `slagersor.db` and
provider caches (`data/cache/<provider>/`), and is gitignored.

**Configuration (environment / `.env`, prefix `SLAGERSOR_`)**

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///<repo>/data/slagersor.db` | SQLAlchemy URL. |
| `USER_AGENT` | `SlagerSor/0.1 ( https://github.com/gume/SlagerSor )` | Contact string for MusicBrainz/Wikidata/preview CDN. |
| `DATA_DIR` | `<repo>/data` | Cache root (`data/cache/...`). |
| `DEEZER_MIN_INTERVAL_S` | `0.15` | Deezer request spacing. |
| `MUSICBRAINZ_MIN_INTERVAL_S` | `1.1` | MusicBrainz request spacing (≤ 1 req/s). |
| `WIKIDATA_MIN_INTERVAL_S` | `1.1` | Wikidata request spacing. |
| `HTTP_MAX_RETRIES` | `7` | Retries per request on retryable statuses/timeouts. |
| `REQUEST_TIMEOUT_S` | `20` | HTTP client timeout. |
| `WEB_HOST` / `WEB_PORT` | `127.0.0.1` / `8765` | Console listen address. |
| `DEEZER_BASE_URL`, `MUSICBRAINZ_BASE_URL`, `WIKIDATA_ENDPOINT` | public endpoints | Overrideable for proxies/tests. |
| `DEEZER_APP_ID`, `DEEZER_ACCESS_TOKEN` | unset | Reserved optional Deezer app credentials; public endpoints need none. |

**Production (planned for game release)**

- Single uvicorn worker on one host; SQLite file on a persistent volume; reverse proxy
  (Caddy/nginx) for TLS. Run migrations (`slagersor-collect db upgrade`) on deploy before
  starting `slagersor-web`/uvicorn.
- Run collection jobs during quiet periods (they are serialized inside the server; the
  CLI can be pointed at the same DB when the server is stopped, or through the console
  while running).
- Docker image/compose and scheduled backups are added in the hardening milestone.
- There is **no static/serverless deployment profile**.

## 11. Delivery milestones

**M0 – Documentation (done)** – concept, software plan, collection plan, statistics,
streaming/console plan.

**M1 – Collection pipeline + collection console (done, v0.1)**
- `backend/` package with SQLAlchemy models, Alembic initial migration, SQLite DB.
- Collector CLI: presets, Deezer discovery (tracks/artist/playlist/playlist_id), legacy
  import, MusicBrainz/Wikidata enrichment, verify, preview check/refresh, manual
  curation, report/list/show, CSV/JSON export, rate limits/cache/retries.
- Embedded HTML console (`slagersor-web`): catalog browsing/filter/sort/pagination,
  stats, detail/evidence/audit, preview streaming, manual override lock/unlock,
  metadata/genres/bulk editing, background jobs, discovery-run history, CSV export,
  EN/HU toggle, dark/light theme.
- Fixture-based pytest suite covering collector, service, API and jobs.
- *Accept:* fresh DB builds from presets without any API token; report distinguishes
  statuses; disputed/unverified songs are never playable; re-running is idempotent;
  console serves catalog, plays Deezer previews and all curation operations work. Content
  seeding (≥100 HU + ≥100 intl playable) continues operationally.

**M2 – Game backend, admin auth, statistics and audio proxy**
- Admin login/session/CSRF, auth on console and admin endpoints.
- Timeline/deck/engine/room manager, REST + WebSocket protocol, round audio proxy/cache
  with round tokens, statistics recording/aggregation and admin stats views.
- *Accept:* role-filtered snapshots expose no secret fields before reveal; classic room
  script over WS completes; audio token expires; stats idempotent; console requires
  login and remains fully usable.

**M3 – Single-phone Classic mode (online web UI)**
- Game home/setup/lobby/room screens in plain HTML/CSS/JS, timeline placement UI, audio
  player, reveal, scoreboard, results; pool-size block; reconnect snapshot handling.
- *Accept:* 2–4 players complete a full online game to target on mobile-sized browsers;
  rules verified; no secret in pre-reveal client state; previews stream through the
  backend proxy.

**M4 – Single-phone Party mode**
- Pass-around placement loop, per-player timer, common seed, sudden death and deck
  exhaustion, Party reveal, results.
- *Accept:* full 3-player Party game on one phone; pending choices hidden; sudden death
  branches tested.

**M5 – Dedicated host + personal phones**
- Join by code/QR, lobby, synchronized rounds/timers/reveal, host screen, reconnect,
  host pause, `audio.failed` handling.
- *Accept:* Playwright-style 3-context test finishes a game with a timeout and a
  reconnect; all screens reveal simultaneously; personal phones remain silent.

**M6 – Host + paper / year cards**
- Paper setup (optional roster), host reveal flow, manual marking, seed year display,
  printable instructions/card sheet, stats opt-in.
- *Accept:* host runs a paper game with roster and win condition; manual marks do not
  affect global stats unless enabled.

**M7 – Hardening and release**
- Full test matrix, accessibility pass, EN/HU string audit, rate limiting, backups,
  privacy/legal notes, Docker/compose deployment, seed catalog expansion (target
  ≥ 300 HU + ≥ 300 international playable), `1.0` tag.
- *Accept:* CI green; restore drill documented; a new operator can deploy the online
  profile using the README/docs.

**Later / backlog:** dedicated-device Classic, printable year-card packs, more
modes/languages, accounts/history, PostgreSQL scaling.

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Wrong gameplay years (Deezer reissue dates) | Unfair game, lost trust | Never use Deezer dates alone; MB + linked Wikidata/manual evidence; `disputed` excluded; console shows sources side by side. |
| Preview URLs expire / region-blocked / removed | Song unplayable mid-game | Refresh from Deezer track id (`refresh-preview`, enrich, planned game proxy); ranged preview check; game skip/replace/abandon flow; operator `check-audio` reports. |
| Online-only dependency (backend/Deezer outage) | Game cannot run | Accepted product decision; explicit "Reconnecting…" state, server-authoritative snapshots, preview refresh; no offline fallback to maintain. |
| Deezer / MusicBrainz / Wikidata API changes or rate limits | Collection stalls | Thin provider modules, cached responses, polite rate limits/backoff, fixture-based tests, manual evidence fallback. |
| Preview caching / licensing | Takedown / legal | Stream from Deezer official URLs; no public redistribution or bundling; transient server cache only during play (game); delete cached bytes and deactivate song on takedown request; clear attribution. |
| Unauthenticated v0.1 console | Unauthorized edits if exposed | Loopback default; documented localhost-only; admin auth/CSRF/rate limits before public deployment (M2). |
| Browser autoplay / audio quirks (iOS Safari) | Playback fails | Start every clip from a user gesture, handle play rejection, visible error/retry, server audio failure flow, `playsinline`; WebKit smoke testing optional. |
| Phone browsers sleeping / users switching apps | Missed timers, disconnects | Server deadlines, snapshot on reconnect, host pause, wake lock on host. |
| In-memory room/job state lost on restart | Abandoned live games / lost job logs | Deploy outside play times; durable catalog/audit/discovery runs; document limitation. |
| SQLite write contention | Sluggish reveals/jobs | WAL, short transactions, single process, batch stats in one transaction; `DATABASE_URL` escape hatch. |
| Cheating / peeking in a social game | Perceived unfairness | Out of scope to prevent; paper/host rulings; no hidden-info leaks in protocol. |
| Scope creep (many modes/devices) | Nothing ships | Milestone order: console → game backend → Classic → Party single-phone → dedicated → paper; non-goals enforced. |
| Difficulty metric noisy / context-dependent | Bad recommendations | Minimum sample size, smoothing, show sample count, tier filter optional; future model (doc 04). |

## 13. Definition of done for v1

- A group can play Classic mode on one phone, Party mode on one phone, Party with a
  dedicated host + personal phones, and Party with pen/paper/year cards — all online,
  served by the self-hosted backend, with previews streamed from Deezer at play time.
- Only verified/corroborated songs with working previews are played; collection needs no
  API token; admins can review, fix, approve and reject songs in the console; all edits
  are audited and admin endpoints are authenticated.
- No offline packs, airplane-mode play, embedded audio library or client-side
  statistics exist; preview failures follow the replace/abandon rules.
- Backend statistics compute easy/hard songs per doc 04 and are visible in admin.
- Automated tests cover timeline, engine flows, stats, API/WS rooms, audio proxy and
  console endpoints; CI green; single-process deployment with HTTPS and backups
  documented.
- UI is available in Hungarian and English with an extensible dictionary; mobile
  accessibility checks pass.
