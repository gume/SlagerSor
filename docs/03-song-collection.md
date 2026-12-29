# 03 – Song Collection and Verification

Status: implemented in v0.1 (milestone M1) for the catalog pipeline and CLI; the
collection console is specified in
[05-streaming-and-console.md](05-streaming-and-console.md). This document defines where
songs come from, how the gameplay year is verified, how the catalog database is
maintained, and what the collector CLI does. Rules that reference the year live in
[01-concept.md §4.2](01-concept.md#42-year-rule-what-year-is-shown-and-played).

**Confirmed decisions (2026-12):** no token-gated source is required for verification.
The optional Discogs token (and the planned LLM reviewer, doc 06 §7) only help to
identify songs and pick a clip; they never set the year. MusicBrainz is the primary authority; Wikidata (keyless) and manual
review with a cited source provide corroboration. The catalog database is SQLite.
**Previews are always streamed from Deezer at play time** — there are no offline packs,
embedded audio exports or local MP3 library.

**Chart and local-list imports (2026):** year-end radio charts (slagerlistak.hu),
Táncdalfesztivál finalists (Hungarian Wikipedia) and the repository's local lists
(Billboard, German, UK, Hungarian) are imported into separate SQLite catalogs. Multiple
databases can be switched from the console/CLI, and a shared **global song database**
(`data/global_songs.db`) deduplicates provider work so the same song is checked and
enriched only once across all catalogs.

## 1. Goals

1. Build a catalog of songs that are **playable** (30 s Deezer preview available),
   **tagged** (Hungarian/international, genres), and have a **verified gameplay year**.
2. Never trust a Deezer release date as the answer; use it only as a hint.
3. Make the catalog easy to maintain: one SQLite database, an idempotent CLI, and the
   embedded web collection console showing sources side by side and streaming previews.
4. Keep every decision auditable: evidence rows, statuses, notes, audit log, discovery
   run history.
5. Be a polite API citizen: rate limits, caching, retries, no scraping.
6. Serve the same catalog to the console now and to the planned game backend later.

Initial content target for M1: **≥ 100 playable Hungarian songs and ≥ 100 playable
international songs** across several decades and genres, then grow via presets and review
(towards ≥ 300 + ≥ 300 by v1).

## 2. Definitions

- **Candidate** – one Deezer track discovered through a preset/playlist/search, stored as
  `songs` (unverified) + `external_tracks` row. Its Deezer `release_date` is a hint.
- **Song** – one curated catalog entry for a **specific recording** (not a work, not an
  album). It may have several Deezer tracks (original album, compilation, remaster)
  attached; one is the preferred audio source.
- **Gameplay year** – see concept §4.2: earliest official public release of that
  recording, any market. Remasters/reissues/compilation dates are ignored.
- **Authoritative sources** – MusicBrainz (primary, recording identity + earliest
  official release) and a **keyless second source**: Wikidata items linked to the selected
  MusicBrainz recording/release-group, or a reviewer-confirmed source (Wikipedia article,
  label discography page, etc.) recorded manually with a URL. Deezer dates, legacy files
  and a bare Wikidata standalone match are hints, never automatic authority.
- **Verified / corroborated** – statuses defined in §5. Only these are playable.
- **Scope** – `hu` (Hungarian music scene) or `intl` (everything else). Curated; not
  inferred from language alone.

## 3. Sources and their roles

| Source | Auth | Role | Used for | Not used for |
| --- | --- | --- | --- | --- |
| **Deezer API** | None for public endpoints (app credentials optional) | Discovery + playback | Playlist/search/chart discovery, track metadata, album genres, 30 s preview, duration, BPM, Deezer track id | Trustworthy release year |
| **MusicBrainz API** | None; meaningful User-Agent required | Primary year authority | Recording identity, artist credit, earliest official release date of a recording, MBIDs | Audio, genre display (sparse/unreliable) |
| **Wikidata API / SPARQL** | None; User-Agent recommended | Keyless second source | Publication date (`P577`) of items linked by MusicBrainz recording ID (`P4404`) or release-group ID (`P436`) to the selected match | Standalone disambiguation or guessing |
| **Wikipedia / reviewer sources** | None; User-Agent recommended | Manual evidence | Reviewer opens the article/discography, confirms the year, cites the URL in a manual evidence row | Automatic scraping/parsing of infoboxes in v1 |
| **Manual admin/CLI** | Local | Final arbiter | Resolving disputes, fixing names/tags, approving/rejecting second-source corroboration, adding evidence URL | – |
| Legacy `hungarian_songs.json/yaml` | – | Import seed only | Deezer ids/titles/source playlist as unverified candidates | Year truth |

**Not used for years:** Discogs (optional token; identification only) and LLMs (planned
review, never authority). Other token-gated
or weak sources were evaluated and rejected for automatic verification — see §3.4.

### 3.1 Deezer endpoints used

Public Web API (`https://api.deezer.com`); no credentials required for basic search and
track lookup. Register app credentials for production if needed; keep them in env.

- Discovery: `/search?q=…&limit=…` (tracks), `/search/artist?q=…`, `/artist/{id}/top`,
  `/search/playlist?q=…`, `/playlist/{id}`, `/playlist/{id}/tracks?limit=…&index=…`.
  The collector implements track search, artist top tracks, playlist-name search and
  playlist ID/URL import.
- Track details: `/track/{id}` → `id`, `title`, `artist.name`, `album.{id,title}`,
  `duration` (seconds; full track), `bpm`, `release_date` (raw hint), `preview` (30 s MP3
  URL), `isrc` (if present; strongest MB identity alias).
- Politeness: the client uses a global per-provider rate limiter (default 0.15 s between
  Deezer calls, + retries/backoff) and never runs parallel bursts. Set a descriptive
  `User-Agent`.

### 3.2 MusicBrainz endpoints used

- Search recording:
  `GET /ws/2/recording?query=recording:"…" AND artist:"…"&fmt=json&limit=10`
  (URL-encode the Lucene query; do not blindly trust the Lucene `score`).
- Lookup selected recording:
  `GET /ws/2/recording/{mbid}?inc=releases+release-groups+artist-credits&fmt=json`.
- Politeness: **≤ 1 request/second** per IP on average (MusicBrainz throttles with 503
  above that), meaningful `User-Agent` such as
  `SlagerSor/0.1 ( contact-url-or-email )` from `SLAGERSOR_USER_AGENT`, exponential
  backoff on 503, no bursty cron at round hour boundaries. Responses cached on disk.
- Licence: MusicBrainz data is CC0 / public domain; attribution is good practice and
  included in the admin/About attribution.

### 3.3 Wikidata endpoints used

- SPARQL endpoint `https://query.wikidata.org/sparql?format=json&query=…` with
  `Accept: application/sparql-results+json` and a descriptive `User-Agent`. One batched
  query can check several selected MBIDs (`VALUES ?mbid { … }`); the collector defaults to
  one song per query for clarity and caches results.
- Query shape for the selected MusicBrainz match (record MBID `R`, release-group MBID `G`
  if known):

  ```sparql
  SELECT ?item ?itemLabel ?rec ?rg ?date WHERE {
    VALUES ?mbid { "R" "G" }
    { ?item wdt:P4404 ?mbid . BIND(?mbid AS ?rec) }
    UNION
    { ?item wdt:P436 ?mbid . BIND(?mbid AS ?rg) }
    OPTIONAL { ?item wdt:P577 ?date }
    SERVICE wikibase:label { bd:serviceParam wikibase:language "en,hu". }
  }
  ```

- Only items linked by those exact properties count; a search for "title + artist" on
  Wikidata is **not** used automatically (too ambiguous). `P577` publication date is
  reduced to its year. If several qualifying items yield different years (or one item
  gives several dates), treat as ambiguous → no positive cross-check (flag for review).
- Politeness: Wikidata/Wikimedia services expect low-volume, serial requests with a
  meaningful User-Agent; pace at ≥ 1.1 s between requests, cache, retry with backoff on
  429/503. Do not run heavy SPARQL in a tight loop. Data is CC0.
- Coverage is uneven, especially for older Hungarian releases. A missing item or missing
  `P577` simply means "no second source" — the song stays `verified`, not blocked.

### 3.4 Other sources evaluated (not used for automatic verification)

| Candidate | Why not used automatically |
| --- | --- |
| **Wikipedia (hu/en) API** | No key needed, but release dates live in free-text infoboxes/prose with inconsistent formats and errors. Useful for a **human reviewer** and as a cited manual evidence URL; v1 does not parse infoboxes. |
| **Apple Music / iTunes Search API** | No key needed, but `releaseDate` describes a particular store release/reissue and editions differ; not authoritative for the original year. Could be a discovery hint later. |
| **Spotify Web API** | Requires client credentials (token) and album `release_date` often reflects a reissue/compilation. Rejected. |
| **Last.fm / Genius / TheAudioDB** | API keys/tokens required, and/or dates are user-generated or missing. Rejected. |
| **Discogs** | Optional personal token; last-resort search hint / identification, **and** an optional cross-check of the MusicBrainz year (supported / disputed, never a year of its own). |
| **Deezer album date** | Same catalog family as the track hint; compilation/reissue dates. Hint only. |

If a new keyless structured source becomes available, it can be added as `other` evidence
without schema changes; status rules stay the same.

### 3.5 Setup: accounts, keys and contact strings

**No account, API key or token is needed for collection.** Only two environment
settings matter in practice:

```bash
# Recommended for MusicBrainz/Wikidata: a meaningful User-Agent with contact.
SLAGERSOR_USER_AGENT="SlagerSor/0.1 ( https://github.com/gume/SlagerSor )"
# Optional: catalog DB location (default below)
SLAGERSOR_DATABASE_URL="sqlite:////absolute/path/to/data/slagersor.db"
```

- MusicBrainz does not require registration; it requires a User-Agent that identifies the
  application and a way to contact the maintainer. The default built into `config.py`
  already identifies this repository or use an operator email
  (`SlagerSor/0.1 ( mailto:you@example.com )`). Without a contact string, requests may be
  throttled/blocked.
- Wikidata/Wikipedia need no key; use the same User-Agent.
- Deezer public endpoints need no key. `SLAGERSOR_DEEZER_APP_ID` /
  `SLAGERSOR_DEEZER_ACCESS_TOKEN` exist as reserved optional settings but are not
  required (and not sent by the current client).
- No API key, account or token needs to be registered to start the collector.

### 3.6 Chart, year-end and local-list sources

The timeline party catalog is fed by historical charts and lists as well as live
discovery. Chart data is stored in `chart_entries` (source, year, rank/placement,
optional weeks/peak/category/source URL/raw payload) and is **not** year evidence: an
imported song still needs MusicBrainz/Wikidata (or a manual lock) to become playable.
Every chart row flows through the same Deezer matching and enrichment pipeline, keeps
its rank when the source provides one, and creates an `unverified` placeholder song if
no Deezer match is found yet.

| Source key | Input / origin | Nominal years | Notes |
| --- | --- | --- | --- |
| `slagerlistak_radio` | `https://slagerlistak.hu` Rádiós Top 100 year-end tables | 2004–2026 | Scraped live; parser handles `td.no_sor`, `td.hetek_szama_sor`, `td.csucs_sor`, `td.lemez_sor2`. Only actually published years are imported; missing years are reported in CLI output, job results/logs, `/api/charts` and the console. |
| `tancdalfesztival` | Hungarian Wikipedia edition pages ("Döntő" finalist tables only) | 1965–2003 | Parses finalists/placed songs with performer, title and placement when present; skips `Elődöntő`/preliminary tables, references/templates, and `n.a.` titles. Pages with no finalist table (e.g. 1965, 1970, 1993 second edition) are reported as missing years. |
| `billboard_year_end` | `billboard_top20_1959_2026.json` (repository root) | 1959–2026 | Local JSON; ranks kept. Numeric artist names (e.g. `702`) are valid; duplicate `(year, rank)` rows merge to the first. |
| `de_year_end` | `de_top20_1960_2026.json` rows marked `de_year_end_old` | 1960–2026 | Local JSON. Real year-end positions keep their official rank. The old file's numeric-artist/album corruption is still detected and rejected. |
| `de_number_ones` | `de_top20_1960_2026.json` rows from the Wikipedia yearly "number-one hits" lists | 1960–2026 | Local JSON. Sorted by **weeks at number one**, so these rows are *not* year-end ranks: `rank` stays `NULL`, the list order is stored in `raw.list_position`, and the console shows them as "unranked". Rows with `de_year_end_old` in the same file keep their real year-end position. |
| `uk_year_end`, `uk_top10_ranked` | `uk_top20_1960_2026.json` | 1960–2026 | Local JSON split by row `source`. Titles are cleaned (`"`, `‡`, `♦`, `(#N)`, medley slashes); known album-chart blocks (1970/1971/2016 `uk_year_end`) are skipped and reported; malformed rows are dropped and reported. |
| `hungarian_song_list` | `hungarian.txt` (`year;artist;title`) | 1960–2026 | Local TXT; no ranks. Duplicate lines merge; conflicting years for the same normalized artist+title are kept as separate chart entries and listed in the report. |

**Using chart years for undated songs:** a song with no year but existing
`chart_entries` can take its chart year from the edit modal in one click
(`POST /api/songs/{id}/chart-year`). It is stored as a locked manual decision with the
chart source/placement in the evidence table and audit log; if several chart years
exist the modal offers one button per year. When a Discogs token is configured the
modal can cross-check the chart year with a Discogs release as a second source: an
agreeing release marks the song `corroborated`, a differing release year is recorded
as identification evidence and flagged without discarding the chart information.

**Coverage reporting:** `slagersor-collect charts scrape` (dry run), `charts import`,
`lists import`, the console import cards, and `GET /api/charts` all report which years
are present and which nominal years are missing. Scraping/importing only actually
available years is deliberate; missing years are not fabricated and need no manual
import step. Known limits at the time of writing: 1994–2003 MAHASZ yearly lists are not
published on slagerlistak.hu (Wayback coverage is partial), the 2026 radio chart is not
published yet, and some Wikipedia edition pages lack finalist tables. The DE file's
1960–1970 years are absent and 1971+ is rejected as corrupted; a reliable source can be
supplied later through the same loader.

**Placements are queryable:** `chart_entries.rank` only holds a real chart
position (Billboard, German year-end, UK year-end, slagerlistak); order-only lists
(`de_number_ones`, `uk_top10_ranked`) have `rank = NULL` and keep their place in
`raw.list_position`. The `GET /api/songs` endpoint can therefore filter the catalog by
chart scene: `chart_year=1975` (any chart entry in that year) and `chart_top=3|5|10|20|50`
(rank ≤ N; empty = all ranks). `chart_source`, `chart_category`,
`chart_rank`/`chart_rank_max` remain accepted for compatibility. Songs get
`charts[]`/`chart_best_rank` in the list response and
`chart_placements[]`/`chart_best` when `chart_year` is supplied. The console has a
**Chart rankings** filter row (chart year + top N) and a Chart column showing
"#3"-style badges (with the entry's chart date when known) for ranked placements and
"list order" badges for duration-only lists. Charts are now universal — one chart per
database, see `docs/08-admin-and-databases.md`.

**Idempotency and duplicate handling:** chart entry identity is
`(chart_source, external_key)`; rerunning updates rows in place. Songs are merged onto
an existing local `Song` when normalized artist+title match (or the matched Deezer track
already belongs to a local song); placeholder rows without tracks/entries are reused on
later imports, and `--retry-missing` retries Deezer matching for entries still lacking a
preview track. Conflicting years in a list keep separate chart entries rather than
overwriting each other.

## 4. Matching a Deezer track to an authoritative recording

Goal: decide which MusicBrainz recording corresponds to the Deezer track. Wrong matches
create wrong years, so the bar is high; when in doubt, leave `unverified`/`disputed` for a
human rather than guess.

### 4.1 Normalisation

- Unicode NFC for storage. For matching, fold to lowercase, strip diacritics, turn
  punctuation and `&`/`+` variants into spaces, collapse whitespace. Keep original display
  text untouched.
- Artist credits: use the primary artist for matching; split "A feat. B", "A & B",
  "A, B" into tokens. Deezer has one artist string; MB has `artist-credit[]`. "The"
  prefix is compared but does not decide a match on its own. Handle Hungarian accented
  names and swapped name order using token sets, not exact order (e.g. "Pál Szécsi" vs
  "Szécsi Pál" in the old prototype data is a known display-name issue; MB's canonical
  artist credit becomes the suggested display value).
- Titles: compare the base title tokens after removing **cosmetic annotations** such as
  `- Remastered 2011`, `(2011 Remaster)`, `- Single Version`, `(Album Version)`,
  `- Radio Edit` *only if* both sides describe the same version. Never silently drop
  meaningful version words.

### 4.2 Version tags

Extract version markers from both titles: `live`, `remix`, `acoustic`, `demo`,
`instrumental`, `karaoke`, `cover`, `extended`, `radio edit`, `single version`,
`mono`, `stereo`, `remaster`. Rules:

- `remaster` tags are ignored for recording identity (a remaster is the same recording
  for our purposes) and must never affect the year.
- If one side says `live`/`remix`/`acoustic`/`demo`/`instrumental`/`karaoke` and the
  other does not, reject the candidate. If both say it, they may match (their own year
  applies). Catalog policy prefers studio versions for gameplay, but a curated live
  recording is allowed if its year is verified.
- `radio edit`/`single version`/`extended`/`mono`/`stereo` are compatibility hints: a
  mismatch lowers confidence; it does not by itself reject a title-exact match unless
  duration also differs strongly.
- "Karaoke", "tribute", "made famous by", "in the style of" artists/recordings are
  rejected automatically.

### 4.3 Score and gates

For each MB search candidate compute:

- `title_sim` – token-set similarity (Jaccard) + sequence ratio on normalised base titles;
  1.0 for exact equality after cosmetic cleanup.
- `artist_sim` – best token-set similarity between the Deezer artist and the MB
  artist-credit primary artist (also accept any credited artist if the Deezer string
  includes "feat.").
- `duration_sim` – Deezer full-track `duration` vs MB recording `length` (ms):
  1.0 if |Δ| ≤ 3000 ms, linearly decaying to 0 at 15000 ms; neutral 0.5 if either is
  missing (lower confidence, never enough alone).
- `match_score = 0.5*title_sim + 0.3*artist_sim + 0.2*duration_sim`.

**Hard gates** (otherwise reject candidate): `title_sim ≥ 0.90`; `artist_sim ≥ 0.85`;
duration difference ≤ 10 000 ms when both present; version tags compatible.

**Selection:** the highest-scoring candidate above the gates. Enrichment looks up via
ISRC first when Deezer provides one; if no candidate passes the gates it falls back to
title/artist search (`recording:"…" AND artist:"…"`). If the top two candidates are
within 0.05 score and imply **different years**, it does not blindly pick one: it looks
up up to three near-tied compatible recordings (score within 0.05 of the top, same
normalised title and strong version tags, length within 5 s when known) and prefers the
earliest usable non-compilation release. If the contenders are still ambiguous, the
song is marked `disputed` with reason `ambiguous MusicBrainz match` and no recording id
is stored. MB Lucene score is ignored for selection. Lookup errors on the first
candidate propagate; failures on later near-tied candidates become warnings.

### 4.4 Choosing the authoritative date from MusicBrainz

From the selected recording lookup:

1. Collect all releases attached to the recording with a known date; discard releases
   whose `status` is `Bootleg` or `Promotion` (keep `Official` and missing status).
2. Map each to its release group. Discard groups whose secondary types are clearly
   non-original formats: `Live`, `Remix`, `DJ-mix`, `Mixtape/Street`, `Demo`, `Audiobook`,
   `Audio drama`, `Interview`, `Spokenword`, `Podcast`. Keep `Soundtrack` and
   `Compilation` (a song can genuinely debut on a soundtrack or a various-artists
   compilation).
3. For each remaining group/release, the candidate date is the release group
   `first-release-date` if present, else the release `date`. Pick the earliest year, then
   the most precise/earliest date; on the same year prefer a non-compilation release.
4. If the only evidence comes from a `Compilation` group, the release is accepted and
   flagged `compilation_only`; the evidence detail records `only compilation evidence`
   so a reviewer can inspect it. (Near-tied compatible candidates are also tried for an
   earlier non-compilation release — see §4.3.) If no usable date exists, treat as
   unresolved (`unverified`) and flag for manual review: the evidence row records
   `no-date` with the matched recording.
5. If the recording has no releases with dates, fall back to the recording entity's
   `first-release-date` (`date_source: recording first-release-date`). The evidence
   detail records the source used.
6. Store the chosen recording MBID, release-group id (if any), full/partial date,
   precision (`day`/`month`/`year`), match score and a detail string (release group,
   primary/secondary types, date source, match score, compilation flag) in
   `year_evidence` and on `songs`.

If no candidate passes the gates, or no usable release date exists, the song stays
`unverified` and the reason is stored (e.g. `no confident MB match`). It is not a
dispute; the report lists it separately.

### 4.5 Wikidata cross-check (keyless second source)

Run only after a MusicBrainz recording and its year are established.

1. Query Wikidata for items linked to the selected recording MBID (`P4404`) and the
   selected release-group MBID (`P436`) that was used for the date.
2. Consider only items with a `P577` publication date. Reduce date to year. Ignore
   unrelated items (no fuzzy title lookup).
3. Interpret:
   - **No linked item or no `P577`** → no Wikidata evidence (not an error). Status stays
     `verified` if MusicBrainz is strong.
   - **All qualifying Wikidata years equal the MB year** → add `wikidata` evidence (item
     QID, URL, proposed year/date, match note). With MB evidence this makes the song
     `corroborated`.
   - **A qualifying Wikidata year differs from the MB year, or qualifying items
     disagree** → add evidence rows with the differing years and mark `disputed` (reason
     `wikidata date mismatch`); a human reviews which semantics is right (e.g. recording
     first release vs release-group first release).
4. Store the chosen QID(s) on the song (`wikidata_qid`) when used. Cache the SPARQL
   response.

Wikidata is the only automatic second source. A reviewer may also add a second source
manually (Wikipedia URL, label discography, etc.) to promote a `verified` song to
`corroborated`.

## 5. Resolution, statuses and manual overrides

### 5.1 Truth table

| Evidence present | Resulting status | `year` |
| --- | --- | --- |
| Only Deezer/legacy hint, no confident MB match | `unverified` | hint year kept for display only |
| Strong MusicBrainz match with a usable original-release year | `verified` | MB year |
| MusicBrainz year + linked Wikidata item(s) with the **same** year | `corroborated` | that year |
| MusicBrainz year + linked Wikidata item(s) with a **different** year, or ambiguous match | `disputed` | keep MB year as provisional; not playable |
| Manual decision with evidence (`year_locked = true`) | `verified` (one source) or `corroborated` (reviewer confirmed a second source) as set | manual year; collector records new evidence and reports conflicts but never overwrites |
| No preview / karaoke / duplicate / policy | `rejected` | not playable |

- Only `musicbrainz` and `wikidata` (linked by MBID) evidence drives automatic status;
  `manual` evidence is authoritative only when a reviewer explicitly locks the year.
- `verified` is the default minimum for play; `corroborated` is a stronger badge
  (shown in admin and available as a stricter export filter).
- **Discogs cross-check (optional, on by default when `DISCOGS_PAT` is set):** after MusicBrainz
  selects the release, the chart title/artist is looked up on Discogs with the MB year as a
  hint. The chosen release's year (`released`/`year`, never the release *date* for old
  vinyl) either confirms the MB year (`discogs` evidence row → the song becomes
  `corroborated`) or differs from it (`discogs` row with the other year → `disputed`,
  “Discogs year mismatch”, needs a human). A Discogs release never sets a year alone, and
  it outvotes a lone Wikidata disagreement (MB + Discogs vs Wikidata → `corroborated`).
  Switch: `SLAGERSOR_DISCOGS_CROSSCHECK=0`, CLI `enrich --no-discogs`, API
  `POST /api/enrich {"discogs": false}`, console checkbox “Cross-check Discogs”.
- Re-running enrichment is idempotent: evidence rows are upserted by
  `(song_id, source, external_id)`; unchanged results do not duplicate rows; manual locks
  are never overwritten. A later run that finds new conflicting evidence for a locked song
  records it and flags it in `report --conflicts`, but the manual state stays.
- A verified/unlocked song that later gets conflicting Wikidata evidence on a re-run is
  downgraded to `disputed`; admin is prompted via the report/dashboard.
- A `disputed` song that later has its conflict removed (e.g. Wikidata item deleted or a
  manual decision) is recomputed by `verify`/`enrich`.

### 5.2 Manual resolution

Operator actions (CLI and the embedded collection console, see
[05-streaming-and-console.md](05-streaming-and-console.md)):

- Console: open a song, fill the **Manual year override** form (year, optional date,
  status, required note, optional source URL) and save. CLI:
  `set-year <song_id> <year> --status verified|corroborated|disputed --note "…"
  [--date YYYY[-MM[-DD]]] [--source-url …]`. Either sets year/date, writes a `manual`
  evidence row, sets `year_locked = true`, and logs an audit row with before/after. Use
  `corroborated` when a second source was checked and cite it in `--source-url`/`--note`.
- **Second source when Deezer is unavailable:** a song can be verified from any
  reviewer-cited source (Wikipedia article, Discogs entry, label discography, 45cat,
  a book or interview) even when neither Deezer nor MusicBrainz has it. In the console,
  the manual override form takes the **source name** (a picker with the common ones),
  the **evidence URL** (required when a name is given) and an optional “what does the
  source say” note; the API accepts `second_source`, `second_source_detail`,
  `source_url` and `note` (`PATCH /api/songs/{id}` with `year`, `year_status`,
  `year_locked: true`). The decision is stored as a `manual` evidence row plus a named
  `second:<source>` row with the URL, so the review is auditable; the manual lock stays
  the authority and the second source never re-resolves or unlocks it.
- Console metadata form / CLI `set-status <song_id> disputed|rejected|unverified|verified|corroborated --note …` for problems; rejecting also can be combined with
  `set-tags --inactive` / bulk deactivate.
- Manual approval should cite why (e.g. "hu.wikipedia article lists 1981 single; MB
  release group agrees" with URL added as evidence).
- Console **Unlock** / CLI `unlock <song_id>` clears `year_locked`; the next `enrich` or
  `verify` re-resolves from evidence. Unlocking also recomputes immediately.
- Changing metadata (title, artist, scope, genres, active, status note) does **not**
  lock the year or create manual evidence. Changing the year or date without explicitly
  locking still creates a manual evidence row and locks the year.

### 5.3 Scope, genres and display names

- **Scope:** supplied by the discovery preset (Hungarian presets → `hu`; international
  presets → `intl`). If a song is later discovered by another preset, scope is unchanged
  unless an admin edits it. "Hungarian" is about the act/scene; Hungarian-language songs
  by international acts are still `intl` unless curated otherwise.
- **Genres:** controlled vocabulary (see concept §7). Initial tags come from the preset's
  `default_genres` plus optional mapping of Deezer album `genres` names to slugs. Multi-
  label allowed; if nothing maps, `other`. Admin curates from the admin UI/CLI. Genres are
  curation metadata, not an exact science.
- **Display names:** prefer MusicBrainz canonical artist credit/title for display once
  verified (fixes inconsistencies like "Edda Mûvek" vs "Edda Művek"); keep Deezer raw
  values in `external_tracks`. Hungarian names use proper diacritics; admin can override.

### 5.4 Duplicates and variants

- Identity key for "is this the same song?" is the selected **MusicBrainz recording
  MBID** when known; before that, a normalised `(artist, title, duration±3 s)` match
  against existing candidates.
- If a newly discovered Deezer track resolves to an existing MB recording: attach it as
  another `external_tracks` row on the existing song (keep the best preview as preferred;
  prefer the studio/original album release, then first discovered), add the new source
  playlist to `discovered_via`, do not create a new song.
- Same title by different artists or different recordings (live, remix, re-recording) =
  different songs. Covers = own song with own year.
- Legacy import dedupes by Deezer id; candidate merging later follows the MB rule.
- **Chart/local-list imports and the global song database:** rows dedupe by normalized
  artist+title and reuse existing local songs (or chart placeholders). Providers are not
  queried again when the shared global DB already holds a checked/enriched record for
  the same normalized artist+title, Deezer id, ISRC or MusicBrainz recording id.
  `global_store.apply_record_to_song` copies the cached Deezer metadata, genres,
  recording id and automatic evidence into a second catalog without network calls.
  `global check` reports local duplicate groups and songs missing from the global index;
  `global sync` registers a database's existing songs (inferring "already checked" for
  songs with MB/Wikidata evidence, verified/corroborated/disputed status or a manual
  year lock, so raw placeholders stay unenriched).

## 6. Database and maintenance workflow

Schema is specified in [02-software-plan.md §5](02-software-plan.md#5-data-model). The
collection-specific parts:

```
presets.yaml ──discover──► Deezer API ──► songs(unverified) + external_tracks
                                              │
legacy JSON/YAML ──import-legacy──────────────┤
                                              ▼
                         enrich (MusicBrainz, then Wikidata cross-check)
                                              │ year_evidence rows
                                              ▼
                              verification resolution (status/year)
                                              │
                ┌─────────────────────────────┴────────────────────────────┐
                ▼                                                          ▼
     report / list (disputed, unverified)              collection console (/api/*) / CLI
                                                          │
                                                          ▼
                          catalog DB ──► console browsing, preview playback (Deezer),
                                         manual curation, CSV export
                                                          │
                                                          ▼ (planned)
                                         game deck/API + streaming audio proxy
```

- **Source of truth:** the SQLite DB (`data/slagersor.db` by default, via
  `SLAGERSOR_DATABASE_URL`), or the switched database selected in the console/CLI. No
  hand-edited JSON in production. `presets.yaml` is code-reviewed configuration in git.
  The console and CLI are the editing front ends; both write through
  `collector/service.py`.
- **Database switching:** databases can live at a SQLite path/URL or as registry names
  under `data/databases/<name>.db`. `data/active_database.json` persists the console
  selection; switching runs migrations + genre seeding and swaps the engine (the web API
  returns `409` while background jobs are active). CLI: `--database NAME|PATH|URL`,
  `db list`, `db use NAME`. The web database picker also accepts a new plain name and
  creates/migrates it.
- **Global song database:** `data/global_songs.db` is a shared SQLite index keyed by
  normalized title/artist plus Deezer id, ISRC and MusicBrainz recording id, storing
  cached Deezer metadata, cached raw JSON, genres, automatic evidence, enrichment time
  and per-database/chart-source presence. `enrich_song` consults/updates it;
  `--refresh` / `refresh=true` bypasses the cache. It is an operational cache/index, not
  a replacement for each catalog database.
- **Migrations:** Alembic. `slagersor-collect db upgrade` (or `alembic upgrade head`)
  creates/updates the schema and seeds the genre vocabulary; `slagersor-web` also runs
  migrations and the genre seed at startup. Collector and server import the same models.
- **Idempotency:** running any command twice does not duplicate songs/tracks/evidence
  (unique constraints + upserts). `discover` skips known Deezer ids
  (`--refresh` bypasses the HTTP cache); `enrich` skips locked songs and replaces only
  automatic evidence rows; automatic results never overwrite a manual lock.
- **Discovery history:** every `discover` call writes a `discovery_runs` row (mode,
  query, params, counts, message) shown in the console; every manual edit writes
  `admin_audit` rows shown in the song dialog.
- **Reset/rebuild:** `data/slagersor.db` can be rebuilt from legacy import + presets +
  providers (time-consuming, rate-limited); copying/backing up the SQLite file is the
  practical restore path.
- **Backups/exports:** `slagersor-collect export --format csv|json` writes a snapshot to
  stdout or `--out`; `GET /api/export.csv` downloads the catalog from the console.

## 7. Collector CLI

Console script `slagersor-collect` (Typer). Every command supports `--help`, uses
`SLAGERSOR_DATABASE_URL`, prints concise Rich output, and exits non-zero on failure.
`db` is a sub-app (`slagersor-collect db upgrade`). There is no `--dry-run` option.

| Command | Purpose / key options |
| --- | --- |
| `db upgrade` | Run Alembic migrations and seed the genre vocabulary. |
| `discover` | Search Deezer and add candidates. `--preset NAME` (repeatable; runs each preset's playlist queries as playlist-name searches) or inferred/manual modes: `--mode tracks|playlist|playlist_id|artist`, `--query`, `--artist`, `--track`, `--playlist NAME`, `--playlist-id ID-or-URL`; defaults to track search when mode is omitted (playlist/playlist_id/artist inferred from supplied fields). Options: `--scope hu|intl`, `--genres a,b`, `--limit N` (25; per playlist for playlist mode/presets), `--max-playlists N` (1), `--refresh`. |
| `enrich` | Resolve years. `--song-id ID` (repeatable), `--limit N`, `--status a,b` (default `unverified,disputed`), `--all` (every non-locked song), `--refresh`, `--no-wikidata`. Prioritises ISRC lookup then title/artist search; per-song errors are printed and the batch continues. |
| `verify` | Recompute year/status from existing evidence without network; skips locked songs. `--song-id` (repeatable), `--limit N`. |
| `check-audio` | Ranged GET each song's preferred preview URL; records `preview_ok`/`preview_checked_at`; `--song-id` (repeatable), `--limit N`. Never saves clips. |
| `import-legacy` | Import `hungarian_songs.json`/`.yaml` (path argument optional, defaults to repo file) as `unverified` candidates, idempotent by Deezer id; `--scope` (default `hu`), `--genres a,b`. |
| `report` | Counts by status, scope, playable, locked and missing preview (Rich table). |
| `list` | Song table: `--status`, `--scope`, `--q` (title/artist substring), `--limit` (30). |
| `show <song_id>` | Song detail: metadata, genres, external tracks, evidence rows. |
| `set-year <song_id> <year>` | Manual year override and lock: `--status verified|corroborated|disputed` (default verified), `--date YYYY[-MM[-DD]]`, required `--note`, optional `--source-url`. Writes manual evidence + audit. |
| `set-status <song_id> <status>` | Set status (e.g. `disputed`, `rejected`, `unverified`, `verified`, `corroborated`) with required `--note`; audit. |
| `set-tags <song_id>` | `--title`, `--artist`, `--scope`, `--genres a,b` (replaces), `--active/--inactive`, `--note`; audit; does not lock the year. |
| `unlock <song_id>` | Clear `year_locked` and re-resolve status/year from evidence; audit. |
| `export` | `--format csv|json`, `--out PATH` (default stdout): catalog snapshot for review/backup. |
| `db list` / `db use NAME` | List databases with counts and active marker; select the active database (migrates/seeds). `db upgrade` runs migrations + genre seed for `--database`. |
| `charts scrape` | Dry-run scrape selected chart sources/years and print coverage/missing years (no DB writes): `--source all|radio|tancdal|KEY` (comma-separated), `--years e.g. 2004-2025`, `--refresh`, `--json`. |
| `charts import` | Scrape and import chart rows through Deezer/catalog pipeline: same source/year options plus `--scope`, `--genres`, `--retry-missing/--no-retry-missing`, `--refresh`; reports missing years and warnings. |
| `lists files` | Show the recognised repository local list files (billboard, de, uk, hungarian), existence and size. |
| `lists import [FILES...]` | Import local JSON/TXT lists (keys, filenames or paths; default all existing) idempotently, merging duplicates, preserving ranks and reporting coverage/missing/skipped rows; options `--scope`, `--genres a,b`, `--enrich/--no-enrich`, `--retry-missing/--no-retry-missing`, `--refresh`. |
| `global stats` | Show global song DB path, song/enriched/Deezer counts, statuses, key counts, per-database/chart-source presence and recent checks. |
| `global sync` | Register every song of the current database in the global song DB (`--database` selects the catalog). |
| `global check` | Offline check of the current database against the global index: local songs/keys, matches, missing examples, local duplicate groups, chart entries/sources/statuses; optionally records the check summary. |

Every command accepts the global `--database NAME|PATH|URL` option (env
`SLAGERSOR_DATABASE`); chart/list/global/db commands also support `--database` on the
subcommand. `--database billboard`, for example, resolves to
`data/databases/billboard.db` and migrates/seeds it on first use.

Example session:

```bash
export SLAGERSOR_USER_AGENT="SlagerSor/0.1 ( https://github.com/gume/SlagerSor )"
slagersor-collect db upgrade
slagersor-collect import-legacy hungarian_songs.json
slagersor-collect discover --preset hu-60s-70s
slagersor-collect discover --preset intl-classics --limit 30
slagersor-collect enrich --limit 100        # repeat as needed; resumable
slagersor-collect check-audio --limit 100
slagersor-collect report
slagersor-collect list --status disputed
slagersor-collect show 42
slagersor-collect set-year 42 1979 --status corroborated \
  --note "hu.wikipedia lists 1979 single; release group agrees" \
  --source-url "https://hu.wikipedia.org/wiki/..."
slagersor-collect verify
slagersor-collect --database billboard lists import billboard --scope intl --enrich
slagersor-collect --database uk lists import uk --scope intl --enrich
slagersor-collect --database hungarian lists import hungarian --enrich
slagersor-collect --database billboard global check
slagersor-collect global stats
slagersor-web                               # http://127.0.0.1:8765
```

The console exposes the same catalog operations (plus background jobs) through HTTP; see
[05-streaming-and-console.md](05-streaming-and-console.md).

## 8. Presets and discovery strategy

`backend/slagersor/collector/presets.yaml` is reviewed configuration; presets are the
curated starting point for discovery. Shape:

```yaml
presets:
  hu-retro:
    scope: hu
    description: Hungarian retro hits, 1960s-1990s
    playlist_queries:
      - "magyar retro slágerek"
      - "magyar 80-as évek"
      - "magyar 90-es évek slágerek"
    playlist_ids: []            # optional curated playlist ids
    artist_ids: []              # optional seed artists for /artist/{id}/top
    default_genres: [pop, rock]
    max_playlists_per_query: 2
    max_tracks_per_playlist: 30
  intl-classics:
    scope: intl
    description: International classics across decades
    playlist_queries:
      - "80s greatest hits"
      - "90s greatest hits"
      - "classic rock hits"
    default_genres: [pop, rock]
```

- **Hungarian presets:** several thematic queries (retro, 60s–70s, 80s, 90s, 2000s,
  dance/pop, rock) and/or explicit curated playlist ids/artist ids. The old prototype
  queries are the starting point; the admin curates and extends.
- **International presets:** decade/theme queries (60s–2020s, rock, pop, disco/funk,
  hip-hop, etc.).
- Discovery is only the top of the funnel. Playlists contain wrong artists, live/karaoke
  versions, duplicates, songs without previews — enrichment, title gates and manual
  review filter them. Nothing enters the playable deck without verification.
- Discovery pipeline detail: for each playlist, take up to `max_tracks_per_playlist`
  tracks; for each unseen Deezer id fetch `/track/{id}` (gives full `release_date`,
  `preview`, duration, album id); skip and log tracks without preview/artist/title;
  optionally fetch album genres; create song + external track; default scope/genres from
  preset. Respect limits (`--limit`, `--max-tracks`).
- Known-data quality issue from the prototype: `hungarian_songs.json` contains wrong
  Deezer years (compilation dates, e.g. songs labelled 1994–1996 from "Best of" albums,
  an Edda track from a 1980s album labelled 1995) and a non-Hungarian track ("Kris Kross
  – Jump" in a Hungarian playlist). This is exactly why imported rows are `unverified`
  and why scope/genres are curated, not inherited from playlists.

## 9. Caching, rate limits, retries and idempotency

- **Cache directory:** `data/cache/{deezer,musicbrainz,wikidata}/…json` keyed by request
  (hash of method+URL+relevant params). TTLs: MusicBrainz/Wikidata long (30 days);
  Deezer search/playlist metadata medium (7 days); Deezer `/track/{id}` only 10 minutes,
  because the embedded preview URL is a signed link that expires after about an hour.
  `--refresh` bypasses. Cache files are not required in git; deleting them only costs
  requests. Preview links are never copied between databases through the global song
  cache; a player or `check-audio` fetches a fresh one when needed.
- **Rate limiting:** one global limiter per provider in the CLI process: Deezer 0.15 s
  between calls; MusicBrainz 1.1 s between calls (must stay under 1/s); Wikidata/Wikimedia
  ≥ 1.1 s between calls; slightly slower is fine. A single CLI run is sequential (no
  parallel provider calls). Separate provider calls inside one song (search + lookup)
  count separately.
- **Retries:** HTTP 429/500/502/503/504 and network timeouts are retried up to 7 times
  (`SLAGERSOR_HTTP_MAX_RETRIES`) with exponential backoff (`min(8.0, 1.2 * 2**attempt)` s);
  successful GET responses are cached, failures are never cached. On persistent
  MusicBrainz 503, pause and continue later (resumable command). Never hammer.
- **Timeouts:** 20 s total request timeout (`SLAGERSOR_REQUEST_TIMEOUT_S`).
- **Transactional writes:** one song per transaction for enrich; discover commits
  per discovery/track batch; a failure on one song never rolls back others. Re-running
  picks up remaining `unverified`.
- **Logging:** concise per-item lines (`[12/100] MB 1979 verified · Wikidata agrees →
  corroborated  Queen — Bohemian Rhapsody`) and a final summary; errors include
  provider/song id without secrets.

## 10. Audio preview handling (collection phase)

- Store `preview_url`, `preview_ok`, `preview_checked_at` on the preferred track.
- `check-audio` and console `POST /api/songs/{id}/check-audio` send a ranged GET
  (`Range: bytes=0-1023`) to the preview URL; they accept HTTP 200/206 with a non-empty
  body and an audio/MPEG content type, record `preview_ok`/`preview_checked_at`, and do
  **not** save clips to disk or into the catalog DB. The console reports size/content
  detail; failures mark `preview_ok=false`.
- Preview URLs are short-lived. `POST /api/songs/{id}/refresh-preview` and the console
  player bar re-fetch the Deezer track by its external track id with cache bypass and
  store the fresh URL; `enrich` does the same when the preferred URL is missing.
- The collection console streams the Deezer preview URL directly in the browser's
  `<audio>` element (persistent player bar, play/pause/seek, Deezer link). The planned
  game server proxies previews per round (doc 02 §6.5) so guessing clients never see the
  Deezer URL before reveal.
- Songs without a preview are reported and treated as not playable; the planned game
  deck excludes them. There are no downloadable packs or offline audio libraries.

## 11. Initial seeding and ongoing maintenance

1. **M1 seed:** run legacy import + discovery presets + enrichment; review the
   `report`: fix top disputed songs manually (with evidence), reject junk, check audio.
   Expand presets until the initial target of 100 + 100 playable is met, with a balanced
   spread (e.g. at least 5 decades, 5 genres).
2. **Routine growth:** add/modify presets, run `discover` then `enrich` in batches
   (e.g. ≤ 200 songs per run), review report, curate genres/names, re-check audio.
   The console exposes the same presets and operations as background jobs.
3. **Periodic health check (cron/manual):** `check-audio` on playable songs (previews
   disappear), `enrich --refresh` for old unverified songs, `report` for locked songs
   with conflicting evidence, DB backup.
4. **Preview refresh:** expired preview URLs are refreshed per song from its Deezer track
   id (console button/API or `enrich`); no audio files are stored in git or published as
   packs.
5. **Editorial balance:** admin stats (doc 04) show songs that are never playable due to
   missing evidence or are too easy/hard; admins adjust tags/difficulty filters.
6. **Deployment of catalog:** the production DB lives in the server's data volume;
   publish by migrating/backup or by running the collector against it (careful with
   concurrency: run collection when no game is writing, or copy the DB).

## 12. Legal and ethical notes

- **Deezer:** use the official Web API for discovery and preview URLs; do not scrape the
  website, do not bypass authentication/geo blocks, do not bulk-download full tracks, do
  not redistribute preview files as a separate music service. The 30 s preview is
  streamed to players as part of the game through the backend audio proxy using the
  official URL, cached only transiently for performance; never embedded in downloadable
  packs or committed to git. Review Deezer's Terms of Use and API Guidelines before
  public launch.
- **MusicBrainz:** follow the rate-limit/User-Agent rules above; attribution in the
  About/admin pages. Data CC0.
- **Wikidata:** CC0; polite SPARQL use, caching, User-Agent. **Wikipedia:** text is CC
  BY-SA; citing a URL as manual evidence and showing the URL/attribution is fine; do not
  copy article text into the catalog.
- **YouTube preview clips:** only for songs without any Deezer preview, only by a
  manual console action; the excerpt is stored in `data/clips/` (git-ignored) and
  never published as a pack. yt-dlp downloads may violate YouTube's terms and the
  clip is copyrighted audio: get a legal review before streaming clips to other
  people. Discogs (personal access token, optional) is used only to disambiguate a
  song for the search, never as year evidence.
- **Existing prototype MP3s:** `songs/*.mp3` and downloaded previews are legacy
  development artifacts, not part of the catalog pipeline. Do not commit new audio files
  to git; the production catalog references Deezer tracks, not local MP3s.
- **Trademarks:** the game modes are named Classic/Klasszikus and Party; no commercial
  timeline game's trademark is used in the UI or marketing (doc 01 §0/§13).
- **Personal data:** the catalog stores facts about recordings and public artist names;
  manual reviewer names can be generic roles ("admin"/"cli") rather than personal names.

## 13. Acceptance criteria for M1

- [x] `backend/` installs on Python 3.10+, `alembic upgrade head` creates the schema, and
      an empty DB is created at the configured SQLite path.
- [x] No API token or account is required: setting `SLAGERSOR_USER_AGENT` with a contact
      string is enough for MusicBrainz and Wikidata; the default identifies the repo.
- [x] `import-legacy` imports the existing Hungarian JSON/YAML as `unverified` candidates
      without trusting years, deduplicated by Deezer id.
- [x] `discover` runs curated presets (Hungarian and international) and manual searches
      (track/artist/playlist name/ID/URL), is rate-limited, idempotent, and logs skipped
      tracks and discovery runs.
- [x] `enrich` resolves a MusicBrainz recording/year with the matching rules in §4 and
      records the result as `verified`; with a linked Wikidata item it cross-checks `P577`
      against the MB year and marks `corroborated` on agreement or `disputed` on
      disagreement; missing Wikidata data does not block playability.
- [x] Status truth table is enforced: MB strong → `verified`; MB + agreeing Wikidata →
      `corroborated`; MB/Wikidata disagreement or ambiguous match → `disputed`; no
      confident match → `unverified`; manual lock is never overwritten.
- [x] `set-year` / console override writes manual evidence + audit, locks the song, and
      makes it playable when status is verified/corroborated.
- [x] `check-audio` / console check marks preview availability; `report` shows counts by
      status, scope, playable, locked and missing preview.
- [x] Collection console serves the catalog, streams Deezer previews, exposes manual
      override, unlock, metadata/genre edits, bulk operations, discovery/enrichment jobs,
      discovery-run history and CSV export.
- [x] Fixture tests cover normalisation, version tags, matching gates, MB
      earliest-date selection, Wikidata agreement/disagreement/absence, manual lock,
      legacy import idempotency, HTTP retries/cache/audio check, service/API/jobs,
      chart scrapers/parsers and local list loaders/sanitizers, database switching,
      chart import idempotency/placeholders/global cache, global song DB dedupe/cache
      reuse/check/sync, and local import API/jobs; they never touch the live network.
- [x] Chart/local-list pipeline: `slagerlistak` 2004+, Táncdalfesztivál finalists,
      Billboard/DE/UK/Hungarian local files import with ranks/coverage/missing-year and
      skipped-block/rejection reports; chart rows create/update `chart_entries`, feed
      Deezer preview matching and enrichment, dedupe across databases through the
      global song database, and keep placeholder rows retryable.
- [x] Local import + global DB console/API: database picker/switching, chart source
      coverage display, local list import card (files, scope, genres, enrich/retry/refresh),
      global DB stats/sync/check card, job kinds `charts_import`, `local_import`,
      `global_sync`, bilingual labels and tests.
- [ ] Seed run produces the initial target (≥ 100 HU + ≥ 100 international playable
      songs) or a documented report of why a preset yielded fewer, with every playable
      song's year backed by MusicBrainz evidence (Wikidata corroboration where available).
- [x] Documentation matches the implemented commands, API and env vars.

## 14. Open points to confirm before/while collecting

1. **MusicBrainz contact string:** the recommended `SLAGERSOR_USER_AGENT` uses the public
   repository URL or an operator email. Provide one if a public repo URL will not exist
   at collection time. (No account/token needed.)
2. **Genre taxonomy:** are the 11 slugs in concept §7 sufficient for the first catalog,
   or should Hungarian retro subgenres (e.g. "magyar retro", "mulatós") be added? The
   recommended start is the generic list plus curation.
3. **Initial seed emphasis:** which decades/artists should the first 100 + 100 cover?
   Default: 1960s–2020s, built from presets.
4. **Preview availability checks:** how often should `check-audio` be scheduled to catch
   removed/region-blocked Deezer previews? (Recommended: weekly cron + before big games.)
5. **Admin authentication:** single admin password before the console or game API is
   exposed beyond localhost (planned phase 2).
6. **Content licensing:** keep streaming previews only; no audio packs or embedding.
