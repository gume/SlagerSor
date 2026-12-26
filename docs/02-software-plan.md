# 02 – Software Plan

Status: planned architecture for implementation after the collection phase. This file is
the reference for repository layout, protocols, data model, security, tests, deployment
and delivery order.

## 1. Goals and constraints

**What we build**

- An installable, mobile-first PWA that works in two deployment profiles from one code
  base:
  - **Static / serverless profile** – app + catalog packs hosted as static files (e.g.
    GitHub Pages); single-phone Classic and Party, and paper-host play, run fully in the
    browser, offline after a pack download; no backend required.
  - **Full self-hosted profile** – FastAPI backend with SQLite, live rooms for dedicated
    host + personal phones, global statistics and a desktop admin UI.
- One backend package that also runs the song collector CLI, sharing the same database
  models.
- Verified song catalog (MusicBrainz primary, Wikidata/manual corroboration — no
  token-gated sources), static pack export, game flows (Classic single-phone; Party
  single-phone; Party dedicated host + phones; Party host + paper), and anonymous
  difficulty statistics (global on the backend, local in static play).
- Easy maintenance: SQLite file + Alembic migrations, one Docker container for the full
  profile, CLI + admin UI; static profile needs only file hosting. No external services
  required at runtime except fetching Deezer previews (or none at all with an embedded
  audio pack).

**Constraints**

- Python code must run on Python **3.10+** (the development machine has 3.10); Node 20+
  for the frontend (machine has Node 24).
- Small scale: a handful of concurrent rooms on one instance; no high-availability
  requirement.
- No user accounts. No personal data beyond ephemeral nicknames shown in a room.
- Mobile browsers: current iOS Safari and Android Chrome (PWA install optional).
- Unrevealed song identity must never be sent to a guessing client before reveal.
- Single-phone play must not depend on the backend: the static profile is a first-class
  target, not a degraded fallback. Offline packs and their licensing are specified in
  [05-offline-packs.md](05-offline-packs.md).

## 2. Architecture overview

```
PROFILE A — static / serverless (GitHub Pages or any static host)

  Phone PWA (installable)                       static files over HTTPS
  React/TS/Vite ──► app shell (service worker precache)
       │        └─► catalog pack (index/manifest/songs JSON + optional audio) ──► Cache Storage / IndexedDB
       └─ local game core (Classic, single-phone Party, paper host) + local stats
  No /api, no /ws. Audio: embedded clip blob or remote Deezer preview cached locally.

PROFILE B — full self-hosted (adds backend)

                         ┌──────────────────────────────────────────────┐
  Phone PWA (host/player)│  FastAPI process (single uvicorn worker)     │
  React/TS/Vite  ◄──────►│  /api/*   REST + admin                       │
  HTTPS + WSS            │  /ws/rooms/{code}  live game protocol        │
                         │  /api/audio/{token}  preview stream          │
  Admin desktop browser  │  /  static built PWA + /admin                │
        │                │                                              │
        └───────────────►│  Game engine (in-memory rooms, asyncio)      │
                         │  Services: deck, timeline, stats, audio cache│
                         └───────────────┬──────────────────────────────┘
                                         │ SQLAlchemy
                         ┌───────────────▼──────────────┐
                         │ SQLite (WAL) + Alembic       │
                         │ songs, evidence, stats, audit│
                         └───────────────▲──────────────┘
                                         │ same models
                         ┌───────────────┴──────────────┐
   Collector CLI ───────►│ slagersor-collect            │──► Deezer API (discovery, previews)
   (operator, cron)      │ discover/enrich/build-pack   │──► MusicBrainz API
                         └──────────────────────────────┘──► Wikidata API
```

- **Static profile needs no backend.** The PWA, the pure TypeScript game core and
  downloaded packs are sufficient for Classic and single-phone Party (and the paper
  host). This is developed and tested from M3/M4 onward and finalized in M5; details and
  licensing in [05-offline-packs.md](05-offline-packs.md).

- **Single process, single worker.** Live rooms are in memory and timers are asyncio
  tasks; SQLite + WebSocket fan-out assume one process. Horizontal scaling would need a
  shared room store (Redis) and is out of scope.
- **Server-authoritative game.** Clients send intents (lock gap); the server owns the
  deck, secret song, deadlines, scoring and reveal. The engine is written as a
  deterministic state machine with injected clock and idempotency keys so it can be
  unit-tested.
- **One deployable.** FastAPI serves the API, WebSocket, audio proxy and the built
  frontend static files. No separate reverse proxy is required for development; a
  TLS-terminating proxy (Caddy/nginx) is required in production for PWA installation.
- **Runtime audio.** In the backend profile the server maps an opaque, unguessable audio
  token to the round's Deezer preview, fetches it on demand, caches it briefly in
  `data/audio-cache/`, and streams it with HTTP Range support. Clients never receive the
  Deezer URL or song id before reveal. In the static profile audio comes from an embedded
  pack clip (served as a blob) or from a remote Deezer preview obtained by the client and
  cached locally; see doc 05.

## 3. Technology choices

| Layer | Choice | Why / alternatives |
| --- | --- | --- |
| Language (backend) | Python 3.10+ | Existing prototype, collector and game engine share one language. |
| Web framework | FastAPI + Uvicorn | Native async, WebSocket, Pydantic schemas, OpenAPI; lightweight. |
| ORM / DB | SQLAlchemy 2.0 + Alembic; SQLite (WAL) | Single-file DB is easy to back up and inspect; `DATABASE_URL` allows PostgreSQL later. |
| Validation | Pydantic v2 | Request/response validation; shared with collector settings. |
| Collector CLI | Typer + Rich | Friendly commands, progress, tables; pure-Python. |
| HTTP client | httpx | Timeouts, retries, test transports. |
| Frontend | React + TypeScript + Vite | Large ecosystem, simple PWA setup; SvelteKit is a viable alternative but React is chosen. |
| Routing / data | React Router; TanStack Query for REST/admin | Server state separated from live game state. |
| Live game client state | React context + reducer over WS events | Small state; no heavy global store needed. |
| Styling | Tailwind CSS + small component primitives | Fast mobile UI; no component library lock-in. |
| i18n | i18next / react-i18next (`hu`, `en` + extensible locale files) | Externalised strings from the start; language names, genre labels and pack labels localized. |
| PWA | vite-plugin-pwa (Workbox) for the app shell + explicit pack download manager | App-shell precache, manifest, install prompt; pack/audio storage handled explicitly (not by precache) so updates and eviction are controlled. |
| Offline engine / storage | `frontend/src/core` (pure TypeScript rules); IndexedDB (`idb`) + Cache Storage for packs/blobs; WebCrypto SHA-256 | Same rules as the Python engine, enforced by shared JSON test vectors; survives offline reloads; no backend dependency. |
| Tests | pytest, respx, FastAPI TestClient; Vitest + Testing Library; Playwright (online and offline contexts) | Backend, shared core, rule-parity vectors, frontend unit, and multi-browser-scenario E2E with fake audio. |
| Quality | Ruff, mypy (non-blocking strictness), ESLint, Prettier, tsc | CI gates. |
| Packaging | Dockerfile + docker-compose.yml (full profile); static `frontend/dist` deployable to GitHub Pages (static profile) | One container + volume for the backend; serverless needs only file hosting. |

