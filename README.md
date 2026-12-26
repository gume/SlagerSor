# SlágerSor

**Working title.** SlágerSor ("hit line" in Hungarian) is a mobile-first party game about
music history. A short clip is played, and players have to place the song correctly in
their own timeline. It is a digital take on timeline card games, with more ways to play:

- **Classic mode (Klasszikus mód)** – turn-based duel; only the active player guesses.
- **Party mode** – the same song is played for everybody; all players place it on their
  own line at the same time.
- **Device setups** – one shared phone, a dedicated host device with personal phones, or
  a host device with pen-and-paper / year cards.
- **Static / serverless play** – single-phone modes can run from an installable PWA
  hosted on GitHub Pages, with a catalog pack downloaded to the phone. The optional
  self-hosted backend adds dedicated-device sync rooms, global statistics and the admin
  UI.

The game is a web app (installable PWA). Catalog maintenance and statistics are done in
a desktop browser against the (optional) backend.

## Status

| Phase | State |
| --- | --- |
| 0. Concept, rules, software plan, data plan | **Documented** (this repository's `docs/`) |
| 1. Song collection + verification + database + metadata pack export | Next |
| 2. Backend: catalog admin, deck selection, statistics | Planned |
| 3. Single-phone Classic mode (PWA) | Planned |
| 4. Single-phone Party mode | Planned |
| 5. Offline packs + static GitHub Pages deployment | Planned |
| 6. Dedicated host + personal phones (needs backend) | Planned |
| 7. Host + paper / year cards | Planned |
| 8. Hardening, deployment, release | Planned |

Nothing in `docs/` is implemented yet. The files at the repository root
(`deezer_play.py`, `build_hu_bank.py`, `hungarian_songs.{json,yaml}`, `songs/`) are
earlier prototypes and are kept as reference input for the collection phase.

## Documentation

Read in this order:

1. [**01 – Concept and game rules**](docs/01-concept.md) – modes, device setups, exact
   placement rules, year rule, options, edge cases.
2. [**02 – Software plan**](docs/02-software-plan.md) – architecture, stack, data model,
   API, real-time protocol, frontend, testing, deployment, milestones.
3. [**03 – Song collection and verification**](docs/03-song-collection.md) – Deezer
   discovery, MusicBrainz + Wikidata verification, statuses, CLI, maintenance, legal
   notes.
4. [**04 – Statistics and difficulty**](docs/04-statistics.md) – what is measured, how
   easy/hard songs are computed, privacy, local stats in offline mode, admin views.
5. [**05 – Offline packs and static deployment**](docs/05-offline-packs.md) – serverless
   single-phone play, catalog/audio pack format, GitHub Pages hosting, licensing of
   audio clips.

## Key decisions at a glance

| Topic | Decision |
| --- | --- |
| Mode names | **Classic mode / Klasszikus mód** and **Party mode / Party mód**. The format is the one often described as "Hitster-like"; the trademark is not used in the UI. |
| UI languages | Hungarian and English first; all strings externalised so more languages can be added. |
| Gameplay year | Original official release year of the **specific recording** behind the played preview. Reissues, remasters and compilations do not change it. |
| Year verification | MusicBrainz is the primary authority; Wikidata (linked by MBID, no token) and manual review provide corroboration. Deezer dates are never used alone. |
| Default win targets | Classic mode: 10 songs. Party mode: 7 songs. Both configurable. |
| Default minimum catalog status | `verified` (MusicBrainz strong match) or `corroborated` (MusicBrainz + agreeing second source / manual confirmation). |
| Catalog source of truth | SQLite database managed by Alembic migrations; collector CLI + admin UI. Static JSON packs are exported from it for offline/serverless play. |
| Backend | Python, FastAPI, SQLAlchemy, WebSocket; single process for live rooms. Optional in static deployment. |
| Frontend | React + TypeScript + Vite, installable PWA. A pure TS game core also powers offline single-phone play. |
| Offline / serverless | Catalog (and, where legally permitted, audio) packs downloadable from GitHub Pages / Releases; IndexedDB + Cache Storage; no backend needed for single-phone Classic/Party and paper-host play. Dedicated mode still needs the backend. |
| Statistics | Anonymous attempt events aggregated per song. In the static profile they stay local on the device; with the backend they are global. |

## Working name / trademark note

The owner's initial description called the first mode "Hitster mode". "Hitster" is a
trademark of its publisher and is not used in the game UI or marketing. The public name
is **Classic mode / Klasszikus mód**; the format is described simply as a timeline
placement game.
