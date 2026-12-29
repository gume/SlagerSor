# SlágerSor

**Working title.** SlágerSor ("hit line" in Hungarian) is a mobile-first party game about
music history. A short clip is played, and players have to place the song correctly in
their own timeline. It is a digital take on timeline card games, with more ways to play:

- **Classic mode (Klasszikus mód)** – turn-based duel; only the active player guesses.
- **Party mode** – the same song is played for everybody; all players place it on their
  own line at the same time.
- **Device setups** – one shared phone, a dedicated host device with personal phones, or
  a host device with pen-and-paper / year cards.

**Play is always online and audio is streamed from Deezer.** Every clip is the official
30-second Deezer preview fetched at play time. There are no offline packs, no airplane-mode
play, and no downloadable or embedded audio library. The collection console plays preview
URLs directly; the planned game server will proxy previews per round so guessing clients
never see the source before reveal.

**Catalog collection is keyless.** MusicBrainz is the primary year authority; Wikidata
(linked by MusicBrainz ID) and cited manual evidence provide corroboration. The optional
Discogs token is only a search helper for songs Deezer cannot find; it never sets a year.

## Status

| Phase | State |
| --- | --- |
| 0. Concept, rules, plans | **Documented** (`docs/`) |
| 1. Keyless collection pipeline + collection console | **Implemented** (v0.1: multi-database catalogs, chart placements, global song DB) |
| 2. Game API, admin auth, statistics, audio proxy | Planned |
| 3. Single-phone game (online web game) | **Playable playground** at `/play`: variants SlágerLánc and SlágerSor — see `docs/06-party-game.md` |
| 4. Single-phone Party mode (online web game) | Planned |
| 5. Dedicated host + personal phones | Planned |
| 6. Host + paper / year cards | Planned |
| 7. Hardening and release | Planned (deployment notes: `docs/07-deployment.md`; catalog databases: [gume/SlagerSor-data](https://github.com/gume/SlagerSor-data)) |

Implemented in v0.1:

- SQLAlchemy catalog models, Alembic migrations and SQLite storage (`data/slagersor.db`).
- Collector CLI (`slagersor-collect`): Deezer discovery (track search, artist top tracks,
  playlist name search, playlist ID/URL), curated presets, MusicBrainz + Wikidata
  enrichment, preview checks, manual curation, reports and exports.
- HTML collection console (`slagersor-web`, served from `backend/slagersor/web/`):
  catalog browser with filters/sort/pagination, stat cards, detail dialog with tracks,
  evidence and audit trail, Deezer preview playback, manual year lock/override, unlock,
  metadata and genre editing, one-click chart-year apply for undated songs (with
  optional Discogs cross-check), bulk actions, discovery and enrichment jobs, job
  progress and durable discovery-run history, CSV export, EN/HU toggle and light/dark
  theme. Persistent rotating logs live in `data/logs/`.
- Fixture-based test suite (no live network; 54 tests) covering matching, MusicBrainz
  release selection, HTTP retries/cache, service logic, API and background jobs.

The game itself (modes, rooms, scores, statistics) is not implemented yet. The files at
the repository root (`deezer_play.py`, `build_hu_bank.py`, `hungarian_songs.{json,yaml}`,
`songs/`) are earlier prototypes kept as reference input; their MP3s are not used by the
application.

## Quick start

Requires Python 3.10+ (Node is not needed; the console is plain HTML/CSS/JS).

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e "./backend[dev]"
cp .env.example .env                 # set SLAGERSOR_USER_AGENT; no API tokens required
slagersor-collect db upgrade         # Alembic migrations + seed genres
slagersor-web                        # http://127.0.0.1:8765
```

Typical collection session:

```bash
slagersor-collect import-legacy hungarian_songs.json      # unverified candidates only
slagersor-collect discover --preset hu-60s-70s --limit 25
slagersor-collect discover --query "Queen" --scope intl --genres rock --limit 10
slagersor-collect enrich --limit 50
slagersor-collect check-audio --limit 50
slagersor-collect report
slagersor-collect list --status disputed
```

The console is unauthenticated in v0.1 and binds to `127.0.0.1` by default. Run it on a
trusted machine / private network only until admin authentication lands in phase 2.

Run the tests:

```bash
.venv/bin/pytest backend/tests
node --check backend/slagersor/web/assets/app.js
```

## Documentation

Read in this order:

1. [**01 – Concept and game rules**](docs/01-concept.md) – modes, device setups, exact
   placement rules, year rule, options, edge cases.
2. [**02 – Software plan**](docs/02-software-plan.md) – architecture, stack, data model,
   current console API, planned game protocol, testing, deployment, milestones.
3. [**03 – Song collection and verification**](docs/03-song-collection.md) – Deezer
   discovery, MusicBrainz + Wikidata verification, statuses, CLI, workflow, legal notes.
4. [**04 – Statistics and difficulty**](docs/04-statistics.md) – what is measured, how
   easy/hard songs are computed, privacy, admin views, tests.
5. [**05 – Streaming previews and the collection console**](docs/05-streaming-and-console.md)
   – online-only preview streaming, the embedded HTML console, its API, jobs and curation
   workflow.
6. [**08 – Admin console and catalog databases**](docs/08-admin-and-databases.md) –
   database management (new/rename/export/import), the database format specification,
   one universal chart per database, the global song database clips, and the
   Deezer/MusicBrainz/Discogs missing-link sections.

## Key decisions at a glance

| Topic | Decision |
| --- | --- |
| Mode names | **Classic mode / Klasszikus mód** and **Party mode / Party mód**. The format is often described as "Hitster-like"; the trademark is not used in the UI. |
| UI languages | Hungarian and English first; UI strings externalised. The collection console has an EN/HU toggle persisted in `localStorage`. |
| Gameplay year | Original official release year of the **specific recording** behind the played preview. Reissues, remasters and compilations do not change it. |
| Year verification | MusicBrainz is the primary authority; Wikidata (linked by MBID, no token) and manual review provide corroboration. Deezer dates are never used alone. |
| Default win targets | Classic mode: 10 songs. Party mode: 7 songs. Both configurable. |
| Default minimum catalog status | `verified` (MusicBrainz strong match) or `corroborated` (MusicBrainz + agreeing second source / manual confirmation). |
| Catalog source of truth | SQLite database managed by Alembic migrations; collector CLI + embedded console. |
| Audio playback | 30-second Deezer previews streamed at play time. **No offline play, no downloadable or embedded audio packs, no locally cached audio library.** Preview URLs may expire and are refreshed from the Deezer track id. |
| Backend | Python, FastAPI, SQLAlchemy, SQLite; single process with an in-process background job queue. WebSocket live rooms are planned for the game. |
| Frontend | Mobile-first web app served by FastAPI as plain HTML/CSS/JS assets (`backend/slagersor/web/`). No React/Node build step, no service worker, no offline mode. Dark/light via `color-scheme`; EN/HU toggle persisted in `localStorage`. |
| Collection console | Embedded in the backend at `/`; browse, play previews, edit/lock years, run discovery/enrichment jobs, export CSV. Unauthenticated in v0.1 (localhost/trusted network); admin auth planned for phase 2. |
| Statistics | Anonymous attempt events aggregated per song on the server. There are no local/client-side statistics because there is no offline play. |
| API keys | None required. MusicBrainz/Wikidata use a meaningful `SLAGERSOR_USER_AGENT`; Deezer public endpoints work without credentials. Optional: `DISCOGS_PAT` (free Discogs token) only helps disambiguate songs for the search; no token is needed for years. Planned (concept, `docs/06-party-game.md` §7): an LLM reviewer with an operator-provided key/endpoint to confirm Discogs/YouTube identifications — it never sets years either. |

## Working name / trademark note

The owner's initial description called the first mode "Hitster mode". "Hitster" is a
trademark of its publisher and is not used in the game UI or marketing. The public name
is **Classic mode / Klasszikus mód**; the format is described simply as a timeline
placement game.