Not chosen: Django/Channels (heavier than needed for this app), Next.js (server rendering
adds nothing to a real-time single-page PWA and would split the backend language),
native apps (PWA requirement), PostgreSQL-only (SQLite is sufficient and simpler).

## 4. Repository layout (target)

```
.
├── README.md
├── docs/                          # this documentation
├── backend/
│   ├── pyproject.toml             # deps, ruff/pytest config, console scripts
│   ├── alembic.ini
│   ├── migrations/                # Alembic revisions
│   ├── slagersor/
│   │   ├── config.py              # env settings (DB URL, tokens, admin password...)
│   │   ├── db.py                  # engine/session helpers
│   │   ├── models/                # SQLAlchemy models: songs, stats, games, audit
│   │   ├── collector/
│   │   │   ├── cli.py             # slagersor-collect
│   │   │   ├── deezer.py          # Deezer client + rate limiting
│   │   │   ├── musicbrainz.py     # MB client + recording resolution
│   │   │   ├── wikidata.py        # keyless cross-check linked by MBID
│   │   │   ├── matching.py        # normalisation, similarity, version tags
│   │   │   ├── verification.py    # year evidence -> status/year resolution
│   │   │   ├── packs.py           # static catalog pack builder (doc 05)
│   │   │   ├── presets.yaml       # curated discovery presets
│   │   │   └── service.py         # DB transactions for discovery/enrich/import
│   │   └── server/
│   │       ├── main.py            # FastAPI app factory, static mounting
│   │       ├── deps.py            # sessions, auth dependencies
│   │       ├── api/               # meta, rooms, admin, audio routers
│   │       ├── game/              # engine, timeline, deck, room manager, protocols
│   │       ├── realtime/          # WS endpoint, connection hub
│   │       └── services/          # audio proxy/cache, stats, deck queries
│   ├── tests/                     # pytest (unit + API + WS flows + fixtures)
│   └── ...
├── frontend/
│   ├── package.json / vite.config.ts / tsconfig.json
│   ├── public/                    # icons, manifest assets
│   ├── e2e/                       # Playwright specs
│   └── src/
│       ├── app/                   # router, providers, error boundary, profile switch
│       ├── pages/                 # Home, Create, Join, Room, Play, Packs, Admin, Stats
│       ├── core/                  # pure TS rules: timeline, deck, local engines, stats, pack validation
│       ├── local/                 # IndexedDB/Cache Storage, pack download manager, local stats
│       ├── game/                  # game ws store, reducers, selectors
│       ├── components/            # Timeline, GapButton, SongCard, AudioPlayer...
│       ├── api/                   # typed REST client + WS client (backend profile)
│       ├── i18n/                  # locale files: hu, en (+ future languages)
│       └── styles/
├── shared/
│   └── rule-vectors/              # JSON rule scenarios consumed by pytest and Vitest (parity)
├── data/                          # runtime data (gitignored): slagersor.db, caches, exports, local packs
├── scripts/                       # backup, deploy helpers
├── Dockerfile
├── docker-compose.yml
├── .env.example
└── .github/workflows/             # CI, GitHub Pages deployment (static profile)
```

Root-level prototype files (`deezer_play.py`, `build_hu_bank.py`,
`hungarian_songs.*`, `songs/`) are **not** part of the production package. They remain
as reference; `slagersor-collect import-legacy` reads `hungarian_songs.json/yaml` as
unverified candidates. After M1 they can be moved to `legacy/` (decision left to the
owner; nothing is deleted by the implementation).

## 5. Data model

All tables use integer surrogate keys unless stated. JSON columns are used only for
immutable snapshots/settings. Timestamps are UTC ISO-8601. Alembic is the only way schema
changes reach an existing DB.

### 5.1 Catalog

**`songs`** – one row per catalog song (a specific recording). Created unverified from a
Deezer candidate; promoted after verification.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | int PK | Internal id; not sent to guessing clients before reveal in the backend profile; exported as the song id in static packs. |
| `title` | text | Display title (canonical; editable). |
| `artist` | text | Display artist (canonical; editable). |
| `year` | int nullable | Gameplay year (resolved candidate when not yet verified). |
| `year_date` | text nullable | Full/partial ISO date from the selected evidence (e.g. `1975-10-31`). |
| `year_precision` | text nullable | `day` / `month` / `year`. |
| `year_status` | text | `verified` / `corroborated` / `disputed` / `unverified` / `rejected` (see 5.3). Indexed. |
| `year_locked` | bool | Manual override; collector never overwrites year/status automatically. |
| `status_note` | text nullable | Short reason for disputed/rejected/manual decisions. |
| `scope` | text | `hu` or `intl`. Indexed. |
| `active` | bool | Admin switch (e.g. broken preview); only active + verified is playable. |
| `mb_recording_id` | text nullable | MusicBrainz recording MBID (selected match). |
| `mb_release_group_id` | text nullable | Release group used for the earliest official date. |
| `wikidata_qid` | text nullable | Wikidata item linked to the selected MB recording / release group (corroboration). |
| `created_at`, `updated_at` | datetime | |

**`genres`** (`id`, `slug` unique, `name_en`, `name_hu`) and **`song_genres`**
(`song_id`, `genre_id`, PK both). Seed rows: pop, rock, disco-funk, dance-electronic,
hiphop-rap, rnb-soul, folk-world, jazz-blues, metal, classical-film, other.

**`external_tracks`** – Deezer (and any future provider) track candidates attached to a
song. Many per song (compilation duplicates); exactly one preferred per song (enforced
by service + partial unique index).

