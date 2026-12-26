# 05 – Offline Packs and Static Deployment

Status: planned. This document specifies the **serverless / static profile**: playing
without any backend, from an installable PWA hosted for example on GitHub Pages, with a
catalog (and optionally audio) pack downloaded to the phone.

Related: rules in [01-concept.md](01-concept.md) (esp. §6.4 and the edge cases),
architecture in [02-software-plan.md](02-software-plan.md), catalog/verification in
[03-song-collection.md](03-song-collection.md), statistics formulas in
[04-statistics.md](04-statistics.md).

## 1. Goals and non-goals

**Goals**

1. Classic mode and Party mode on a **single phone** work with no backend, no room code,
   no accounts — fully offline in airplane mode with an embedded audio pack; with a
   metadata-only pack, online preview fetching is needed for clips not yet cached.
2. The paper-mode host (single device) can also run from a downloaded pack, offline with
   an embedded audio pack.
3. The app is static files and can be hosted on **GitHub Pages** (or any static host).
4. Catalog and audio are **versioned packs** with checksums, atomic activation and clear
   update/delete behaviour; no hand-edited JSON on the phone.
5. Same rules as server play. Difficulty/statistics work locally on the device.
6. Keep the door open for audio packs where the operator has the right to redistribute
   clips; the default public pack is metadata-only.

**Non-goals for v1**

- Dedicated host + personal phones without a backend (no phone discovery/sync; P2P is a
  future experiment).
- Global statistics or admin/catalog editing without a backend.
- Public redistribution of copyrighted preview clips. The pack format supports embedded
  audio, but publishing such a pack is a legal/rights decision, not a technical default.
- Background sync of offline results.

## 2. Capability matrix

| Capability | Static profile (GitHub Pages + pack) | Full self-hosted profile |
| --- | --- | --- |
| Classic, single shared phone | Yes, offline with audio pack (online with metadata pack + caching) | Yes |
| Party, single shared phone (pass-around) | Yes, same conditions | Yes |
| Party, host + paper / year cards | Yes, offline with audio pack | Yes |
| Party, dedicated host + personal phones | No | Yes |
| Global song statistics | No; local stats stored on device | Yes |
| Difficulty filter | From pack snapshot + local stats | Live global stats |
| Admin UI, collection CLI, audio proxy | No | Yes |
| Installable PWA | Yes (HTTPS required) | Yes |

The same frontend code base serves both profiles. A build-time/static configuration
selects `static` or `server` mode; the shared pure game core (`frontend/src/core`) is used
by the offline engine, while the Python engine remains authoritative in server rooms.
Shared JSON rule vectors keep both implementations identical (doc 02 §9).

## 3. Static deployment profile

### 3.1 Hosting

- **App:** `frontend/dist` built with Vite and deployed to GitHub Pages (branch or Pages
  artifact via Actions). If hosted at `https://<user>.github.io/SlagerSor/`, the build uses
  the matching `base` so the manifest `start_url`/`scope`, service-worker scope, icons and
  router basename all live under `/SlagerSor/`. A custom domain only changes the base URL.
- **Null backend:** the static build never calls `/api` or `/ws`; all game logic, deck
  drawing and statistics run in the browser. Home shows "Play offline / Play on this
  phone" and pack management instead of Create/Join server room.
- **Packs:** also static JSON/files. Simplest: publish metadata packs under the same
  Pages site (e.g. `/SlagerSor/catalog/index.json`), so no CORS setup is needed. A
  separate `catalog` repository/Pages site works too (configure `catalogBaseUrl`; GitHub
  Pages serves assets with permissive CORS, but test it). Embedded audio packs are large
  binaries: publish them outside the main app repository only when rights allow (private
  repo/Pages, GitHub Releases assets, or self-hosted storage); see §6 and §8.
- **HTTPS** is provided by GitHub Pages; it is required for the service worker, install
  and reliable Cache Storage quotas.
- **GitHub limits (as of writing; verify before relying on them):** recommended Pages
  site size ≤ 1 GB, soft bandwidth limit ~100 GB/month, files > 100 MB are rejected by
  GitHub (Releases allow up to 2 GB per asset). GitHub Pages is not a CDN with an SLA;
  for large audio packs use Releases/download or another static host.

### 3.2 Publishing packs

There is no server to generate packs at runtime. Packs are built from the catalog
database with the collector (`slagersor-collect build-pack`, §7) and published:

