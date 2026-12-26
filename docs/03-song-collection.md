# 03 – Song Collection and Verification

Status: plan for milestone M1. This document defines where songs come from, how the
gameplay year is verified, how the catalog database is maintained, and what the collector
CLI must do. Rules that reference the year live in
[01-concept.md §4.2](01-concept.md#42-year-rule-what-year-is-shown-and-played). Static
pack export is specified in [05-offline-packs.md](05-offline-packs.md).

**Confirmed decisions (2026-12):** no Discogs API token will be used and no token-gated
source is required. MusicBrainz is the primary authority; Wikidata (keyless) and manual
review with a cited source provide corroboration. The catalog database is SQLite. The
collector also exports metadata-only static packs for offline/serverless play.

## 1. Goals

1. Build a catalog of songs that are **playable** (30 s Deezer preview available),
   **tagged** (Hungarian/international, genres), and have a **verified gameplay year**.
2. Never trust a Deezer release date as the answer; use it only as a hint.
3. Make the catalog easy to maintain: one SQLite database, an idempotent CLI, and (from
   M2) a desktop admin UI showing sources side by side.
4. Keep every decision auditable: evidence rows, statuses, notes, audit log.
5. Be a polite API citizen: rate limits, caching, retries, no scraping.
6. Export a deterministic **metadata pack** from the catalog for the static profile.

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

**Not used:** Discogs (search requires a token; excluded by decision). Other token-gated
or weak sources were evaluated and rejected for automatic verification — see §3.4.

### 3.1 Deezer endpoints used

Public Web API (`https://api.deezer.com`); no credentials required for basic search and
track lookup. Register app credentials for production if needed; keep them in env.

- Discovery: `/search/playlist?q=…`, `/playlist/{id}/tracks?limit=…`, and where useful
  `/chart`, `/editorial/{genre_id}/charts`, `/artist/{id}/top?limit=…`, `/search?q=…`.
- Track details: `/track/{id}` → `id`, `title`, `artist.name`, `album.{id,title}`,
  `duration` (seconds; full track), `bpm`, `release_date` (raw hint), `preview` (30 s MP3
  URL), `isrc` (if present; useful alias for matching).
- Album details (optional): `/album/{id}` → `genres.data[]` and `release_date` for initial
  genre tagging.
- Politeness: the existing prototype uses 0.12 s between requests (keeps under roughly 50
  requests / 5 s). The collector uses a global token bucket for Deezer with backoff on
  HTTP 429 and never runs parallel bursts. Set a descriptive `User-Agent`.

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
  included in the admin/About/pack attribution.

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
| **Discogs** | Requires a token for search. Rejected by decision. |
| **Deezer album date** | Same catalog family as the track hint; compilation/reissue dates. Hint only. |

If a new keyless structured source becomes available, it can be added as `other` evidence
without schema changes; status rules stay the same.

### 3.5 Setup: accounts, keys and contact strings

**No account, API key or token is needed for M1 collection.** Only two environment
settings matter:

```bash
# Required in practice for MusicBrainz/Wikidata: a meaningful User-Agent with contact.
# Use a repo URL or the operator's email. Example:
SLAGERSOR_USER_AGENT="SlagerSor/0.1 ( https://github.com/<owner>/slagersor )"
# Optional: catalog DB location (default below)
SLAGERSOR_DATABASE_URL="sqlite:///../data/slagersor.db"
```

- MusicBrainz does not require registration; it requires a User-Agent that identifies the
  application and a way to contact the maintainer. Use the public repo URL once it exists,
  or `SlagerSor/0.1 ( mailto:you@example.com )` for private use. Without a contact
  string, requests may be throttled/blocked; the collector warns if it is unset.
- Wikidata/Wikipedia need no key; use the same User-Agent.
- Deezer public endpoints need no key. Optionally register a Deezer app later and set
  `SLAGERSOR_DEEZER_APP_ID` / `SLAGERSOR_DEEZER_ACCESS_TOKEN` if rate limits or launch
  requirements call for it; not needed for development or the M1 seed run.
- If a public GitHub repository is created, using its URL as the contact in the User-Agent
  is the simplest recommended setup. Nothing else needs to be "registered" to start the
  collector.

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

**Selection:** the highest-scoring candidate above gates. If the top two candidates are
within 0.05 score and imply **different years**, do not pick one — record both as
evidence notes and mark the song `disputed` (reason `ambiguous match`). MB Lucene score
is ignored for selection.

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
   `first-release-date` if present, else the release `date`. Prefer the earliest year.
4. If the only evidence comes from a `Compilation` group, still accept it only when the
   recording has no earlier single/album group and the year is plausible; record the
   detail so it can be reviewed. Otherwise treat as unresolved (`unverified`) and flag
   for manual review.
5. If the recording has an entity-level `first-release-date` in MB, record it as a
   cross-check note; when it disagrees with step 3 by more than zero years, lower
   confidence and flag for review.
6. Store the chosen MB recording MBID, release-group id (if any), full/partial date,
   precision (`day`/`month`/`year`), and match score in `year_evidence`.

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
- Re-running enrichment is idempotent: evidence rows are upserted by
  `(song_id, source, external_id)`; unchanged results do not duplicate rows; manual locks
  are never overwritten. A later run that finds new conflicting evidence for a locked song
  records it and flags it in `report --conflicts`, but the manual state stays.
- A verified/unlocked song that later gets conflicting Wikidata evidence on a re-run is
  downgraded to `disputed`; admin is prompted via the report/dashboard.
- A `disputed` song that later has its conflict removed (e.g. Wikidata item deleted or a
  manual decision) is recomputed by `verify`/`enrich`.

### 5.2 Manual resolution

Operator actions (CLI now, admin UI in M2):

- `set-year <song_id> <year> --status verified|corroborated --note "…" [--source-url …]`
  sets year/date, writes a `manual` evidence row, sets `year_locked = true`, and logs an
  audit row with before/after. Use `corroborated` when a second source was checked and
  cite it in `--source-url`/`--note`.
- `set-status <song_id> disputed|rejected|unverified --note …` for problems; `reject`
  also deactivates play.
- Manual approval should cite why (e.g. "hu.wikipedia article lists 1981 single; MB
  release group agrees" with URL added as evidence).
- `unlock <song_id>` clears `year_locked`; the next `enrich` re-resolves from evidence.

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

## 6. Database and maintenance workflow

Schema is specified in [02-software-plan.md §5](02-software-plan.md#5-data-model). The
collection-specific parts:

```
presets.yaml ──discover──► Deezer API ──► songs(unverified) + external_tracks
                                              │
legacy JSON/YAML ──import-legacy───────────────┤
                                              ▼
                         enrich (MusicBrainz, then Wikidata cross-check)
                                              │ year_evidence rows
                                              ▼
                              verification resolution (status/year)
                                              │
                ┌─────────────────────────────┴────────────────────────────┐
                ▼                                                          ▼
     report / list (disputed, unverified)                      admin UI (M2) / CLI set-year
                │                                                          │
                └────────────► playable pool (verified/corroborated, active, preview ok)
                                              │
                                              ▼
                       build-pack ──► static metadata (and optional audio) packs
```

- **Source of truth:** the SQLite DB (`data/slagersor.db` by default, via
  `SLAGERSOR_DATABASE_URL`). No hand-edited JSON in production. `presets.yaml` is code-
  reviewed configuration in git. Static packs are generated artifacts; never edit them
  by hand.
- **Migrations:** Alembic. `alembic upgrade head` creates/updates schema. Collector and
  server import the same models. `alembic downgrade` supported per revision where safe.
- **Idempotency:** running any command twice must not duplicate songs/tracks/evidence
  (unique constraints + upserts). `discover` skips already-known Deezer ids (unless
  `--refresh-metadata`); `enrich` skips songs whose status is settled and not stale
  (`--retry-unverified`, `--refresh` to force; still never touches locked songs).
- **Reset/rebuild:** `data/slagersor.db` can be rebuilt from legacy import + presets +
  providers (time-consuming, rate-limited); backups are the practical restore path.
- **Backups/exports:** `slagersor-collect export --format csv|json` writes a snapshot
  (including evidence summary) to `data/exports/`; wire into server backup script later.

## 7. Collector CLI

Console script `slagersor-collect` (Typer). Every command supports `--help`, uses
`SLAGERSOR_DATABASE_URL`, prints concise Rich output, and exits non-zero on failure.
`--dry-run` prints what would change without writing for mutating commands.

| Command | Purpose / key options |
| --- | --- |
| `db upgrade` | Run Alembic migrations (also `alembic upgrade head`). |
| `discover` | Pull candidates from Deezer presets. `--preset hu-retro` (repeatable) or `--query "…" --scope hu|intl [--genre slug]` or `--playlist-id 123`. Options: `--max-playlists`, `--max-tracks`, `--limit`, `--dry-run`. Fetches playlist tracks + track details, inserts new songs/external tracks, attaches genres, logs skipped/unavailable. |
| `enrich` | Resolve candidates. `--provider musicbrainz|wikidata|all` (default `all`: MB first, then Wikidata cross-check for MB-resolved songs), `--limit N`, `--song-id`, `--status unverified,disputed` filter, `--retry-unverified`, `--refresh`. Rate-limited, cached, resumable. |
| `verify` | Recompute year/status from existing evidence without network (e.g. after a manual evidence row or provider change); normally done automatically at the end of each enrich item. |
| `check-audio` | Verify previews for playable/unverified songs with a ranged GET; record `preview_ok`, `preview_checked_at`; `--limit`, `--all`. Does not download whole clips into the catalog DB. |
| `import-legacy` | Import `hungarian_songs.json`/`.yaml` as unverified candidates (idempotent by Deezer id), preserving `source_playlist`. |
| `report` | Dashboard: counts by status and scope, playable per scope and decade, missing previews, unverified top reasons, disputed list, locked conflicts. `--scope`, `--status`, `--csv path`. |
| `list` | Filterable table of songs (`--status`, `--scope`, `--year-from/to`, `--genre`, `--no-preview`, `--search`, `--limit`). |
| `show <song_id>` | Song detail: external tracks, evidence rows, status/year, computed stats if any, audit tail. |
| `set-year <song_id> <year>` | Manual resolution: `--status verified|corroborated`, `--date YYYY[-MM[-DD]]`, `--note` (required), `--source-url` optional, `--no-lock`. Writes manual evidence + audit. |
| `set-status <song_id> <status>` | Set `disputed|rejected|unverified` with required `--note`; audit. |
| `unlock <song_id>` | Clear `year_locked` (audit). |
| `set-tags <song_id>` | `--scope`, `--genres a,b`, `--active/--inactive`, `--title`, `--artist`; audit. |
| `build-pack` | Export a static catalog pack (metadata-only by default) + update `index.json`; see doc 05 §7. M1 implements metadata mode. |
| `export` | `--format csv|json --out path` catalog snapshot for review/backup. |

Example M1 session:

```bash
export SLAGERSOR_USER_AGENT="SlagerSor/0.1 ( https://github.com/<owner>/slagersor )"
slagersor-collect db upgrade
slagersor-collect import-legacy hungarian_songs.json
slagersor-collect discover --preset hu-retro --preset hu-80s --limit 150
slagersor-collect discover --preset intl-classics --limit 150
slagersor-collect enrich --limit 100        # repeat as needed; resumable
slagersor-collect check-audio --limit 100
slagersor-collect report
slagersor-collect list --status disputed
slagersor-collect show 42
slagersor-collect set-year 42 1979 --status corroborated \
  --note "hu.wikipedia lists 1979 single; release group agrees" \
  --source-url "https://hu.wikipedia.org/wiki/..."
slagersor-collect build-pack --id hu-core --title "Magyar klasszikusok" --scope hu \
  --output dist/catalog/hu-core --index dist/catalog/index.json
```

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
  Deezer track metadata medium (7 days, preview URLs are refreshed at runtime anyway);
  `--refresh` bypasses. Cache files are not required in git; deleting them only costs
  requests.
- **Rate limiting:** one global limiter per provider in the CLI process: Deezer 0.15 s
  between calls; MusicBrainz 1.1 s between calls (must stay under 1/s); Wikidata/Wikimedia
  ≥ 1.1 s between calls; slightly slower is fine. A single CLI run is sequential (no
  parallel provider calls). Separate provider calls inside one song (search + lookup)
  count separately.
- **Retries:** HTTP 429/500/502/503/504 and network timeouts: up to 4 attempts with
  exponential backoff (1, 2, 4, 8 s + jitter), honour `Retry-After`; on persistent
  MusicBrainz 503 pause longer and continue later (resumable command). Never hammer.
- **Timeouts:** connect 5 s / read 15 s for APIs; 20 s for preview checks.
- **Transactional writes:** one song per transaction for enrich; discover batch commits
  per playlist; a failure on one song never rolls back others. Re-running picks up
  remaining `unverified`.
- **Logging:** concise per-item lines (`[12/100] MB 1979 verified · Wikidata agrees →
  corroborated  Queen — Bohemian Rhapsody`) and a final summary; errors include
  provider/song id without secrets.

## 10. Audio preview handling (collection phase)

- Store `preview_url`, `preview_ok`, `preview_checked_at` on the preferred track.
- `check-audio` sends a ranged GET (`Range: bytes=0-1023`) or HEAD fallback; accepts
  `audio/mpeg` (or generic `audio/*`) and HTTP 200/206 with non-empty MP3 bytes; records
  size/content type; does **not** save full clips into the catalog DB. Marks
  `preview_ok=false` on 4xx/permanent failure and shows the song in the report; the
  server re-checks on demand before playing.
- Runtime playback is handled by the server audio proxy (doc 02 §6.6), or in the static
  profile by embedded pack clips / remote previews cached on the device (doc 05). Metadata
  packs embed the current preview URLs; because these may expire, packs are rebuilt
  periodically (`build-pack`) and the app caches clips it has already fetched.
- Songs without a preview are rejected/not playable and never enter the deck or a full
  pack.

## 11. Initial seeding and ongoing maintenance

1. **M1 seed:** run legacy import + discovery presets + enrichment; review the
   `report`: fix top disputed songs manually (with evidence), reject junk, check audio.
   Expand presets until the initial target of 100 + 100 playable is met, with a balanced
   spread (e.g. at least 5 decades, 5 genres). Build and validate the first metadata packs.
2. **Routine growth:** add/modify presets, run `discover` then `enrich` in batches
   (e.g. ≤ 200 songs per run), review report, curate genres/names, re-check audio.
3. **Periodic health check (cron/manual):** `check-audio` on playable songs (previews
   disappear), `enrich --refresh` for old unverified songs, `report --conflicts` for
   locked songs with new conflicting evidence, DB backup.
4. **Pack refresh:** rebuild metadata packs after catalog changes or preview URL refresh
   and publish them to the static host (doc 05 §3.2).
5. **Editorial balance:** admin stats (doc 04) show songs that are never playable due to
   missing evidence or are too easy/hard; admins adjust tags/difficulty filters.
6. **Deployment of catalog:** the production DB lives in the server's data volume;
   publish by migrating/backup or by running the collector against it (careful with
   concurrency: run collection when no game is writing, or copy the DB). Static packs are
   published as generated artifacts, never hand-edited.

## 12. Legal and ethical notes

- **Deezer:** use the official Web API for discovery and preview URLs; do not scrape the
  website, do not bypass authentication/geo blocks, do not bulk-download full tracks, do
  not redistribute preview files as a separate music service. The 30 s preview is streamed
  to players as part of the game through the official URL, cached only transiently for
  performance. Static metadata packs only store preview URLs, not audio. Private
  audio-embedded packs (`build-pack --with-audio`) are for use where the operator has the
  rights (see doc 05 §6 for the full policy). Review Deezer's Terms of Use and API
  Guidelines before public launch.
- **MusicBrainz:** follow the rate-limit/User-Agent rules above; attribution in the
  About/admin pages and pack manifest. Data CC0.
- **Wikidata:** CC0; polite SPARQL use, caching, User-Agent. **Wikipedia:** text is CC
  BY-SA; citing a URL as manual evidence and showing the URL/attribution is fine; do not
  copy article text into the catalog/packs.
- **Existing prototype MP3s:** `songs/*.mp3` and downloaded previews are development
  artifacts, not part of the catalog pipeline. Do not commit new audio files to git; the
  production catalog references Deezer tracks, not local MP3s.
- **Trademarks:** the game modes are named Classic/Klasszikus and Party; no commercial
  timeline game's trademark is used in the UI or marketing (doc 01 §0/§13).
- **Personal data:** the catalog stores facts about recordings and public artist names;
  manual reviewer names can be generic roles ("admin"/"cli") rather than personal names.

## 13. Acceptance criteria for M1

- [ ] `backend/` installs on Python 3.10+, `alembic upgrade head` creates the schema, and
      an empty DB is created at the configured SQLite path.
- [ ] No API token or account is required: setting `SLAGERSOR_USER_AGENT` with a contact
      string is enough for MusicBrainz and Wikidata; the collector warns when it is unset.
- [ ] `import-legacy` imports the existing Hungarian JSON/YAML as `unverified` candidates
      without trusting years, deduplicated by Deezer id.
- [ ] `discover` runs against at least three curated presets (Hungarian and
      international), is rate-limited, idempotent, and logs skipped tracks.
- [ ] `enrich` resolves a MusicBrainz recording/year with the matching rules in §4 and
      records the result as `verified`; with a linked Wikidata item it cross-checks `P577`
      against the MB year and marks `corroborated` on agreement or `disputed` on
      disagreement; missing Wikidata data does not block playability.
- [ ] Status truth table is enforced: MB strong → `verified`; MB + agreeing Wikidata →
      `corroborated`; MB/Wikidata disagreement or ambiguous match → `disputed`; no
      confident match → `unverified`; manual lock is never overwritten.
- [ ] `set-year` writes manual evidence + audit, locks the song, and makes it playable
      when status is verified/corroborated.
- [ ] `check-audio` marks preview availability; `report` shows counts by status/scope/
      decade and lists disputes/unverified/no-preview.
- [ ] `build-pack` exports a metadata-only pack whose songs all satisfy the playable
      predicate; `manifest.json` hashes/sizes and `index.json` validate (doc 05 §4, §7).
- [ ] Fixture tests cover normalisation, version tags, matching gates, MB earliest-date
      selection, Wikidata agreement/disagreement/absence, manual lock, legacy import
      idempotency, pack export, and never touch the live network.
- [ ] Seed run produces the initial target (≥ 100 HU + ≥ 100 international playable
      songs) or a documented report of why a preset yielded fewer, with every playable
      song's year backed by MusicBrainz evidence (Wikidata corroboration where available).
- [ ] Documentation matches the implemented commands and env vars.

## 14. Open points to confirm before/while collecting

1. **MusicBrainz contact string:** the recommended `SLAGERSOR_USER_AGENT` uses the public
   repository URL or an operator email. Provide one if a public repo URL will not exist
   at collection time. (No account/token needed.)
2. **Genre taxonomy:** are the 11 slugs in concept §7 sufficient for the first catalog,
   or should Hungarian retro subgenres (e.g. "magyar retro", "mulatós") be added? The
   recommended start is the generic list plus curation.
3. **Initial seed emphasis:** which decades/artists should the first 100 + 100 cover?
   Default: 1960s–2020s, built from presets.
4. **Public pack audio policy** (doc 05 §6): recommended metadata-only public packs with
   device-cached previews; embedded audio for private/rights-cleared packs.
5. **Pack refresh cadence:** weekly/on-demand metadata pack rebuilds to keep remote
   preview URLs fresh (recommended: manual/CI on demand at first, weekly once deployed).
