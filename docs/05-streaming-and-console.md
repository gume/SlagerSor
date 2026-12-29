# 05 – Streaming Previews and the Collection Console

Status: implemented in v0.1 (milestone M1) for streaming previews in the collection
console; the server-side round audio proxy is planned for M2. This document specifies
how previews are streamed, the embedded HTML collection console, its HTTP API and
background jobs, and the curation workflow. Related: rules in
[01-concept.md](01-concept.md) (§6.4, §10), architecture in
[02-software-plan.md](02-software-plan.md) (§6.3, §6.5, §7.1), catalog/verification in
[03-song-collection.md](03-song-collection.md), statistics in
[04-statistics.md](04-statistics.md).

## 1. Goals and non-goals

**Goals**

1. Browse the complete live catalog in a desktop-friendly single-page console served by
   the same FastAPI backend as the planned game, with no Node/React build step.
2. Show every song's status, evidence, audit trail, external Deezer tracks and preview
   state side by side; allow manual year override/unlock, metadata and genre edits, bulk
   operations, discovery/enrichment jobs, discovery-run history, CSV export and presets.
3. Stream the official 30-second Deezer preview at play time in the browser; refresh
   expired preview URLs from the Deezer track id and check preview availability with a
   ranged GET.
4. Keep all mutations audited in `admin_audit` and all discovery calls in
   `discovery_runs`.
5. Import year-end charts, Táncdalfesztivál finalists and repository local lists with
   rank/placement and missing-year coverage reporting; switch between catalog databases
   from the top bar; show and operate the shared global song database (stats, sync,
   local duplicate/coverage check).
6. Support Hungarian and English UI, light/dark themes, keyboard/mobile accessibility.

**Non-goals**

- Offline play, airplane mode, downloadable catalog/audio packs, embedded audio, locally
  cached audio libraries, service workers, PWA install, or client-side statistics. None
  of these exist; do not reintroduce them.
- Bundling or redistributing MP3 files. Only short lived preview URLs are stored.
- Full-featured production admin auth in v0.1 (see §8); password login/session/CSRF are
  planned for M2.
- Game UI screens: the single-phone party game lives at `/play` (documented in
  [06-party-game.md](06-party-game.md)); the console occupies `/`.

## 2. Streaming architecture

### 2.1 Collection console (implemented)

- `GET /api/songs` and `GET /api/songs/{id}` return the preferred `external_tracks` row's
  `preview_url`, `preview_ok`, `deezer_id` and `deezer_url`.
- The browser uses one persistent `<audio preload="none">` player bar. Clicking Play on a
  row or in the detail dialog sets the source to the Deezer preview URL and calls
  `play()` inside the user gesture; playback streams directly from Deezer's preview CDN.
- Preview URLs are signed Deezer CDN links that expire (~1 hour), so stored links go
  stale quickly. When `<audio>` reports an error, the player automatically calls
  `POST /api/songs/{id}/refresh-preview` once and retries the refreshed URL; the
  "preview link expired" toast only appears if the renewed URL also fails.
- Controls: play/pause, seek bar, elapsed/total time, Deezer track link, refresh preview
  and close. A new play replaces the current clip; autoplay rejection or playback errors
  surface a toast and leave the player ready to retry.
- `POST /api/songs/{id}/refresh-preview` calls Deezer `/track/{external_id}` with a
  forced cache bypass (and an uncached refetch when the payload carries no `preview`),
  stores the fresh `preview_url`, clears `preview_ok` / `preview_checked_at` and returns
  `{song_id, preview_url}`. Provider failure returns 502; missing song 404; missing
  Deezer track 400. Track lookups use a short (10 min) HTTP cache because the preview
  URL inside a cached payload expires.
- `check_audio` does a ranged GET (`Range: bytes=0-1023`) against the preferred preview
  URL, accepts HTTP 200/206 with a non-empty body and an audio/MPEG content type, records
  `preview_ok` and `preview_checked_at`, and never writes clip bytes to disk. A missing
  stored URL is fetched from Deezer first; a failed check fetches the track again and
  retries the renewed URL before reporting failure (so the stored state matches the
  playable link).
- `enrich` refreshes a missing preview URL when resolving a song.
- The shared global song database never hands out a cached `preview_url` (chart
  imports from the cache, and songs copied from it, store the Deezer track id but no
  link); playback and `check-audio` fetch a fresh signed URL on demand.