- **Data flow:** SQLite catalog (on the operator's machine/server) → `build-pack` →
  `dist/catalog/<pack-id>/…` + updated `dist/catalog/index.json` → committed/pushed to
  the catalog location or uploaded as release assets.
- **Metadata packs** are small text JSON; they can be versioned in git and published by
  CI or manually. If songs carry remote preview URLs, preview URLs can expire, so a
  scheduled job (e.g. weekly GitHub Action or cron on the operator machine) should rebuild
  and publish a fresh metadata pack. The app can also just use cached clips for songs
  already played.
- **Audio packs** are built locally/privately (`--with-audio`) and published only where
  the operator has distribution rights (§6). They may be attached to GitHub Releases or
  kept on a private file share/NAS reachable by the phones; the app only needs a URL to
  `index.json`/pack files.
- The app checks `index.json` when online (on Home/Pack manager) and offers newer pack
  versions; offline it uses the active downloaded pack.

## 4. Pack format

A pack is a directory (and optional zip/release asset) with this shape:

```
catalog/
  index.json                 # which packs exist and where
  hu-core/
    manifest.json            # identity, version, counts, hashes, sizes
    songs.json               # the playable songs and audio references
    audio/                   # optional embedded clips (only with --with-audio)
      <audio_key>.mp3
```

### 4.1 `index.json`

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-26T12:00:00Z",
  "packs": [
    {
      "pack_id": "hu-core",
      "title": "Magyar klasszikusok",
      "description": "Hungarian core pack",
      "scope": "hu",
      "version": "2026.12.1",
      "path": "hu-core/",
      "songs": 120,
      "metadata_bytes": 84312,
      "audio_mode": "remote",
      "audio_bytes": 0
    },
    {
      "pack_id": "hu-core-audio",
      "title": "Magyar klasszikusok (audio)",
      "scope": "hu",
      "version": "2026.12.1",
      "path": "hu-core-audio/",
      "songs": 120,
      "metadata_bytes": 84312,
      "audio_mode": "embedded",
      "audio_bytes": 48234567
    }
  ]
}
```

- `pack_id` is stable (e.g. `hu-core`, `intl-core`, `hu-80s`); `version` is a string that
  increases when content changes (recommended `YYYY.MM[.N]`, e.g. `2026.12.1`).
- `audio_mode`: `remote` (metadata-only; audio fetched online and cached on device),
  `embedded` (clip files in the pack; fully offline), or `none` (no previews; not
  playable, only for archive/debug — the app rejects it for games).
- Titles/descriptions in packs are data; the app's own UI labels come from i18n. Pack
  titles can be localized later; v1 uses one title plus optional `title_hu`/`title_en`.

### 4.2 `manifest.json`

```json
{
  "schema_version": 1,
  "pack_id": "hu-core",
  "version": "2026.12.1",
  "title": "Magyar klasszikusok",
  "built_at": "2026-12-26T12:00:00Z",
  "generator": "slagersor-collect 0.1.0",
  "catalog_revision": "optional-db-build-id",
  "counts": { "songs": 120 },
  "year_min": 1963,
  "year_max": 2024,
  "scopes": ["hu"],
  "genres": ["pop", "rock", "disco-funk"],
  "audio": { "mode": "remote", "files": 0, "bytes": 0 },
  "files": [
    { "path": "songs.json", "bytes": 84312, "sha256": "…64 hex…" }
  ],
  "attribution": "Metadata: MusicBrainz (CC0), Wikidata (CC0), Deezer. See docs."
}
```

- Every non-manifest file of the pack is listed in `files` with byte size and SHA-256.
  Audio files are listed too. `manifest.json` itself is downloaded last/first as the
  entry point; integrity of the whole pack is checked against it.
- `schema_version` is checked strictly: the app supports versions in a known range and
  refuses newer incompatible packs with a clear "update the app" message. Adding optional
  fields is a minor change; removing/renaming fields bumps the schema version.
- `year_min`/`year_max`/`scopes`/`genres` let setup screens show filter bounds before
  downloading every song.

### 4.3 `songs.json`

```json
{
  "schema_version": 1,
  "pack_id": "hu-core",
  "version": "2026.12.1",
  "songs": [
    {
      "id": "1042",
      "title": "Bohemian Rhapsody",
      "artist": "Queen",
      "year": 1975,
      "scope": "intl",
      "genres": ["rock"],
      "audio": {
        "mode": "remote",
        "source": "deezer",
        "deezer_id": "3135556",
        "url": "https://cdns-preview-….dzcdn.net/stream/….mp3"
      },
      "stats": {
        "attempts": 41,
        "correct": 29,
        "tier": "medium"
      }
    },
    {
      "id": "2187",
      "title": "…",
      "artist": "…",
      "year": 1983,
      "scope": "hu",
      "genres": ["pop", "rock"],
      "audio": {
        "mode": "embedded",
        "file": "audio/9f2c1a7b4e.mp3",
        "duration_s": 30
      }
    }
  ]
}
```

- `id` is the catalog song id as a string (stable for a given catalog DB lineage). Local
  stats are keyed by it; stats for ids not present in the active pack are ignored.
- `year` is the verified gameplay year. Only `verified`/`corroborated`, `active` songs
  with a working preview are exported. The pack contains no unverified songs.
- `stats` is an optional **snapshot at build time** (`attempts`, `correct`, optional
  `tier`) from the global server stats. The offline app combines it with local attempts
  using the formula in doc 04 (the snapshot counts as prior attempts/correct in the same
  formula; local counters are added on top). Without a snapshot the song starts as local
  `unrated`.
- `audio.mode` is `remote` (url + optional Deezer id; online fetch/caching) or `embedded`
  (`file` relative to the pack root). Remote URLs may expire; the app falls back to
  cached clips and asks for a pack refresh when online. Embedded packs work offline.
- No lyrics, album art, internal admin fields, MBIDs or evidence tables are exported;
  packs are public content.

### 4.4 Sizes and limits

- Metadata: roughly 0.5–1 KB per song (a 500-song pack is well under 1 MB).
- Embedded audio: a 30 s preview is typically 0.25–0.6 MB; 500 songs ≈ 150–300 MB.
  The pack manager shows downloaded size and estimated total before download.
- App-enforced limits (configurable): maximum pack size the user can confirm (e.g.
  warning above 500 MB), required free space checks, per-file size cap for remote
  fetches (2 MB), JSON size cap.

## 5. Offline runtime in the PWA

### 5.1 Shared core

- `frontend/src/core/` is framework-free TypeScript: placement validation, filter
  predicates, seeded deck/deck-state, Classic and single-phone Party state machines, win/
  tie-break logic, statistics/difficulty formulas, pack loading/validation helpers.
- It is used by the offline profile directly and must match the Python engine. Both test
  suites consume the same JSON rule vectors in `shared/rule-vectors/` (timeline cases,
  deck scenarios, full turn scripts). A divergence fails CI.
- Server rooms do not run this code; their Python engine is authoritative.

### 5.2 Storage layout

| Data | Storage | Notes |
| --- | --- | --- |
| App shell, icons, i18n | Service worker precache (Workbox) | Cache-first; versioned by build. |
| Downloaded pack metadata (`manifest.json`, `songs.json`, index) | IndexedDB store `packs`, `songs` | Atomic replace after verification; previous active version kept until new one is valid. |
| Embedded audio blobs and cached remote clips | Cache Storage (`slagersor-audio-v1`) or IndexedDB blobs | Requested via `fetch`, verified (embedded: sha256/size; remote: content-type `audio/*`, ≤ 2 MB) and stored as `Response`/Blob keyed by `pack_id/audio_key` or `song_id`. Playback uses `URL.createObjectURL`. |
| Active pack selection, settings | IndexedDB / `localStorage` | Per device. |
| Local stats & local game results | IndexedDB | Not uploaded. |
| Download temp files | In-memory / temp cache | Discarded on cancel/failure; never activated partially. |

- Download flow: (1) fetch `index.json`; (2) user picks pack; (3) check `navigator
  .storage.estimate()` against manifest sizes (and request `navigator.storage.persist()`
  where available); (4) fetch manifest, then every file with progress, verifying size +
  SHA-256 (WebCrypto `crypto.subtle.digest`); (5) write to IndexedDB/Cache Storage; (6)
  activate atomically and only then update the stored active version. Errors leave the
  previous pack active; the user can retry.
- Audio playback uses blobs directly, so no HTTP Range handling is needed offline. If an
  embedded file is missing/corrupt, checksum verification would have failed already; a
  runtime read error skips the song as in concept §10.
- Updates: compare `index.json` version with installed; show "Update available"; keep old
  pack until new passes verification; offer "delete pack" and "clear local stats".
- Cache eviction: browser storage can be evicted under pressure if `persist()` is denied;
  the app detects missing packs/songs and offers re-download. Don't cache remote audio
  larger than the configured cap.

### 5.3 Playing offline

- Classic and single-phone Party use the same UI components as server rooms with a local
  controller implementing the same state machine; no WebSocket, no timers from a server
  (local timers with the same rules). Seeds, deck, replacements, tie-breaks identical.
- Paper-host mode in offline profile: same host flow, roster optional, local only.
- Setup shows pack-derived counts and the same pool-size rule; packs can be filtered by
  scope/genre/year/difficulty like server decks. Multiple active packs (e.g. `hu-core` +
  `intl-core`) are merged for "Both" scope; duplicate song ids are de-duplicated.
- Local stats use doc 04 formulas: snapshot counters + local attempts/correct; timeouts
  stored separately. No timeout/attempt is sent anywhere.

## 6. Audio distribution and licensing (important)

The app/metadata are easy to publish; **audio clips are the sensitive part**.

| Approach | Offline? | Public GitHub? | Notes |
| --- | --- | --- | --- |
| **A. Metadata-only pack + remote Deezer preview (recommended public default)** | No first time; yes for clips already cached on device | Yes (metadata JSON only) | Pack stores preview URLs; they can expire, so rebuild packs periodically. On play, the browser fetches the preview directly from Deezer's CDN and caches it locally for later offline use. Whether this caching is permitted for your use must be checked against Deezer's terms; keep cache modest and never re-upload it. |
| **B. Embedded audio pack (`--with-audio`)** | Yes, fully | **Only with distribution rights** | Best for private/family use or content you are allowed to redistribute. Do not commit/publish preview MP3s from Deezer in a public repo without permission. |
| **C. No pack audio; backend proxy** | No | n/a | The self-hosted profile's server caches previews at runtime (doc 02 §6.6). |
| **D. Rights-clear audio (own/CC/public-domain/licensed recordings)** | Yes | Yes | Same pack format; useful for custom packs, though mainstream hits are unlikely to be CC. |

- Deezer's API terms and copyright law govern preview clips; caching and downloading
  previews may be restricted. This document is not legal advice. A safe public setup is
  A; B is for private use or with permission; D is safe to publish.
- Metadata: attribute MusicBrainz (CC0), Wikidata (CC0), Deezer (source metadata) and
  note that years are verified as described in doc 03. Keep the attribution in the
  manifest and About screen.
- If a takedown/removal request arrives, delete the pack/asset and rebuild without the
  song (`active=false` in catalog). No audio is bundled in the app repository or PWA
  precache by default.

## 7. Building packs (collector CLI)

```
slagersor-collect build-pack \
  --id hu-core --title "Magyar klasszikusok" \
  --scope hu --genres pop,rock --year-from 1960 --year-to 2026 \
  --min-status verified \
  --output dist/catalog/hu-core \
  [--with-audio] [--index dist/catalog/index.json]
```

- Default: **metadata-only** pack (`audio_mode: remote`). It exports playable songs
  matching the filters (active, verified/corroborated, preferred preview present; for
  remote packs `preview_url` non-empty; optionally run/check `check-audio` first).
- `--with-audio`: downloads each preferred preview (through the same polite cache/
  downloader as `check-audio`), validates content type/size, stores it under
  `audio/<key>.mp3`, switches the pack to `embedded`, and prints the total size. The
  command prints a licence reminder and requires `--confirm-audio-rights` (explicit
  operator confirmation) so it is never run accidentally in CI for a public site.
- `--index`: updates/creates the catalog index entry for this pack (manifest summary,
  version, sizes), so the Pages directory is self-describing.
- Version defaults to today's `YYYY.MM.DD` (or `--version`); `--min-status corroborated`
  exports only double-verified songs. `--limit` for test packs.
- Exports are deterministic for a given catalog state, filters and version (stable id
  ordering) so checksums/diffs are reviewable.
- The command is part of M1 (metadata mode); `--with-audio` and the download manager are
  completed in M5.

## 8. GitHub Pages and repository layout

Suggested public setup:

```
app repo (public)              GitHub Pages: PWA build
  docs/ ...
  backend/ ...                 (collector/backend source; no secrets)
  frontend/ ...
  catalog-exports/ or dist/catalog/   metadata-only packs + index.json (optional same site)
catalog repo (optional, public)  metadata packs, or same as app Pages
private/audio release assets     only with rights; not in the public app repo
```

- Do not commit `data/slagersor.db` (may include admin notes/evidence) or audio packs to
  the public app repo. Export metadata packs explicitly; they contain only public
  playable fields.
- GitHub Actions can: build/test app → deploy Pages; run collector tests; optionally
  build/refresh metadata packs on a schedule if the catalog DB is available as a
  CI artifact/committed export (do not put secrets/tokens in the repo).
- GitHub Pages serves HTTPS and supports custom domains. Base path handling is tested in
  CI (build with `/SlagerSor/` and serve it from a subpath).
- The repository also documents self-hosting (Docker, doc 02 §10) for users who want
  dedicated rooms and global stats.

## 9. Statistics in the static profile

- Local stats use the exact formula in doc 04 (`α = 2`, min `n = 10`, tiers 0.70/0.40).
- Base counts come from the pack's optional `stats` snapshot; local play adds counts on
  top. Timeouts are stored separately. Paper/host self-reported taps stay excluded by
  default as in server mode.
- There is no global aggregation and no upload. A future optional feature could submit
  anonymized attempt batches to a backend with opt-in consent and idempotency keys; not
  in v1.
- Clearing site data resets local stats; the pack snapshot remains on re-download.
- Difficulty filter works against the combined counts; unrated songs behave as in doc 04.

## 10. Security, privacy and limits

- Packs are untrusted input: validate JSON schema, field lengths/types, cap sizes,
  ignore unknown audio URL schemes (allow only `https`), never inject pack text as HTML
  (React escaping), never execute HTML from packs.
- Integrity: HTTPS from Pages plus SHA-256 checks; no pack signatures in v1 (GitHub
  account/repo permissions are the trust anchor). If packs come from third-party hosts,
  verify hashes from `manifest.json` and show the source URL before download.
- Privacy: offline play needs no accounts and no network; local data stays on the
  device. Pack downloads request static files only. No analytics.
- Availability: GitHub Pages is not an SLA; downloaded packs keep working offline even
  if the site is unreachable. Pack URLs live in the app/config so hosting can move.
- Storage: check quotas, handle `QuotaExceededError`, let users delete packs/cache, show
  usage. Embedded audio is usually the largest item by far.
- Dedicated rooms are **not** available offline; the UI must not advertise them in the
  static profile.

## 11. Testing

- Unit (Vitest): pack schema validation, version compare, checksum verification,
  storage layout, atomic update/cancel behaviour, local stats merge with snapshot,
  rule-vector parity with Python.
- Playwright: static build served under `/SlagerSor/`; download a tiny pack from a local
  static server; go offline (`context.setOffline(true)`); complete a Classic game and a
  single-phone Party game; reload offline; verify service worker serves app and audio
  plays from a blob; update to a new pack version; reject corrupt/mismatched pack; reject
  unsupported `schema_version`; storage-quota failure leaves old pack active; no `/api`
  or `/ws` requests are made in static mode.
- CI: build frontend twice (`base=/SlagerSor/`), run Lighthouse-style PWA/manifest checks
  if feasible; pack fixtures checked into tests (small fake audio file, not copyrighted
  music).

## 12. Milestones and deliverables

- **M1:** `build-pack` metadata-only mode + `index.json`; deterministic pack output and
  fixture tests; acceptance in doc 03.
- **M3/M4:** shared TS core + single-phone Classic and Party, first against the dev
  catalog (can be server or local test pack).
- **M5 – Offline packs + static deployment:** pack manager UI (browse/install/update/
  delete, storage usage), IndexedDB/Cache Storage storage, audio blob playback, metadata-
  only online audio fallback + caching, optional embedded audio packs, local stats, static
  build + GitHub Pages workflow, demo pack artifacts, offline Playwright tests. Accept:
  a phone can install the PWA from GitHub Pages, download a pack, enable airplane mode
  and finish both single-phone modes.
- **M7:** paper host works offline with a downloaded pack.
- Out of scope until later: optional stats sync, P2P dedicated mode, pack signing.

## 13. Open points

1. Publishing location for metadata packs: same Pages site as the app (simplest, no
   CORS) or a separate `catalog` repo? (Recommended: same Pages site initially.)
2. Public audio policy: metadata-only public packs with device-cached previews
   (recommended) vs public audio packs only for rights-cleared content.
3. Pack refresh cadence for expiring remote preview URLs (recommended: weekly or on
   demand; manual/CI rebuild).
4. Maximum pack size / audio bitrate expectations for private audio packs (test on
   typical phones; embedded audio is optional).
5. Whether to include precomputed stats snapshots in public packs (small JSON, useful
   for offline difficulty filters; recommended: yes).
