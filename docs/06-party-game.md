# 06 – Single-phone party game

Status: implemented (v0.1 playground). One phone on the table, everyone around it;
it is the primary target platform (mobile browsers). The game reuses the collected
catalogs from [03-song-collection.md](03-song-collection.md); audio is streamed.
Related concepts: [01-concept.md](01-concept.md) §3–§8.

URL: `http://<host>:8765/play` (the console links to it from its top bar). The
console itself stays at `/`.

## 1. What the game is

A "one phone + paper" game with **two variants** (chosen after the databases):

| Variant | Idea | Round | Scoring |
| --- | --- | --- | --- |
| **SlágerLánc** | Timeline chain: an anchor year/date is shown, you guess whether the secret song is **newer** or **older**; the anchor moves forward each round. | Play, compare to the anchor, ▲ Newer / ▼ Older (optional exact-date correction), reveal. | You (correct guesses) : Computer (wrong ones). |
| **SlágerSor** | Sorting game: the app only **deals songs**. Everybody writes them in sorted order on their own paper — nobody enters a guess. | Play, everybody places it on paper, reveal artist + year, next song. | No score; the papers are compared at the end. |

Both play one secret song per round (30 s preview) from the merged catalog pool,
never twice in the same game.

- Lyrics years and chart years are only a *scene filter*; the gameplay year is the
  catalog's verified year (MusicBrainz/Wikidata), see concept §4.2.
- **Multi-phone play** (each player with their own phone and an online line) is
  planned only: concept §6.2/§5 and `README` status phase 4; it is not implemented.

## 2. Setup flow – three sequential screens

The setup is a wizard; each screen is full-width on a phone, with Back/Next at the
bottom:

1. **Sources** – the discovered catalogs as selectable cards plus the **extras**
   (music scene: Hungarian / international). Extras are a general section so more
   toggles can be added here later.
2. **Variant** – SlágerLánc or SlágerSor.
3. **Settings** – only what belongs to the chosen variant, then the pool summary and
   **Start game**.

Reloading resumes at the same step (or in the running game); nothing is sent to the
server until “Start”.

### 2.1 Database cards

The server lists every discovered catalog as one card:

- checkbox: put the catalog in the game (several can be combined);
- title and version: e.g. "Billboard Year-End Hot 100" `v20261226` (the date of the
  newest catalog update);