### 2.2 Game round proxy (planned, M2)

- The room reserves an opaque, round-scoped audio token for the audio device and maps it
  to the song's preferred Deezer track.
- `GET /api/audio/{token}` resolves the track, refreshes the URL via Deezer `/track/{id}`
  if missing/expired, fetches bytes with httpx (audio/mpeg, ≤ 2 MB), caches transiently in
  `data/audio-cache/{deezer_id}.mp3` with a short TTL, and streams with Range support.
- Tokens are invalidated at reveal/abort/finish. Audio bytes are never committed or
  published as packs; the cache is transient runtime storage, not an offline library.
- Guessing clients never receive the Deezer URL, track id or song metadata before reveal.
- On upstream failure return 502; the audio client emits `audio.failed` and the replace /
  abandon flow in [01-concept.md §10](01-concept.md#10-edge-cases-and-decisions) applies.

### 2.3 Preview states in the UI

- **Missing** (`has_preview=false`): no URL; row shows missing; player disabled.
- **Unchecked** (`preview_ok=null`): URL exists, playable; badge neutral.
- **OK** (`preview_ok=true`): last ranged check succeeded.
- **Failed** (`preview_ok=false`): last check failed; still clickable to try, or refresh.

## 3. Console layout and behavior

Assets: `backend/slagersor/web/index.html`, `assets/styles.css`, `assets/app.js` served
by FastAPI (`/` and `/assets/*`, plus 204 `/favicon.ico`). No bundler or framework.

- **Top bar:** brand/tagline, **database selector** (`GET /api/databases`,
  `POST /api/databases/select`; lists registered databases with song/chart counts and
  accepts a new plain name to create/migrate; disabled/blocked with a message while jobs
  run, and clearing catalog selection/global check state after a switch), EN/HU toggle
  persisted in `localStorage` (`slagersor.lang`), CSV export link `/api/export.csv`,
  refresh-all button and a **▶ Play** link to the single-phone game (`/play`).
- **Stat cards:** total, per status, playable, locked, missing preview, inactive and per
  scope counts; clicking a card applies the matching catalog filter.
- **Collect from Deezer:** curated preset buttons (background `preset` jobs) and a
  discovery form: search type (track search / artist top tracks / playlist name /
  playlist ID or URL), mode-specific inputs, scope, limit, playlists-to-import, genres
  for new songs, cache-bypass checkbox, submit and clear. Submits `POST /api/discover`.
- **Verify years:** status checkboxes, scope, limit, Wikidata and Discogs cross-check
  toggles; buttons enqueue an `enrich` job and run the synchronous `POST /api/verify`
  recompute. The song dialog shows each source (MusicBrainz / Wikidata / Discogs) as an
  evidence row.
- **Background jobs:** active job panel with status badge, progress bar, message,
  expandable log; job history list; polled via `GET /api/jobs` every 1.3 s while a job is
  active. Jobs are FIFO on one worker (see §5).
- **Recent search runs:** durable `discovery_runs` history with parameters/counts and a
  "run again" action that prefills the discovery form.
- **Year-end charts card:** source checkboxes (`slagerlistak_radio`,
  `tancdalfesztival`), year range, scope, default genre, cache-bypass and retry-missing
  options, "Scrape & import charts" (`POST /api/charts/import`, `charts_import` job);
  renders `GET /api/charts` source coverage (present/missing years, entry counts, kind)
  and recent chart entries (year, source, rank/placement, title, artist, link).
- **Local chart lists card:** file list from `GET /api/lists` (checkbox per file;
  missing files shown disabled/marked missing), optional scope override, default genre,
  enrich / retry-missing / refresh options, "Import local lists"
  (`POST /api/lists/import`, `local_import` job); summary display area for results and
  rejected/missing/skipped reports.
- **Global song database card:** "Sync current database" (`POST /api/global/sync`,
  `global_sync` job) and "Check current database" (`POST /api/global/check`); shows
  stats from `GET /api/global` (total/enriched/with-Deezer, status/key summaries,
  per-database/chart-source presence) and the latest check result (local songs, matches,
  duplicate groups, missing examples).
- **Missing-link cards (Deezer, MusicBrainz, Discogs):** three separate sections show
  `GET /api/links/{provider}` totals and the first missing rows; "Repair now" runs
  `POST /api/links/{provider}/repair` synchronously for up to N songs and "Repair all in
  background" queues a `source_check` job. Searches use the fallback spellings of doc 08
  §4. The old `POST /api/game/deezer-gaps/scan|repair` endpoints still work for scripts.
- **Scrape page (`/scrape`):** the "Collect from Deezer" form, curated presets and the
  database chooser moved here (doc 08 §1.1); the console keeps a compact job status.
- **Databases panel and one chart per database:** new/rename/export/import of SQLite
  files, the database format specification and the chart metadata editor — see
  [doc 08](08-admin-and-databases.md).
- **Song dialog – preview clip section:** for songs without a Deezer preview the
  dialog offers "Identify (Discogs → YouTube → LLM)", "Find video"
  (`POST /api/songs/{id}/clip/search`, scored YouTube
  candidates), "Download preview clip" (`POST /api/songs/{id}/clip`, downloads and cuts
  a ~30 s excerpt into `data/clips/`), an audition link, the YouTube link and "Delete
  clip". A ready clip makes the song playable (doc 06 §6).
- **Song catalog:** debounced search (`q`), filters for status, scope, genre, preview,
  playable, active, locked and sort, per-page selector, reset; row selection with
  select-page/select-all; bulk bar (set scope, add/remove genres, activate/deactivate,
  enrich selected, check previews, clear); rows with play/edit; pagination; empty state.
- **Chart rankings filter row:** chart/list (any, all scraped charts, all local lists, or
  one source such as Billboard), chart year (any year covered by the imported charts; the
  field tooltip lists the available years) and top placement (Top 5/10/20/50). Together
  they give party-game scenes such as "Billboard 1975 top 5". The Chart column shows the
  song's placement badges for the selected chart year (ranked charts show "#3"; lists
  ordered by weeks at #1 or list order show "list order 4" because they are not
  year-end ranks).
