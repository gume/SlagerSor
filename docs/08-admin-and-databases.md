# Admin console and catalog databases

The admin page (`/`) is a desktop/notebook tool. It is deliberately a *consumer* of
catalog databases: scraping, conversion and bulk import of charts happen outside it
(separate scripts/tools), and their output is a plain SQLite file in `data/databases/`.

## 1. Databases

The admin page (`/`) has a **Databases** panel (top bar) that lists every discovered
database with its file path and **Select / Rename / Export** buttons, plus a "new
database" form and import controls. The list is the chooser: there is no separate
database dropdown.

- **Rename:** `POST /api/databases/rename` moves the file (keeping it selected when it
  was active) and rewrites the global song database's source labels.
- **Delete:** `POST /api/databases/delete {name}` — the button is in the database row
  (not for the running/selected database, not for the scratch catalog, only inside
  `data/databases`). The file is **archived** into `data/deleted_databases/<stamp>-<name>.db`
  (WAL checkpointed first) rather than unlinked, so a mistaken click can be undone by
  importing it again. Deleting the selected database falls back to
  `SLAGERSOR_DATABASE_URL`. The console asks for the database name a second time.
- **When a selection takes effect:** selecting a database only changes which catalog
  the admin works on and persists the selection; the running engine moves on the next
  start (or when a new database is created and switched to directly).
- **Export / import:** `GET /api/databases/export?name=…` checkpoints the WAL and
  streams a self-contained (non-WAL) copy of the whole SQLite file;
  `POST /api/databases/import` takes the file as base64 (no multipart dependency),
  validates it (header, integrity check, required tables) and refuses a WAL-mode
  file whose `-wal` sidecar is missing (an uploaded file would look empty), migrates
  it and stores it under the requested name (optionally overwriting).
- **Scratch catalog:** when no database is configured (`SLAGERSOR_DATABASE_URL` unset
  and no selection), the app falls back to the git-ignored `data/slagersor.db`. That
  file is listed as **sandbox** and marked "scratch catalog — not chart data" in the
  Databases panel. A console selection whose file no longer exists is ignored (the
  configured database is used) instead of being migrated as a new empty catalog.
- **Duplicate entries:** the same database file is listed once, even when the data
  directory is the project's `data/` folder.
- **Format spec:** `GET /api/database-spec` returns the machine-readable description
  (documentation; not rendered on the admin page).

## 1.1 Scrape page (`/scrape`)

Deezer collection lives on its own page, linked from the top bar:

- the same Databases panel (the page that fills a catalog also chooses it),
- **Collect from Deezer**: track/artist/playlist search, playlist import, curated
  presets and the genre chips. Every import goes into the selected database; the page
  shows "Imports into: <database>".
- the background job panel with the live log (the console keeps a compact status line
  in its Background jobs card and links here).

The console (`/`) no longer contains the collection form.

## 1.2 Song table for batch review (CSV/JSON)

The Databases panel has a **Song table (batch review)** section:

- `GET /api/songs/table/export?format=csv|json` downloads one row per song:
  `id, artist, title, year, year_date, year_status, year_locked, scope, genres,
  chart, chart_placements, deezer_id, mb_recording_id, discogs_release_id,
  status_note, note`. `title`, `year`/`year_date` (the song's date) and the chart
  placements (`1982 1982-12-25:3` = year, chart date, rank) are the core columns;
  the rest is context. The JSON form adds the database chart metadata and a
  `format`/`hint` header.
- Edit the file anywhere, then `POST /api/songs/table/import {content, format,
  dry_run}` (or the "Import edited CSV/JSON…" button). Rows are matched by `id`
  first, then by normalized artist+title; unknown songs are reported, never
  created. Empty cells mean "no change"; **changed `artist`/`title` cells are
  written back** (a row found by id may be renamed in the file); `genres` accept
  `;` or `,`; the `note` column documents the review in the audit/evidence.
- A changed `year`, `year_date` or `year_status` is stored as a **locked manual
  decision** (with the note as the citing evidence), so a later automatic
  verification does not undo the reviewed value. "Only check" (dry run) shows
  what would change without saving.

## 2. One chart per database

Each database names at most one chart in the `database_meta` table (id = 1):

| column | meaning |
| --- | --- |
| `chart_name` | display name, e.g. "Billboard Year-End Hot 100" |
| `chart_source` | short key/slug (auto-slugged from the name when omitted) |
| `source_url` | where the chart data comes from |
| `chart_date` | chart edition/publication date (`YYYY`, `YYYY-MM`, `YYYY-MM-DD`) |
| `rank_type` | `ranked`, `duration_order` or `unranked` |
| `notes` | free text |

Chart *entries* keep their own `chart_year`, `chart_date` (new column) and `rank`.
They are independent of `songs.year` (the song's appearance year): a song can appear
in several chart years and at several ranks.

The metadata is managed by the external chart tooling / `PUT /api/databases/chart`
(and shown in the database list); the admin page itself only *uses* it — it no longer
has a chart editor, and no chart-name filter: the database *is* the chart.

Catalog chart filters: `chart_year=1975` and `chart_top=3|5|10|20|50` (rank ≤ N; an
absent/empty value means all ranks). `chart_source`/`chart_category` and
`chart_rank`/`chart_rank_max` remain accepted for compatibility and for scripts.

The game setup labels each database with its chart (`overview.chart`) and pre-selects
that chart's source when the database is enabled.

The full machine-readable format specification stays in
[`GET /api/database-spec`](../backend/slagersor/database_spec.py); it is documentation,
not an admin page section.

## 3. Global song database

`GET /api/global` (shared SQLite cache in `data/global_songs.db`) keeps:

- the Deezer track and its date hint, MusicBrainz/Wikidata evidence, genres;
- **every** chart placement of the song (`charts_json`) — so one global song can carry
  the charts of several databases;
- recorded audio clips (`clips_json`) — the panel lists the songs that have a **local
  audio clip** (with the clip title) in addition to the global song table.

## 4. Missing links per source

Deezer, MusicBrainz and Discogs are now treated the same way, each with its own section
and scan/repair endpoints:

| source | linked when | repair |
| --- | --- | --- |
| Deezer | a Deezer track exists (preview or local clip) | fallback Deezer searches, attaches the track |
| MusicBrainz | `mb_recording_id` or a MusicBrainz evidence row | fallback search, stores the recording + release year as evidence |
| Discogs | `discogs_release_id` or a Discogs identification row | release lookup (needs `DISCOGS_PAT`) |

- `GET /api/links/{provider}?database=…` — totals, missing rows, songs with only a
  local clip, songs without a year. It only reads the catalog (a few ms); the
  console shows the fresh counts in a toast. For Deezer it also says how many
  missing songs were already searched without a hit (`already_checked`) and how
  many can still be retried.
- `POST /api/links/{provider}/repair` — with `limit` runs synchronously; without it
  queues the `source_check` background job (it appears under Background jobs with
  its progress; workers only write the selected database). "Repair now" reports
  how many songs were tried; when nothing is left to retry it says so.
- The song dialog's Deezer section offers **Search Deezer** for songs without a
  track: "identify first" (Discogs/LLM spelling, then the fallback Deezer searches)
  or "Deezer only"; the job runs for that one song and the dialog awaits it.
- Searches use ordered fallback spellings: full credit → cleaned credit → punctuation
  removed (`,` `.` `:` `;` …) → fully normalised → accents folded → loose
  title+artist → title first → title only, then Discogs-suggested spellings when a
  token is configured. MusicBrainz enrichment uses the same variants.
- MusicBrainz is still the first year authority; a Discogs release is stored as
  `kind="identification"` and never sets a year on its own.
- Songs already searched without a Deezer hit in a given database are skipped on later
  runs (`already_checked`), so repeated repairs do not hammer the API.

## 4.0 Audio clips: id-based files and re-download

- Clip files live under `data/clips/<song id>.m4a`. The id is the **song row id**
  (a database identity, not a position), so renaming or moving a catalog keeps the
  files; older `data/clips/<database>/<song id>.m4a` copies are still read and are
  removed once the id-based file exists.
- The clip row (`song_clips`) stores what was chosen and how it was cut:
  `video_id` (YouTube), `video_title`, `start_s` (offset), `length_s` (default 30 s)
  and the resulting `path`. When the year identification finds no start time, a
  **random offset that keeps the full 30 s inside the video** is used (later steps
  can check the excerpt for voice/chorus).
- **Re-download missing clips** (Global song database card, or
  `POST /api/clips/redownload {only_missing_clips}`): a `clip_redownload` job picks
  every clip row with a stored video id, downloads that video again (no YouTube
  search) and cuts the stored offset. `GET /api/clips/redownload/scan` lists the
  songs whose file is missing. A failed clip keeps its video id/offset, so the song
  dialog offers "Re-download this clip".

## 4.3 Button tooltips

Every control of the console and the scrape page has a one-sentence description:
resting the pointer on a button for ~0.45 s (or tabbing to it) shows it in a small
bubble; it disappears on leaving, clicking, scrolling or `Esc`. Static controls
declare their text with `data-tip-i18n="<key>"` (translated from the page's i18n);
buttons the script renders (song dialog, job rows) use the same attribute; the
fixed table in `assets/fetch-helpers.js` (`tipText`) covers ids that carry no
attribute. Text is short and says what the button *does*, e.g. "Look up this
song's Discogs release (identification only)".

## 4.2 Background jobs: status, priority, pause, parallelism

- **Status:** every job shows its phase (`done/total`), the last step message and
  "last activity x ago" (a heartbeat keeps that timestamp fresh during long
  provider calls). The scrape page's Background jobs card lists the jobs with
  **Pause / Resume / Cancel / Priority** buttons on each row.
- **Priority:** a queued job can be sent to the front (`POST
  /api/jobs/{id}/control {action: "prioritize"}`); the dialog's "Repair now"
  runs this way automatically for the song opened in the dialog.
- **Pause / resume / cancel:** pausing stops a running job at its next step and
  releases the worker; "Resume" puts it back at the front of its priority class.
  Cancel works for queued and running jobs.
- **Parallelism:** provider-bound jobs (discovery, repairs, enrichment, preview
  checks) run in up to *N* workers (default 3, set with the "Parallel jobs"
  selector on the scrape page → `POST /api/jobs/settings`). Catalog-wide jobs
  (chart/list import, global sync) run exclusively: they wait until the parallel
  jobs finish and nothing starts meanwhile.
- **Rate limits stay global:** each provider gets one process-wide limiter
  (Deezer, MusicBrainz 1 req/s, Wikidata, Discogs, chart scraping), so parallel
  jobs never exceed the provider's accepted request rate.

## 4.1 Song dialog: per-source sections

The song editor shows the link sources one after another, each with its own
section. The **Repair now** buttons call `POST /api/links/{provider}/repair`
with `limit=1`, i.e. they repair the next song missing that link; the dialog
then reloads and shows the result for the opened song:

- Deezer preview and tracks (play/refresh/check, ISRC),
- **MusicBrainz** — the matched recording id, its year evidence, the linked
  Wikidata item and the ISRC; "Re-fetch from MusicBrainz" queues a `refresh`
  enrichment for this song,
- **Discogs** — release links found as identification/cross-check evidence;
  "Re-fetch from Discogs" queues the same enrichment with Discogs on,
- Recorded audio clip, then **External source** (formerly "second source"):
  any outside reference that can corroborate the year, stored as auditable
  evidence.

"Second source" is called **External source / Külső forrás** from now on.

## 5. Catalog filters

- **Preview:** any, has preview (Deezer or local), Deezer preview, local preview (audio
  clip), no preview.
- **Locked:** as before. **Sort:** as before.
- **Link:** songs linked to Deezer / MusicBrainz / Discogs, and `missing_year=true`
  for undated songs.
- Removed: Playable and Active/archived filters (no visible explanation; "archive" was
  only the song dialog's active flag), chart-name filters and the chart-source grouping.