| Column | Notes |
| --- | --- |
| `id` PK, `song_id` FK → songs | |
| `provider` | `deezer` for now. |
| `external_id` | Provider track id as text; unique with provider. |
| `title`, `artist`, `album` | Raw provider values (audit/debug). |
| `release_date` | Raw provider date (hint only, never gameplay truth). |
| `duration_ms`, `bpm` | Provider values where present. |
| `preview_url` | Latest known preview URL (may expire; runtime refreshes by external id). |
| `preview_checked_at`, `preview_ok` | Last audio availability check. |
| `is_preferred` | Canonical audio track for the song. |
| `discovered_via` | Human-readable origin, e.g. `preset:hu-retro / playlist:123`. |
| `raw` JSON nullable | Selected raw track fields (not full playlist payloads). |
| `created_at`, `updated_at` | |

**`year_evidence`** – immutable evidence rows, one per source/match attempt that produced
a year (and optionally failed matches kept for audit).

| Column | Notes |
| --- | --- |
| `id` PK, `song_id` FK | |
| `source` | `deezer_hint` / `musicbrainz` / `wikidata` / `manual` / `other`. (Discogs is not used.) |
| `external_id`, `source_url` | MB recording/release-group MBID, Wikidata QID, or URL for manual evidence. |
| `proposed_year` int nullable, `proposed_date` text nullable | |
| `match_score` float nullable | 0–1 similarity confidence. |
| `detail` text nullable | Human-readable match summary, release group used, rejection reason. |
| `fetched_at`, `created_at` | |

Deezer hint rows are never authoritative. Evidence rows for a song are shown side by side
in the admin UI.

**`admin_audit`** – `id`, `at`, `actor` (`cli`, `admin`, `collector`), `action`,
`song_id` nullable, `before` JSON nullable, `after` JSON nullable, `note`.

### 5.2 Statistics

**`song_stats`** (one row per song): `song_id` PK/FK, `attempts`, `correct`, `timeouts`,
`aborted_audio_failures`, `response_ms_sum`, `last_attempted_at`, `updated_at`.
`attempts` counts only **committed placements**; timeouts are tracked separately and
excluded from accuracy. Difficulty is computed on read (section 04).

**`song_mode_stats`**: `(song_id, mode)` PK, `attempts`, `correct`, `timeouts`,
`updated_at`. Modes: `classic`, `party`.

**`attempts`** (append-only event log): `id` PK, `event_key` unique text (idempotency,
e.g. `game_uuid:round:seat`), `song_id` FK, `mode`, `correct` bool, `placement_lower_year`
int nullable, `placement_upper_year` int nullable, `line_length`, `gap_index`,
`gap_count`, `response_ms` nullable, `player_ref` nullable (random local UUID, no PII),
`created_at`. Indexed on `(song_id, created_at)`.

**`games`** (finished/aborted history): `id` UUID PK, `mode`, `setup`, `settings` JSON,
`rounds_played`, `started_at`, `ended_at`, `outcome` (`finished`, `aborted`).
**`game_players`**: `game_id` FK, `seat`, `display_name`, `correct_count`, `rank`,
`player_ref` nullable. Nicknames are ephemeral game data, not accounts.

### 5.3 Statuses and invariants

| Status | Meaning | Playable |
| --- | --- | --- |
| `unverified` | Only non-authoritative hints (usually Deezer date) or no confident match yet. | No |
| `verified` | Year resolved from one confident authoritative source (MusicBrainz) or a manual decision with evidence and note. | **Yes** |
| `corroborated` | MusicBrainz and a keyless second source (Wikidata item linked by MBID) agree on the year, or a reviewer confirms a second source (e.g. Wikipedia / label discography URL) in the note. | **Yes** |
| `disputed` | MusicBrainz and Wikidata linked to the selected MBID disagree, or matching is too ambiguous to choose. | No |
| `rejected` | Deliberately not usable (no preview, not a song, karaoke/duplicate, policy). | No |

Playable deck predicate: `active = true AND year_status IN ('verified','corroborated')
AND year IS NOT NULL AND a preferred external track exists`. `year_locked` is not part
of the predicate — locked manual entries are playable when their status is `verified` or
`corroborated`. Collection/verification logic is specified in
[03-song-collection.md](03-song-collection.md).

### 5.4 Derived / not stored

- Difficulty tier and smoothed accuracy: computed from `song_stats` on read (SQL or
  Python helper shared by API and deck query). No denormalised tier to drift.
- Playable flag: query condition, not a mutable column.
- Era/decade: computed from `year`.

## 6. Backend design

### 6.1 Modules

- `server/services/catalog.py` – deck candidate query (filters + playable predicate),
  metadata listing, stats snapshot.
- `server/services/audio.py` – resolve a preferred Deezer track, refresh preview URL via
  Deezer API if needed, fetch/cache bytes, range streaming, token registry for active
  rounds.
- `server/services/stats.py` – record attempts idempotently, update aggregates, CSV
  export.
- `server/game/timeline.py` – **single source of truth** for placement validity:
  `valid_gap(years, gap_index, song_year) -> bool` and `valid_gaps(...)`. Pure functions.
- `server/game/deck.py` – seeded random deck creation, seed draw, replacement on audio
  failure. Stores `DeckState` in room.
- `server/game/engine.py` – mode/setup state machines. Commands in, events +
  new state out. No I/O. Uses injected `now()`.
- `server/game/room_manager.py` – live rooms (in-memory), tokens, per-room asyncio lock,
  timer tasks, WebSocket subscriber registry, cleanup of idle rooms (e.g. 2 h after end
  or empty), orchestration of engine + stats + audio tokens.
- `server/realtime/ws.py` – accept/authenticate, snapshot on connect, fan-out.
- `server/api/*` – REST endpoints.
- `collector/*` – see doc 03.

### 6.2 State machines

**Room phases:** `lobby → playing (round phases) → finished`; `lobby/playing → aborted`.

Classic round phases (single phone, one active seat): `handoff → listening_placing →
revealed → (next handoff | finished)`. The secret song and every client-visible field
are defined in the engine snapshot serializer per role.

Party phases (all setups): `ready → listening_placing → revealed → (next round |
sudden_death round | finished)`. Single-phone Party inserts a sequential `handoff` loop
inside `listening_placing` (`seat 0..N-1` lock one at a time) and reveals after the last.
Paper mode has `host_placing → revealed`; the host reveals manually or on deadline.