- **Detail dialog:** external links (Deezer, MusicBrainz recording, Wikidata), play /
  refresh-preview / check-preview buttons and state, metadata form (title, artist,
  scope, genres, active), manual override form (year, date, status, required note,
  optional source URL, optional **second source** name (Wikipedia, Discogs, label
  discography, 45cat…), its URL and a “what does the source say” note, save; unlock
  button when locked), external tracks table,
  evidence rows and audit history (newest first, up to 40, with before/after summaries).
- **Player bar:** persistent bottom `<audio>` streaming UI described in §2.1.
- **i18n & theming:** complete EN/HU dictionary in `app.js` via `data-i18n` and
  `t(key, vars)`; bilingual status/scope/genre/preset labels from `/api/meta`; dark/light
  follows the OS through `color-scheme: light dark` and CSS custom properties.
- **Accessibility:** skip link, semantic landmarks, labelled controls, `aria-live` for
  jobs/toasts, dialog focus management (Escape/backdrop close, focus restore), visible
  focus rings, reduced-motion support and ≥ 44 px primary touch targets.

The UI escapes all server strings with `esc()` before HTML insertion.

## 4. REST API (implemented, prefix `/api`)

No authentication in v0.1; errors use `{ "detail": ... }`. Status codes: 400 business
validation, 404 missing song/job/preset, 422 Pydantic validation, 502 Deezer provider
failure on `refresh-preview`.