- stats: songs · playable · with preview · year span of playable songs;
- **Placements**: the year-end chart(s) inside that catalog (multi-select). Catalogs
  whose list is only *ordered* (German number-one hits by weeks at #1, UK top-ten
  table) have no year-end ranks and are marked as such; for those every playable
  song is used. Catalogs without any chart entries (the hand-curated "Own
  catalog") can still be used: the card says so and the game draws every playable
  song of that catalog.
- **Top**: any place, top 50/20/10/5/3 *within the chosen charts*;
- **From/To year**: the gameplay-year range for that catalog (defaults to the
  catalog's own playable span).

Songs that appear in several chosen catalogs are merged (normalized artist+title,
Deezer id, ISRC) so the same recording never leaves the deck twice; the placements
of all copies are combined.

### 2.2 SlágerLánc settings

- **Starting song** (seed): random or from a chosen year. It is shown with its year,
  anchors the first round and scores nothing.
- The reference date (anchor) and start-mode settings below.

#### Reference date (anchor) – explained

Every round needs something to compare to. The reference date can come from:

| Setting | Meaning |
| --- | --- |
| **A random song's release date from the game** (default) | Pick a random other song of the deck and show its known date (year, year+month or full date). |
| **A random year: the most common release year** | Pick the single most common year of the deck and show only that year. |
| **The lower year you set for the databases** | Always show the "From year" of the selected catalogs (the half-open start of the timeline). |
| **Uniformly random by release date** | Pick a year uniformly (every year equally likely), then a song of that year. |

**Start mode** (the second question):

- *Reset to the lower year every round* – the anchor never moves by itself: every
  round starts from the configured lower year (unless the anchor strategy above
  says otherwise). Simplest for first games.
- *Move forward from the secret song* – the classic timeline: the next round's
  anchor is the previous round's revealed song, so the reference (and the
  timeline) keeps moving forward.

Before answering, the player may expand **"I know the exact date"** and correct
the anchor's year/month/day; the newer/older check uses that corrected date. A
song whose known date is exactly the anchor cannot be answered (the round is then
always wrong); the game avoids it when possible.

### 2.3 SlágerSor settings

- **What is random?**
  - *The song is fully random*: the whole pool is shuffled.
  - *First a year, then a random song from it*: a year is chosen (by the app, or by
    you), then a random song of that year; when that year has no song left another
    year is chosen. A year never repeats as a block and no song is dealt twice.
- **Reveal the year after each song**: on by default (the group needs the year to
  place the song on their paper). Off only if you want the year hidden.
- No anchor, no newer/older answers and no score in this variant.

### 2.4 Other setup options ("More settings")

- **Music scene**: Hungarian / international.
- **Starting song**: random, or a random song from a chosen year (shown with its
  year before the first round).
- **Rounds**: 5 / 10 / 15 / 20.
- The pool summary shows how many playable songs match; the start button is
  disabled when it is zero.

## 3. Round screen – SlágerLánc

1. Play button (30 s clip, replay allowed). The clip URL is delivered through an
   opaque token and refreshed from Deezer every time it is needed, so expired
   links never block the game.
2. The anchor is shown large ("Compare to 1975. jún."). Optional date correction.
3. **▲ Newer / ▼ Older** (most of the time one tap). A date-challenge round
   instead asks for the year.
4. Reveal: artist, title, exact date, correct/wrong, running score.
5. **Next song** (or **See results** after the last round).

The active round keeps its current stage when the page is reloaded; the score is
stored in `data/game/sessions.db` so a server restart does not lose the game.

### 3.1 Round types

- **Newer/older** (default): compare the secret song with the anchor.
- **Date challenge** (rare, only for songs with a known month/day): the anchor is
  hidden and the player enters the year.

### 3.2 Round screen – SlágerSor

1. Big play button (replay allowed; the clip URL comes through the opaque token).
2. "Write the song and year onto your paper list in sorted order."
3. **Reveal and continue** – shows artist, title and (if enabled) the exact date,
   then the next song starts. After the last song the round list is shown for the
   paper comparison; **Deal again** starts a fresh deck with the same settings.

## 4. HTTP API (prefix `/api/game`)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/meta` | Discovered catalogs (`status`, `version`, overview: song/playable/streamable counts, year span, per-chart sources with year spans and entry counts), scene labels, source labels (bilingual). |
| POST | `/setup` | Pool preview for a setup body; `?all_playable=1` returns the same selection ignoring years/top rules (used for the per-card "N songs in the game"). |
| POST | `/sessions` | Create a game. Body: `kind` (`chain` default, `sort`), `databases[]`, `database_years{name:{from,to}}`, `scopes[]`, `charts[{source,top}]`, `chart_year_ranges{source:{from,to}}`, `rounds`, `seed_mode`, `seed_year`, `rand_period`, `rand_start` (chain) and `deal_mode` (`random`/`year`/`era`), `deal_year`, `deal_window`, `reveal_years` (sort). |
| GET | `/sessions` | Recent games. |
| GET | `/sessions/{id}` | Session state (no secret metadata; only the active round exposes an opaque `token` + anchor). |
| POST | `/sessions/{id}/round` | Start the next round. |
| POST | `/sessions/{id}/guess` | Chain only (400 for sort games). `{side: newer\|older, guess_year?, guess_month?, guess_day?}`; `{year}` on a date-challenge round. |
| POST | `/sessions/{id}/reveal` | Reveal the round. In a chain game without a guess it counts as a wrong guess; in a sort game it is the normal "reveal and continue" step (the round stays neutral). |
| POST | `/sessions/{id}/finish` | End the game, compute the result. |
| POST | `/sessions/{id}/replay` | Rematch with the same settings (fresh deck). |
| GET | `/preview/{token}` | Resolve an opaque token to a fresh Deezer preview URL. |

Background collection jobs activate a console database, so the game holds the
shared state lock while it reads catalogs and writes its session; database
switches and jobs wait for it. The game never changes the active console database.

## 4.1 Deezer gaps (songs without a Deezer link)

`POST /api/game/deezer-gaps/scan` reports how many songs of a catalog (the active one
by default, `{database}` to choose) have no Deezer track, and how many were already
tried. `POST /api/game/deezer-gaps/repair` runs the staged Deezer search again
(`find_deezer_match`: full credit → cleaned → loose → title-only → Discogs suggestion)
for the songs that were never checked, writes the found track into the catalog
(preferred if the song had none) and records failures in the shared global song index so
a later run does not repeat them. Without `limit` it is queued as a `deezer_gaps` job;
with `limit` it runs synchronously. The console's “Find missing Deezer links” card
shows the counts and starts the background repair.

## 5. Catalog data the game uses

- Songs: `verified`/`corroborated`, active, with a gameplay year.
- Streamable: a Deezer track (preview URL refreshed on demand). Songs without a
  Deezer track can still be played if a YouTube preview clip was built for them
  (see §6) or after a successful Deezer gap repair (§4.1).
- The pool is deduplicated by normalized artist+title, Deezer id and ISRC *and* by
  song id, so one recording can never be dealt twice even if a catalog stores it
  under two spellings.
- Placement filter: a chart entry whose `chart_year` equals the gameplay year, its
  source is the chosen chart and its `rank` is within the chosen top N. Order-only
  lists (`de_number_ones`, `uk_top10_ranked`) have no rank and are never used as a
  year-end placement; when a catalog only has such lists the catalog card says so.
- Per-catalog year range: gameplay year between the card's From/To.

## 6. YouTube preview clips (fallback for songs without Deezer)

Some songs have no Deezer track at all. The plan for those:

1. **Discogs** (optional personal access token, `DISCOGS_PAT`) tries to identify
   the row (spelling, main artist, release sides such as "The Model / Computer
   Love") and suggests better Deezer search strings. It is used only after the
   normal Deezer search fails and never provides the year.
2. If the song is still unplayable, the console's per-song action **"Download
   preview clip"** (manual, never automatic) searches YouTube, downloads the audio
   with `yt-dlp`, analyses it and cuts a ~30 s excerpt into
   `data/clips/<database>/<song_id>.m4a`.

The excerpt picks a vocal-friendly part acoustically: 40 s windows in 4 s steps,
scored by energy in an approximate 300–3000 Hz band (zero-crossing based), level
steadiness, modulation and silence ratio. It prefers a dense, steady, text-heavy
part instead of an intro. Songs tagged instrumental prefer a calm, steady part.
Because no offline speech model is assumed, the excerpt may occasionally need
manual correction later.

API: `GET /api/clips/tools` (tool availability), `POST /api/songs/{id}/clip/search`
(candidate videos with scores), `POST /api/songs/{id}/clip`
(`{video_url?, start_s?, instrumental?}`, synchronous, ~30 s), `GET
/api/songs/{id}/clip` (audio; `?download=1`), `DELETE /api/songs/{id}/clip`. The
console's song dialog has the "Preview clip" section; a ready clip makes the song
playable (Deezer missing) and the game serves it through
`GET /api/game/preview/{token}/clip`.

Tools: `ffmpeg`/`ffprobe` (system) and `yt-dlp` (system binary or
`pip install 'slagersor[clips]'`). YouTube downloads are volatile (player
changes, SABR-only streams) and need a JavaScript runtime for yt-dlp; failures are
reported per song. Downloading copyrighted audio for public streaming needs a
legal review — see [03-song-collection.md §12](03-song-collection.md#12-legal-and-ethical-notes).