**Timer semantics**

- Deadlines are stored as UTC epoch ms from the server clock and broadcast with
  `server_now` so clients can compute a monotonic countdown. Server timers are the
  authority; a client-side timer reaching zero only disables input.
- On expiry the room lock processes "timeout" then proceeds (auto-reveal in Party;
  Classic only if an optional timer is enabled).
- Paper mode deadline auto-reveals. Dedicated host disconnect pauses timers (remaining
  time stored); resume restores deadlines.
- Timers are cancelled on phase change. A command arriving after a deadline/phase
  change is rejected and the fresh snapshot is returned.

**Validation on lock:** seat exists, active, phase accepts placements for that seat, no
existing locked placement, `gap_index` in `0..len(line)`, action not a duplicate. First
valid lock wins. Result is computed at lock time (or reveal time — same pure function) and
stored server-side; clients do not report correctness.

**Win logic** is implemented exactly as in the concept: Classic immediate at target;
Party check after reveal, sudden-death filter for tied leaders; deck exhaustion fallback.

**Idempotency:** client commands carry a UUID `action_id`; room tracks recent applied
action ids per seat and returns the current snapshot for duplicates. Stats use
`event_key = "{game_uuid}:{round}:{seat}"` for DB-level dedupe.

### 6.3 Secrecy boundary

- A **round secret** = `{song_id, title, artist, year, preview source}`. It lives only in
  the room manager until reveal.
- Before reveal, guessing clients receive: round number, phase, deadline, audio capability
  (if they are the audio device), and their own line/lock state. No title, artist, year,
  album, Deezer id or preview URL.
- The audio endpoint is `/api/audio/{audio_token}` where `audio_token` is 256-bit random,
  valid only for the round and only for the audio device's role; it expires at reveal.
  The proxy keeps the Deezer URL server-side.
- After reveal, all clients get `title`, `artist`, `year`, the correct gap(s), and results.
  The correct position is shown by highlighting the valid gaps; in the UI the song card is
  rendered in its correct place alongside the player's choice.
- Song database, admin API and catalog stats are admin-authenticated. No public
  "lookup song by id" endpoint exists.

### 6.4 REST API (prefix `/api`)

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | none | liveness + DB check |
| GET | `/meta` | none | genres, year bounds, limits, defaults, setup capability, app version |
| POST | `/rooms` | none | create room: `{mode, setup, settings, host_name}` → `{code, host_token, snapshot}` |
| POST | `/rooms/{code}/join` | none | join: `{name, player_token?}` → `{seat, player_token, snapshot}` (token present = reconnect) |
| GET | `/rooms/{code}/snapshot` | room token | snapshot for that role (fallback/reconnect) |
| GET | `/audio/{audio_token}` | token capability | stream cached preview, supports Range, HEAD |
| WS | `/ws/rooms/{code}?token=…` | room token | live protocol (6.5) |

Room creation validates settings against `/meta` and the current playable pool. Unknown
room/expired tokens return 404/401 with stable error codes. JSON errors follow
`{ "error": { "code": "...", "message": "...", "details": {...} } }`.

**Admin API** (prefix `/api/admin`, session cookie except login; rate-limited login):

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/login`, `/logout` | password → signed HttpOnly session cookie |
| GET | `/summary` | counts by status/scope, catalog gaps, review queue |
| GET | `/songs` | filter: q, status, scope, genre, year_from/to, active, sort; paginate |
| GET | `/songs/{id}` | song + external tracks + evidence rows + stats + audit |
| PATCH | `/songs/{id}` | edit title/artist/year/year_status/year_locked/active/scope/notes/genres; audit-logged |
| POST | `/songs/{id}/evidence` | add manual evidence row (URL, note, proposed year) |
| POST | `/songs/{id}/approve` | shortcut: set verified/corroborated with note |
| POST | `/songs/{id}/reject` | shortcut: reject with reason |
| GET | `/stats/songs` | aggregated stats + difficulty tier, sortable; filters |
| GET | `/stats/summary` | attempts, accuracy, distribution, recent games |
| GET | `/export/songs.csv` | full catalog export (UTF-8 BOM for Excel) |

Editing a year or status always sets `year_locked = true` unless explicitly cleared;
clearing the lock allows the collector to re-resolve (it never silently overwrites).

### 6.5 WebSocket protocol

Endpoint: `wss://host/ws/rooms/{code}?token={host_token|player_token}`. The token
determines role and seat; the URL identifies the room. The server sends a full
`snapshot` immediately after connect; all later messages are typed events. Every client
message has `{type, action_id, payload}`; every server message has
`{type, seq, server_now, payload}`. `seq` increments per room so clients can detect
missed events and request a new snapshot. Protocol version is in `/meta`; breaking
changes bump it.

Client → server commands (`type`):

| Command | Who | Payload | Notes |
| --- | --- | --- | --- |
| `settings.update` | host | partial settings | lobby only; validated |
| `player.add` | host | `{name}` | paper-mode roster / host-managed seats |
| `player.remove` | host | `{seat}` | lobby only |
| `player.ready` | player | `{}` | optional lobby readiness display |
| `game.start` | host | `{}` | only when pool/target valid; draws seeds, enters first phase |
| `round.start` | host | `{}` | dedicated/paper: begins listening phase; single-phone: after handoff |
| `seat.ready` | active/current seat | `{}` | dismiss handoff, start this seat's placement window (single-phone) |
| `placement.lock` | seat allowed to place | `{gap_index}` | validated; idempotent via action_id |
| `host.reveal` | host | `{}` | paper: reveal now; party: reveal early only if allowed (default off) |
| `result.mark` | host | `{seat, correct}` | paper roster scoreboard; records stats only if room opt-in |
| `round.next` | host | `{}` | advance after reveal (auto in dedicated party by default) |
| `audio.failed` | audio device | `{reason}` | before any lock → replace song; after lock → abandon round |
| `game.abort` | host | `{}` | ends without scoring current round |
| `game.rematch` | host | `{}` | same settings, fresh deck, back to lobby-or-playing |
| `snapshot.request` | any | `{}` | resend snapshot |