| Method | Path | Purpose / notes |
| --- | --- | --- |
| GET | `/health` | `{status, db}` liveness plus `SELECT 1` DB check (`degraded` if failed). |
| GET | `/meta` | App/version, bilingual scopes, statuses, genres, presets (description, scope, genres, playlist queries), action labels and settings (`user_agent`, not secret). |
| GET | `/stats` | `catalog_counts` plus `missing_preview` and `inactive` counts. |
| GET | `/songs` | Paginated catalog: `q`, comma-separated `status`, `scope`, `genre`, `preview=yes\|no`, `playable=yes\|no`, `active=true\|false`, `locked=true\|false`, `sort` (`id_asc` default, `id_desc`, `year_asc`, `year_desc`, `chart_year_asc`, `chart_year_desc`, `artist_asc`, `title_asc`, `updated_desc`, `status_asc`), `page` ≥ 1, `per_page` 1–100 (page clamped to range). Chart filters: `chart_year` 1850–2100 (any chart entry that year), `chart_rank`/`chart_rank_max` 1–500 (default `chart_rank_max=5`; 400 when max < min), `chart_source` (one source key, or `local`/`scraped` for the groups), `chart_category=local\|scraped`. Each item carries `charts[]` (`source`, `year`, `rank`, `list_position`) and `chart_best_rank`; with `chart_year` it also carries `chart_placements[]` and `chart_best` (with `duration_order`, `list_position`, `rank_note`). Returns `{items, total, page, per_page, pages}`. |
| GET | `/songs/{id}` | Full detail: base fields plus `tracks[]`, `clips[]` (preview clips), `evidence[]`, `audits[]` (latest 40). List/detail items also carry `clip` (status, video URL, audition URL) and `has_preview` is true for a ready clip. 404 unknown. |
| PATCH | `/songs/{id}` | Partial edit via `SongPatch`: `title`, `artist`, `scope`, `genres` (replace), `genres_add`, `genres_remove`, `active`, `status_note`, `year` 1000–2100, `year_date` `YYYY[-MM[-DD]]`, `year_status`, `year_locked`, `source_url`, `note`. Metadata-only edits do not lock the year; changing year/date or explicitly passing year status/lock/source/note writes manual evidence and locks per service rules. Audit-logged; returns detail. |
| POST | `/songs/{id}/unlock` | Clear `year_locked`, re-resolve year/status from remaining evidence, audit; returns detail. |
| POST | `/songs/{id}/refresh-preview` | Re-fetch preferred Deezer track with a forced cache bypass (fresh signed preview URL); returns `{song_id, preview_url}`. |
| POST | `/songs/{id}/check-audio` | Synchronous ranged preview check; `{song_id, ok, detail}`. |
| POST | `/songs/bulk` | `{song_ids: [≥1], patch: SongPatch, note?}`; reuses `update_song` per id, skips unknown ids; returns `{updated, count}`. |
| POST | `/discover` | Enqueue `discover` job. Body: `mode` (`tracks` default, `playlist`, `playlist_id`, `artist`), `query`, `artist`, `track`, `playlist`, `playlist_id`, `scope`, `genres[]`, `limit` 1–100, `max_playlists` 1–5, `refresh`. Mode inputs validated (400). |
| POST | `/presets/run` | Enqueue `preset` job: `{preset, refresh?, limit? (1–100)}`; 404 unknown preset. |
| POST | `/enrich` | Enqueue `enrich` job: `{song_ids?, statuses?, scope?, limit? (1–500), refresh?, wikidata? (true), discogs? (true)}`; 400 invalid status value. |
| POST | `/check-audio` | Enqueue `check_audio` job: `{song_ids?, limit? (1–500, default 50), only_missing?}`. |
| POST | `/verify` | Recompute status/year from stored evidence for all or `{song_ids}`; skips locked songs; returns `{checked, changed}`. |
| GET | `/clips/tools` | Availability of `ffmpeg`, `ffprobe` and `yt-dlp`. |
| POST | `/songs/{id}/clip/search` | YouTube candidates for the song (score, channel, duration, URL). 502 when the search fails. |
| POST | `/songs/{id}/clip` | `{video_url?, start_s?, instrumental?}`: download, analyse and cut the ~30 s clip (synchronous, ~30 s); stores a `song_clips` row; 502 with a readable error. |
| GET | `/clips/{id}` | The stored clip as `audio/mp4` (whole file for no/`bytes=0-` range, 206 for real sub-ranges; `?download=1` adds an attachment name); 404 when there is none. |
| DELETE | `/songs/{id}/clip` | Remove the clip row and file. |
| POST | `/game/deezer-gaps/scan` | Count songs of a catalog without a Deezer track (`{database?}` defaults to the active one). |
| POST | `/game/deezer-gaps/repair` | Retry the staged Deezer search; `{database?, limit?}` — with `limit` synchronous, otherwise a `deezer_gaps` job. The party game's own endpoints are listed in [06-party-game.md §4](06-party-game.md#4-http-api-prefix-apigame). |
| GET | `/jobs` | `{items: [...]}` in-memory jobs, newest first. |
| GET | `/jobs/{id}` | One job with progress/log/result/error; 404 unknown. |
| GET | `/runs` | Recent `discovery_runs` (`limit` 1–100, default 20), newest first, with params and counts. |
| GET | `/databases` | Active database plus known databases (default, registry under `data/databases/`, active selection): name/url/path/exists/size/song/chart counts/directory. |
| POST | `/databases/select` | `{database}` known name or plain new name (letters/digits/`._-`, no paths or `.db` suffix). Returns `409` while jobs are active, `400` invalid, `500` migration/switch failure; on success runs migrations + genre seed, swaps engine, persists `data/active_database.json`, returns the databases payload. |
| GET | `/charts` | `limit` 1–500 (default 50). Returns total chart entries, `sources[]` for every scraped + local source (`source`, bilingual labels, `kind` `scraped|local`, `nominal {start,end}`, `present_years`, `missing_years`, `year_counts`, `entry_count`) and recent entries (`chart_source`, `chart_year`, `rank`, `placement_label`, `category`, weeks/peak, raw/source URL, song title/artist). |
| POST | `/charts/import` | Enqueue `charts_import` job: `{sources? (default all CHART_SOURCES; aliases radio/slagerlistak/tancdal/wikipedia), years? (list 1965–2026; default all), scope hu|intl (default hu), genres[] (default pop), refresh?, retry_missing? (true)}`; 400 unknown source/empty/invalid years. |
| GET | `/lists` | Recognised local list files (`key`, `filename`, `kind`, bilingual labels, default scope, path/exists/size). |
| POST | `/lists/import` | Enqueue `local_import` job: `{files? (keys or filenames; default all existing), scope? (default per list), genres[] (default pop), refresh?, retry_missing? (true), enrich? (true)}`; 400 unknown/missing file or none found. |
| GET | `/global` | Global song DB stats: path, total/enriched/with-Deezer songs, status/key counts, per-database+chart-source presence, recent checks. |
| POST | `/global/sync` | Enqueue `global_sync` job for the current database label: register all local songs in the global DB (inferring checked for already-enriched songs). |
| POST | `/global/check` | Synchronous offline check of current database vs global DB; returns local songs/keys, matched/missing examples, global-enriched matches, local duplicate groups, chart entries/sources/statuses and records a `global_checks` row. |
| GET | `/export.csv` | Attachment `slagersor-catalog-YYYYMMDD.csv`; columns `id,title,artist,year,year_status,year_locked,scope,genres,active,deezer_id,album,preview_url,status_note,mb_recording_id,wikidata_qid`. |