Server events (`type`): `snapshot`, `room.updated`, `game.started`, `phase.changed`
(handoff/listening/revealed), `round.started` (round no., audio token for audio role if
any, deadline), `seat.locked` (public count + per-seat locked flag; never the chosen gap
of someone else, never any secret metadata), `round.revealed` (secret metadata, correct
gaps, per-seat results, score deltas, standings, sudden-death info), `player.joined`,
`player.left`, `timer.synced`, `game.finished` (winner seats, final lines, round recap),
`game.aborted`, `error`. `snapshot` is always complete and role-filtered, so clients can
be stateless about missed events; events are convenience deltas.

### 6.6 Audio service

1. On round start (or audio.failed replacement), the room reserves an audio token for the
   audio role and resolves the preferred Deezer track.
2. Request `/api/audio/{token}`: look up song; if preview URL is missing/expired, call
   Deezer track endpoint again; fetch preview with httpx, enforce content type
   `audio/mpeg`, limit size (≤ 2 MB), cache to `data/audio-cache/{deezer_id}.mp3` with
   short TTL (e.g. 7 days) and serve from cache. Range requests are supported via
   Starlette's `FileResponse`/manual slice. On upstream failure return 502 with a JSON
   error; client emits `audio.failed`.
3. Token is invalidated at reveal/abort/finish. Tokens are single-round and stored only
   in memory. Audio bytes are not committed to git or bundled in the PWA.
4. Warm cache opportunistically on `round.start` for the audio device: start fetching
   immediately so playback begins fast; preload `<audio preload="auto">`.

### 6.7 Statistics recording

At reveal, for every **committed** placement in a scored round, one DB transaction
inserts `attempts` (unique `event_key`) and upserts `song_stats` and `song_mode_stats`
only if the insert succeeded (SQLite `INSERT ... ON CONFLICT DO NOTHING` / pre-check
inside transaction). Timeouts increment `timeouts` but not `attempts`. Seeds, aborted
rounds, replaced audio-failure songs and unmarked paper seats create nothing. Actual UI
for this lives in doc 04.

## 7. Frontend design

### 7.1 Routes

The routes below are profile-aware. The **static profile** uses local play and pack
management instead of backend rooms:

| Route | Profile | Content |
| --- | --- | --- |
| `/` | both | Backend: Create game, Join (code), Install hint. Static (or "Play offline" in backend): Play on this phone, Packs, Install hint. Rules/Help, language switch. |
| `/create` | backend | Setup wizard (mode → setup → filters with live pool count → options) → creates room |
| `/join` | backend | Code entry (prefilled by QR link `/join?code=…`) + nickname |
| `/room/:code` | backend | One adaptive screen: lobby, handoff, play, reveal, scoreboard, results, waiting states |
| `/play` | both | Local single-phone game: pack selection, mode/setup/filters with local pool count, then the same play/reveal/results screens driven by `core` (Classic, single-phone Party, paper host). |
| `/packs` | both (offline manager) | Catalog pack list, download/update/delete, storage usage, local stats reset. |
| `/admin`, `/admin/login` | backend | Catalog table, review queue, song editor, stats dashboard; password login. |
| `*` | both | Not found |

`/room/:code` keeps host/player role and token in memory + `localStorage` (keyed by room
code) so a page reload / phone call reconnects to the same seat. The host role on a
desktop in dedicated mode shows the "big screen" layout (code/QR, listening state,
reveal with large typography, scoreboard). Player screens use a compact card layout.
`/play` uses the same presentational components with local state; it works with no
network once a pack (with audio) is installed.

### 7.2 Client state and real-time handling

- `useRoomSocket(code, token)` hook: connects WS, auto-reconnects with exponential
  backoff + jitter, reconnects immediately on `online`/visibility change, replaces state
  with the newest `snapshot`, ignores stale `seq`.
- Local UI state: currently selected gap, local confirm-in-flight state, sound enabled.
  Pending selection is cleared on handoff/lock/reveal so no other player sees it.
- REST via TanStack Query for `/meta`, admin pages; never cache audio or room snapshots
  in the service worker.
- All countdowns render from `deadline_at - (server_now + elapsed performance.now())`;
  resync on every message; smooth via requestAnimationFrame or 250 ms interval.
- Error boundary + toast for connection loss; "Reconnecting…" banner with room state
  preserved while offline.
- **Static profile:** a local controller drives the same pure state machines in
  `frontend/src/core` with a local clock and deck; no WebSocket. State is persisted to
  IndexedDB between phases so a reload/phone call does not lose a game in progress.
  Packs and local stats are read from IndexedDB (doc 05).

### 7.3 Audio playback

- One `HTMLAudioElement` per page (`playsinline`, `preload="auto"`). A user gesture
  always precedes `play()` (tap Start / Play) to satisfy iOS autoplay policy. Handle
  `play()` rejection by showing an explicit "Tap to play" button and emitting nothing
  until the user confirms or the audio fails.
- **Backend profile:** audio source is fetched from `/api/audio/{token}` as a same-origin
  URL; no third-party audio domains in CSP. `audio.failed` is sent after network
  error/timeout (e.g. 8 s to first byte, `error` event) so the host/engine can replace or
  abandon the round.
- **Static profile:** embedded pack clips are read as Blobs from Cache Storage and played
  via `URL.createObjectURL` (works offline, no server/range handling). Remote clips are
  fetched (Deezer CDN allowed in `connect-src`/`media-src` for this profile), validated,
  cached as a Blob and then played the same way. Fetch failures use the same
  skip/replace rule as a failed audio load.
- `navigator.wakeLock.request('screen')` on host/active place screens where available,
  released on reveal/exit.
- Haptics via `navigator.vibrate` on lock (where supported). No audio cues during
  guessing that could leak timing.

### 7.4 PWA

- `manifest.webmanifest`: name SlágerSor, short_name, `display: standalone`, portrait
  primary, theme/background colours, 192/512/maskable icons, relative `start_url`/`scope`
  (so the same build works at `/` or a GitHub Pages subpath), `lang`.
- Workbox precaches the hashed app shell, icons and locale files; navigate fallback to
  `index.html`. **Backend profile:** `NetworkOnly` for `/api/*`, `/ws/*`, `/audio/*` — live
  rooms require connectivity; the offline page points to offline single-phone play if a
  pack is installed. **Static profile:** pack JSON and audio are never Workbox-precached;
  the pack download manager fetches, verifies and stores them explicitly in IndexedDB /
  Cache Storage, and the game plays from those stores (doc 05). This keeps pack updates,
  eviction and storage quotas under app control instead of opaque runtime caching.
- Pack download/update UI with progress, checksum verification, quota check and delete;
  the app shell can update independently of packs. New service worker activates with a
  "New version available – reload" toast.