## 5. Background jobs

`slagersor.server.jobs.JobManager` is an in-process FIFO queue with one daemon worker
thread and up to 50 recent jobs in memory (`id`, `kind`, `params`, `status` queued →
running → done | error, `created_at`/`started_at`/`finished_at`, `done`, `total`,
`message`, `log` capped at 500 lines, `result`, `error`). One worker keeps provider rate
limits serialized across jobs. Restart clears jobs/logs; catalog, `admin_audit` and
`discovery_runs` persist.

| Kind | Trigger | Behavior | Result |
| --- | --- | --- | --- |
| `discover` | `POST /api/discover` | One `service.discover` call (tracks/artist/playlist/playlist_id); persists a `discovery_runs` row. | `run_id`, counts, `new_song_ids`, message. |
| `preset` | `POST /api/presets/run` | Loads preset from `presets.yaml`; runs `service.discover(mode="playlist")` for each `playlist_queries` entry with preset scope/genres/limits; each query writes its own run. | `preset`, `added`, `runs[]`, message. |
| `enrich` | `POST /api/enrich` | Selects explicit ids or unlocked songs filtered by statuses/scope up to `limit`; calls `service.enrich_song` per song (MusicBrainz + optional Wikidata). Locked songs report `year_locked` skip. | `processed`, `summary` by status/skip, `errors`, message. |
| `check_audio` | `POST /api/check-audio` | Explicit ids or first songs (optionally `only_missing`), ranged GET each preferred preview URL, update preview state. | `checked`, `ok`, `failed[]`, message. |
| `source_check` | `POST /api/links/{provider}/repair` without `limit`, or with `song_ids` | Runs `link_sources.repair` for Deezer, MusicBrainz or Discogs across the selected database (rate limited); only ever writes that database. | `provider`, `attempted`, `linked[]`, `failed[]`, message. |
| `charts_import` (CLI tooling) | `POST /api/charts/import` | Scrapes selected chart sources/years with `charts.scrape_charts`, logs coverage/missing years, imports rows via `chart_import.import_chart_rows` (Deezer match + local dedupe + global cache + placeholders) and optionally retries missing matches. | `coverage`, `import` summary, message including missing years. |
| `local_import` | `POST /api/lists/import` | Resolves selected repository local list files, calls `local_lists.import_local_lists` (loaders/sanitizers/reports, chart import, optional enrichment of newly imported unverified/disputed songs in imported sources), logs per-file coverage/errors/warnings. | `files[]` reports+import summaries, `import` aggregate, `enrich` summary, message. |
| `deezer_gaps` | `POST /api/game/deezer-gaps/repair` | Re-runs the staged Deezer search for catalog songs that have no Deezer track (skipping ones already tried), writes found tracks into the active catalog and warms the shared global index. | `database`, `missing`, `already_checked`, `attempted`, `repaired[]`, `failed[]`, message. |
| `global_sync` | `POST /api/global/sync` | Calls `global_store.record_many_songs` for all songs of the current database, preserving previously enriched cache entries. | `recorded`, `failed`, `database`, `total`, message. |