- Install hint: one dismissible card on Home (shown on supported browsers); no install
  requirement for players (join works in any browser; PWA advantage is full-screen,
  home-screen icon and offline packs).
- HTTPS is required for install and service worker; localhost is exempt in development.

### 7.5 Key components

- `Timeline` (line cards, gap buttons, read-only mode, highlight valid gaps on reveal),
  `GapButton`, `SongCard` (title/artist/year/placeholder during animation), `AudioPlayer`
  (play/replay/volume/error), `CountdownRing/Bar`, `HandoffScreen`, `Lobby`, `QrCode`
  (QR rendering of join URL; generated client-side), `JoinCode`, `Scoreboard`,
  `RevealPanel`, `ResultsPanel`, `PaperRoster` (host scoreboard), `ConnectionBanner`,
  `InstallHint`, `LanguageSwitch`, plus offline/profile components: `ProfileHome`,
  `PackManager`, `PackCard`, `DownloadProgress`, `StorageMeter`, `OfflineBadge`,
  `LocalPlayController` (no-UI controller using `core`).
- QR codes only encode the join URL; no camera permissions or scanner library in-app
  (players use the phone camera app or type the code). Static profile has no QR/room
  entry.

### 7.6 Accessibility and i18n

- Semantic buttons, focus management on phase change (focus heading / primary action),
  `aria-live` announcements for locks, timer expiry and reveal, visible focus rings,
  ≥ 44 px targets, contrast-checked palette, `prefers-reduced-motion`.
- **Multi-language:** locale files under `frontend/src/i18n/` (`hu`, `en` shipped; more
  languages added by contributors without code changes — i18next pluralisation,
  interpolation, fallback to English, missing-key check in CI). The language switch is
  available on Home/settings and persisted; initial language follows the browser locale
  if supported, otherwise English. Genre labels, pack labels, rules/help, error messages
  and accessibility labels are all translated. Song titles/artist names are content, not
  translated.
- Dates/years are rendered as plain years (no locale-dependent formatting).

## 8. Security, privacy, operations

- **Secrets:** the backend needs `SLAGERSOR_SECRET_KEY` (session signing) and
  `SLAGERSOR_ADMIN_PASSWORD`; optionally Deezer app credentials for higher-volume
  preview fetching. **No Discogs token and no other third-party API key is used.**
  `SLAGERSOR_USER_AGENT` carries a meaningful contact for MusicBrainz / Wikidata /
  Wikipedia (e.g. `SlagerSor/0.1 ( https://github.com/<owner>/<repo> )`; see doc 03
  §3.5). All via environment, `.env` gitignored, `.env.example` documents names only.
  No secrets in logs or the frontend bundle. The static profile has no secrets at all.
- **Offline data:** packs are untrusted input (schema validation, size caps, no HTML
  injection, only HTTPS audio URLs); checksums are verified before activation; local
  stats and settings never leave the device. Details: doc 05 §10.
- **Transport:** TLS via reverse proxy in production; secure cookies; HSTS at proxy.
- **Admin auth:** single admin password compared constant-time; signed, HttpOnly,
  SameSite=Lax cookie (30 min idle expiry); rate-limited login (e.g. 5/min/IP);
  admin API CSRF-protected by custom header + SameSite; all mutations audit-logged.
- **Input handling:** Pydantic validation, length limits on nicknames (1–24 chars,
  stripped control characters), no HTML rendering of user content; React escaping.
- **Room codes:** 5 characters from an unambiguous alphabet (no 0/O/1/I/L), rejected
  when in use; join attempts rate-limited per IP. Tokens: 256-bit `secrets.token_urlsafe`.
  Tokens are never logged (log room code + seat, not token).
- **Privacy:** no accounts, no email, no location, no ad trackers. Server logs: request
  path/method/status, room code (not token), no IP retention beyond short-lived rate-limit
  counters. Nicknames and optional `player_ref` are the only player-linked data; game
  history can be pruned (e.g. 12 months) and raw attempts aggregated/pruned (e.g. keep
  attempts 180 days, aggregates forever). A "no statistics" mode is not needed because
  no personal identity is stored; documented in the privacy note.
- **Abuse:** per-IP limits on room creation and joins, max rooms/players per instance
  (configurable), message size limits, command rate limit per connection, room cleanup.
- **Backups:** `scripts/backup.py` uses SQLite's online backup API (`sqlite3.Connection
  .backup`) to `data/backups/slagersor-YYYYMMDD-HHMMSS.db` and keeps the last N; cron or
  compose sidecar; restore documented. Catalog exports (CSV/JSON) available from admin.
- **Logging/health:** structured logs (uvicorn access + app events), `/api/health`
  checks DB, optional Docker healthcheck. Metrics/APM not required for v1.
- **Dependencies:** pinned lock file (uv.lock or pip-tools), Dependabot/Renovate optional,
  `pip-audit`/`npm audit` in CI (non-blocking initially).

## 9. Testing strategy

**Backend unit (pytest)**

- Timeline: all boundary combinations (before, between, after, equal years, duplicates,
  empty/one-card line), `valid_gaps` and `valid_gap` agreement.
- Deck: filter predicates (scope/genre/year range/difficulty/playable), pool size
  requirement, seed uniqueness, no replacement, exhaustion, seeded determinism.
- Engine: full scripts for Classic (multiple players, wrong guesses, target reached,
  audio failure), Party each setup (simultaneous lock, timeout, early reveal, sudden
  death both branches, deck exhaustion, host pause/resume, disconnects, paper marks),
  duplicate action ids, late commands, illegal commands.
- Stats: formula boundary tests, aggregate upsert idempotency, timeout exclusion,
  paper opt-in, prune/rebuild.
- Collector: normalisation and matching with fixture JSON from Deezer / MusicBrainz /
  Wikidata (no live network in tests), year-resolution truth table (unverified,
  verified, corroborated, disputed, locked, rejected), idempotent re-import, no-token
  provider flow, rate-limiter behaviour, negative/ambiguous matches.
- Packs: pack build determinism, playable predicate in export, manifest/hash/size
  generation, index update, embedded audio hashing (`--with-audio` with fake clips),
  schema-version rejection.

**Rule parity**

- `shared/rule-vectors/*.json` (timeline cases, deck/filter scenarios, full Classic and
  Party turn scripts, tie-breaks, stats formula boundaries) are asserted by both pytest
  (Python engine) and Vitest (TS core). Divergence fails CI.

**Integration**

- FastAPI TestClient + WebSocket: create/join room, role-filtered snapshots (assert no
  secret fields exist before reveal), complete Classic and Party flows for all setups,
  reconnect snapshot, unauthorized token rejection, audio token expiry, admin login and
  edits.
- httpx MockTransport/respx for Deezer / MusicBrainz / Wikidata; SQLite in-memory or temp
  file with Alembic migrations applied in tests.
- Fake clock for deadlines (no real sleeps) and deterministic deck RNG.

**Frontend**

- Vitest + Testing Library: Timeline gap selection/confirmation, handoff clearing,
  reducer for events/snapshots, countdown formatting, AudioPlayer error paths,
  PaperRoster marks, TS core rule vectors, pack loading/validation, local stats merge.
- Playwright (backend profile): 3 contexts (host + 2 players) against a running backend
  with a seeded test DB and stubbed `/api/audio/*` (tiny silent MP3 fixture): complete a
  Party dedicated game including a timeout and a correct/wrong reveal; single-phone
  Classic flow; paper flow; reconnect on reload; PWA manifest + service worker
  registration smoke check.
- Playwright (static/offline profile): serve the static build under `/SlagerSor/`; install
  a tiny test pack from a local static server, go offline, complete a Classic game and a
  single-phone Party game, reload offline, update packs, assert zero `/api`/`/ws`
  requests. Visual screenshots optional, not gating.

**CI gates:** `ruff check`, `ruff format --check`, `mypy` (warn only initially),
`pytest`, `eslint`, `tsc --noEmit`, `vitest run`, `vite build` (both profiles; static with
a `/SlagerSor/` base), `playwright test` (headless Chromium; optionally WebKit job).

## 10. Deployment and local development

**Local development**

```
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn slagersor.server.main:app --reload --port 8000

cd frontend
npm install
npm run dev            # server profile, proxies /api, /ws, /audio to :8000
npm run build:static   # static profile, e.g. base=/SlagerSor/, catalog URL from env
```

Collector runs in the same backend venv (`slagersor-collect --help`). `data/` holds DB,
caches and locally built packs. Environment in `.env` (`SLAGERSOR_DATABASE_URL=
sqlite:///../data/slagersor.db`, etc.). Frontend profile config via build env
(`VITE_PROFILE=static|server`, `VITE_CATALOG_BASE_URL` for static packs).

**Production (single host)**

- Multi-stage Dockerfile:
  1. Node stage builds `frontend/dist`.
  2. Python stage installs backend (no dev deps), copies built frontend, entrypoint runs
     `alembic upgrade head` then `uvicorn --workers 1 --host 0.0.0.0 --port 8000`.
- Compose: `app` service with volume `./data:/data`, env file; optional `caddy` service
  for automatic HTTPS (or put behind an existing reverse proxy). Single worker enforced;
  `--proxy-headers` for correct client IPs.
- Healthcheck on `/api/health`; graceful shutdown finishes SQLite transactions.
- Deploy: pull/build image, restart; migrations run on start. No zero-downtime
  requirement (rooms are short-lived).
- Backups via cron `python scripts/backup.py`; audio cache disposable.

**Static / serverless profile (GitHub Pages)**

- Build `frontend` with `VITE_PROFILE=static` and the Pages base path; deploy the
  `dist/` artifact to GitHub Pages (Actions workflow). No backend, no secrets.
- Publish metadata packs (and audio packs only where rights allow) under the Pages site
  or a configured static URL; see [05-offline-packs.md](05-offline-packs.md) for format,
  publishing, limits and licensing. Both profiles can be offered from the same repo: the
  Pages site is the serverless game, the Docker image is the full server.

**Configuration (env names, indicative):**

- Collector: `SLAGERSOR_DATABASE_URL`, `SLAGERSOR_USER_AGENT` (MusicBrainz/Wikidata
  contact string; recommended), optional `SLAGERSOR_DEEZER_APP_ID` /
  `SLAGERSOR_DEEZER_ACCESS_TOKEN`.
- Server: `SLAGERSOR_DATABASE_URL`, `SLAGERSOR_SECRET_KEY`,
  `SLAGERSOR_ADMIN_PASSWORD`, `SLAGERSOR_BASE_URL`, `SLAGERSOR_DATA_DIR`,
  `SLAGERSOR_MAX_ROOMS`, `SLAGERSOR_AUDIO_CACHE_DAYS`, `SLAGERSOR_LOG_LEVEL`.
- Frontend build: `VITE_PROFILE` (`server` | `static`), `VITE_CATALOG_BASE_URL`
  (static packs index location for the static profile; optional in server profile for
  offline packs).

## 11. Delivery milestones

Each milestone ends with a demo and the listed acceptance checks. Detailed collection
acceptance is in doc 03; statistics acceptance in doc 04; offline pack acceptance in
doc 05.

**M0 – Documentation (done)** – concept, software plan, collection plan, statistics,
offline/static plan.

**M1 – Collection, verification, database and metadata pack export (next)**
- `backend/` skeleton with SQLAlchemy models + Alembic initial migration and SQLite DB.
- Collector: presets, Deezer discovery, MusicBrainz matching/verification, keyless
  Wikidata cross-check, legacy import, report, manual year override, rate limits/cache.
- `build-pack` metadata-only export with manifest/checksums and `index.json`.
- Seed run: initial catalog in `data/slagersor.db`; report of counts by scope/status/
  decade. Target: ≥ 100 playable Hungarian and ≥ 100 playable international songs
  spanning multiple decades and genres (initial vertical slice; expandable).
- Fixture-based tests for matching, resolution and pack export; README section for
  running the CLI.
- *Accept:* fresh DB can be built end-to-end from presets without any API token; report
  distinguishes verified/corroborated/disputed; disputed/unverified songs never appear
  playable; re-running is idempotent; exported pack validates against the doc 05 schema.

**M2 – Catalog service, admin and stats backend**
- `/api/meta`, deck query, stats helpers, audio proxy/cache.
- Admin login, song list/detail/edit/approve/reject, evidence display (MB + Wikidata +
  manual), stats dashboard, CSV export, audit log.
- *Accept:* admin can resolve a disputed song and see it become playable; playable count
  matches `meta`; stats recompute correctly.

**M3 – Single-phone Classic mode (playable PWA)**
- WS room protocol, Python engine for Classic, Home/Create/Join/Room UI, Timeline, audio
  player, reveal, scoreboard, results, PWA manifest/icons/service worker, deployable
  Docker image.
- Pure TS game core for Classic + shared rule vectors (needed by offline play).
- *Accept:* 2–4 players complete a full game to target on phones over HTTPS/Playwright
  (server profile); rules verified; pool-size block works; no secret in pre-reveal client
  state (automated assertion); TS core passes the same rule vectors.

**M4 – Single-phone Party mode**
- Pass-around placement loop, per-player timer, common seed, tie-break/sudden death,
  Party reveal; core parity for single-phone Party.
- *Accept:* full 3-player Party game single phone (server profile); pending choices
  hidden; sudden death tested; core vectors pass.

**M5 – Offline packs + static / GitHub Pages deployment**
- Pack manager UI (browse/install/update/delete, storage usage), IndexedDB/Cache Storage
  storage, checksum verification, blob audio playback, metadata-only remote audio fallback
  + device cache, optional embedded audio packs (`--with-audio`), local stats, static
  build + Pages workflow, demo metadata packs.
- Local `/play` controller for Classic and single-phone Party.
- *Accept:* phone installs PWA from GitHub Pages, downloads a pack, goes into airplane
  mode and finishes both single-phone modes; offline Playwright suite (doc 05 §11)
  passes; no `/api` or `/ws` calls in static mode; corrupt/unsupported packs rejected.

**M6 – Dedicated host + personal phones (backend)**
- Join by code/QR, lobby, synchronized round/timers/reveal, host screen, reconnect,
  host pause, audio.failed handling.
- *Accept:* Playwright 3 contexts finish a game with a timeout and a reconnect; all
  screens reveal simultaneously; personal phones silent.

**M7 – Host + paper / year cards**
- Paper setup (roster optional), host reveal flow, manual marking, seed year display,
  printable instructions/card sheet (basic), stats opt-in; works from server rooms and
  from an offline pack.
- *Accept:* host runs a paper game with roster and win condition; manual marks don't
  affect global stats unless enabled; offline paper host works with embedded audio.

**M8 – Hardening and release**
- Full test matrix, accessibility pass, multi-language string audit (hu/en complete,
  missing-key check), rate limiting, backups, privacy/legal notes, deployment docs, seed
  catalog expanded (target ≥ 300 HU + ≥ 300 international playable, subject to
  verification capacity), `1.0` tag.
- *Accept:* CI green; documented restore drill; a new operator can deploy the Docker
  profile and the GitHub Pages profile using only the README/docs.

**Later / backlog:** dedicated-device Classic, peer-to-peer dedicated Party without a
backend, printable year-card packs, optional anonymous offline stats sync, player
accounts/history, more modes/languages, PostgreSQL/Redis scaling.

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Wrong gameplay years (Deezer reissue dates) | Unfair game, lost trust | Never use Deezer dates alone; MB + linked Wikidata/manual evidence; `disputed` excluded; admin UI shows sources. |
| Preview URLs expire / region-blocked / removed | Song unplayable mid-game | Backend refreshes via Deezer track id and caches bytes; metadata packs rebuilt periodically; embedded private packs; skip/replace/abandon flow. |
| Deezer / MusicBrainz / Wikidata API changes or rate limits | Collection stalls | Thin provider modules, cached responses, polite rate limits/backoff, fixtures in tests, keyless manual evidence fallback. |
| Copyright / licensing of audio clips | Takedown / legal | Public packs metadata-only; no rehosted full tracks; `--with-audio` explicit rights confirmation; static profile licensing options in doc 05 §6; removal path (`active=false`, rebuild pack). |
| GitHub Pages limits / pack staleness / bandwidth | Broken remote previews, slow downloads | Metadata-only public packs; periodic CI rebuild; size/hashes checked; embedded audio only for private/rights-cleared packs; site can move (URL configurable). |
| Duplicated rules in Python and TS engines | Online and offline results drift | Single rule-vector suite executed by pytest and Vitest; shared stats formula test vectors; core kept framework-free. |
| Static pack corruption / storage quotas / eviction | Offline game fails | SHA-256 verification, atomic activation, previous pack kept, quota pre-check, `persist()`, clear error + re-download; Playwright offline tests. |
| iOS/Safari PWA quirks (audio autoplay, install, WS backgrounding, storage) | Broken play on iPhones | Gesture-first audio, blob playback for packs, reconnect+snapshot, WebKit Playwright job, avoid relying on persistent storage silently. |
| Phone browsers sleeping / users switching apps | Missed timers, disconnects | Server/local deadlines, reconnect or local persisted state, wake lock on host, generous timers, host pause. |
| In-memory room state lost on restart/deploy | Abandoned live games | Deploy outside play times, short games, persist finished games only; document limitation. |
| SQLite write contention | Sluggish reveals | WAL, short transactions, single process, batch stats in one transaction; PostgreSQL URL is the escape hatch. |
| Cheating / peeking in a social game | Perceived unfairness | Out of scope to prevent; paper/host rulings; no hidden-info leaks in protocol; offline packs are local data by nature. |
| Scope creep (many modes/devices/profiles) | Nothing ships | Milestone order: collector → Classic → Party → offline/static → dedicated → paper; non-goals enforced. |
| Difficulty metric noisy / context-dependent | Bad recommendations | Minimum sample size, smoothing, show sample count, tier filter optional; future Rasch model. |

## 13. Definition of done for v1

- A group can play Classic mode on one phone, Party mode on one phone, Party mode with a
  dedicated host and personal phones, and Party mode with pen/paper/year cards, both from
  the self-hosted PWA and (for single-phone/paper flows) from the static GitHub Pages
  profile with a downloaded pack in airplane mode.
- Only verified/corroborated songs with working previews are played; the collector needs
  no API token (MusicBrainz + Wikidata/manual review); admin can review, fix, approve and
  reject songs; all edits audited.
- Static packs have manifest checksums, atomic updates, offline audio (embedded packs) or
  cached remote audio (metadata packs), and local difficulty stats per doc 04/doc 05.
- Backend statistics compute easy/hard songs per doc 04 and are visible in admin.
- Automated tests cover timeline, engine flows, rule parity, stats, packs and all three
  Party setups; CI green; Docker Compose deployment with HTTPS/backups documented and a
  GitHub Pages workflow for the static profile.
- Multi-language UI with complete Hungarian and English locales and an extensible locale
  structure; mobile accessibility checks passed.