## 6. Curated presets

`backend/slagersor/collector/presets.yaml` (6 presets, each `max_playlists_per_query: 1`,
`max_tracks_per_playlist: 25`):

| Preset | Scope | Playlist-name queries | Genres |
| --- | --- | --- | --- |
| `hu-retro` | hu | "magyar retro slágerek", "magyar 80-as évek", "magyar 90-es évek slágerek" | pop, rock |
| `hu-60s-70s` | hu | "magyar 70-es évek", "magyar 60-as évek" | pop, rock, folk-world |
| `hu-80s` | hu | "magyar 80-as évek", "80-as évek magyar" | pop, rock |
| `hu-90s-00s` | hu | "magyar 90-es évek slágerek", "magyar 2000-es évek" | pop, dance-electronic, rock |
| `intl-classics` | intl | "80s greatest hits", "classic rock hits", "70s greatest hits" | pop, rock |
| `intl-90s-00s` | intl | "90s greatest hits", "2000s greatest hits" | pop, rock, rnb-soul |

Presets are code-reviewed configuration in git; edit them to tune discovery. The CLI
accepts repeatable `--preset`; the console lists them from `/api/meta`.

## 7. Curation workflow

1. **Seed:** copy `.env.example` to `.env` (User-Agent + optional DB URL), run
   `slagersor-collect db upgrade`, `import-legacy`, then presets via CLI or console
   preset buttons. No API token is required.
2. **Search / import:** use track search (query, artist, track title), artist top
   tracks, playlist name or playlist ID/URL; choose scope, genres, limit, playlists to
   import and optional cache bypass. Track the job panel or recent runs. For historical
   catalogs, pick/create a database in the top bar, then use the year-end charts card
   (source-checked scrape with year range, scope/genre, retry-missing; missing years
   reported) or the local chart lists card (import repository Billboard/DE/UK/Hungarian
   files idempotently with ranks, dedupe and optional enrichment). Use the global song
   database card to sync/check the current database and reuse cached enrichment.
3. **Enrich:** run `enrich` for `unverified`/`disputed` songs (MusicBrainz rate limit
   ~1 req/s; runs in background). Review `disputed` songs, check evidence side by side.
4. **Check previews:** use `check_audio` on all/selected songs or per-song buttons;
   refresh expired preview URLs from the console player bar.
5. **Curate:** edit metadata/genres/scope/active in detail or bulk; resolve years with a
   required note and optional source URL (writes manual evidence + audit + lock); unlock
   clears the lock and re-resolves from evidence. Editing metadata never locks the year.
6. **Report/export:** `slagersor-collect report`, `list --status disputed`, `show <id>`,
   `export --format csv|json`, or console CSV export.

CLI quick reference (full flag details via `--help`; see
[03-song-collection.md §6](03-song-collection.md#6-collector-cli)):

```bash
slagersor-collect discover --preset hu-60s-70s --limit 25
slagersor-collect discover --mode playlist_id --playlist-id "https://www.deezer.com/playlist/123"
slagersor-collect enrich --limit 50 --status unverified,disputed
slagersor-collect check-audio --limit 50
slagersor-collect list --status disputed --limit 10
slagersor-collect set-year 42 1979 --status corroborated --note "source agrees" --source-url "https://…"
slagersor-collect unlock 42
slagersor-collect --database billboard lists import billboard --scope intl --genres pop,rock --enrich
slagersor-collect --database hungarian lists import hungarian --enrich
slagersor-collect charts scrape --source radio --years 2004-2026
slagersor-collect charts import --source radio --years 2004-2026 --scope hu
slagersor-collect --database billboard global check
slagersor-collect global stats
slagersor-web   # http://127.0.0.1:8765
```

## 8. Security, privacy and limits

- **Exposure:** the console is unauthenticated in v0.1 and binds to `127.0.0.1:8765` by
  default. Run only on a trusted machine/private network. M2 adds admin password login,
  signed HttpOnly SameSite cookies, CSRF protection, login rate limiting and auth on all
  console/admin routes before public exposure.
- **Input validation:** Pydantic bounds/types on all requests; service validation for
  dates (regex `^\d{4}(-\d{2}(-\d{2})?)?$`, year 1000–2100), status/scope enums and
  non-empty values; UI HTML-escapes every server-provided string.
- **Secrets:** none required. `.env` is gitignored; `.env.example` documents names only.
  `SLAGERSOR_USER_AGENT` identifies the app to MusicBrainz/Wikidata/preview CDN.
- **Provider etiquette:** per-provider rate limits (Deezer 0.15 s, MusicBrainz 1.1 s,
  Wikidata 1.1 s), exponential backoff retries (7), disk cache under
  `data/cache/<provider>/`, no scraping, no token-gated sources. The UI never calls
  providers directly; FastAPI does.
- **Preview flow:** the console receives Deezer preview URLs (tokens may expire) and
  streams directly in `<audio>`; refreshing re-queries Deezer by track id. No audio is
  persisted by the console. The planned game proxy hides URLs before reveal and keeps at
  most a transient runtime cache.
- **Privacy:** no accounts, analytics or trackers; no client-side statistics. Audit actors
  are generic (`cli`, `web`, `collector`); optional notes may contain operator text.
- **Abuse/scale:** single uvicorn worker and single job worker; long-running jobs and
  large batches are bounded by request limits. Sync endpoints stay short; everything
  network-heavy runs as a job. Restarting mid-job may leave a `discovery_runs` row
  marked running until inspected; re-running is idempotent.

## 9. Testing

- `pytest backend/tests` → 115 fixture-based tests, no live network:
  - normalization/matching, MusicBrainz earliest-release selection (including
    malformed placeholder date handling), HTTP retries/cache/audio check;
  - service (ingest, discovery modes, enrichment with ISRC/title fallback, Wikidata
    agree/mismatch/absent, near-tied releases, locks/override/unlock, metadata edits,
    bulk updates, preview refresh/check, CSV, genre seed);
  - party game (catalog pool merge/filters, chain flow with the moving reference,
    sort variant dealing, reveal details, preview tokens/clips, Deezer gap repair),
    preview clips (tool detection, video scoring, ffmpeg excerpt + API);
  - API/TestClient (health/meta/stats, filters/sort/pagination, detail, PATCH errors,
    bulk, verify, runs, discover validation, background jobs with monkeypatched
    collector, sync preview endpoints, static assets/favicon);
  - chart scrapers and Wikipedia/radio parsers (fixtures), chart import idempotency/
    placeholder retry/local dedupe/global cache, chart placement storage (year-end
    ranks vs duration-only list order), `/api/songs` chart-scene filters (year/top N/
    source/category), database switching, local list loaders/sanitizers/reports
    (including the German number-one/duration file), global song DB cache reuse/check/
    sync inference, local import + global API endpoints/jobs, console markup/JS wiring
    and the chart rankings filter row.
- `node --check backend/slagersor/web/assets/app.js` validates console syntax.
- Existing test warnings are deprecation notices from opentelemetry logs and Starlette
  TestClient/httpx, not failures.

## 10. Open points / next steps

1. **M2 auth:** admin login/session/CSRF protects the console before any public or LAN
   exposure; decide whether console stays at `/` or moves to `/console`/`/admin` once game
   screens arrive.
2. **Game audio proxy:** implement opaque round tokens, transient `data/audio-cache/`
   TTL and Range streaming per §2.2, with tests asserting no secrets/URLs in pre-reveal
   snapshots.
3. **Seed content:** reach ≥ 100 playable HU + ≥ 100 playable international songs via
   presets + enrichment + manual review (ongoing operational work).
4. **Preview validation cadence:** schedule `check_audio` (e.g. weekly) and refresh
   expired URLs.
5. **Browser smoke automation:** optional Playwright tests against a seeded test DB with
   stubbed audio for console playback/edit flows (no live network).
