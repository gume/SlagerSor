# 06 – Single-phone party game

Status: implemented (v0.1 playground) for the game itself; the verification / media
pipeline in §7 is **concept only** (Discogs, YouTube links, LLM check). One phone on
the table, everyone around it; it is the primary target platform (mobile browsers).
The game reuses the collected catalogs from
[03-song-collection.md](03-song-collection.md); audio is streamed.
Related concepts: [01-concept.md](01-concept.md) §3–§8.

URL: `http://<host>:8765/play` (the console links to it from its top bar). The
console itself stays at `/`.

## 1. What the game is

A "one phone + paper" game with **two variants** (chosen after the databases):

| Variant | Idea | Round | Scoring |
| --- | --- | --- | --- |
| **SlágerLánc** | Timeline chain: the previous song's year is shown, you guess whether the secret song is **newer** or **older**; after the guess that song becomes the next reference. | Play, compare to the shown year, ▲ Newer / ▼ Older (optional exact-date correction), reveal with details. | You (correct guesses) : Computer (wrong ones). |
| **SlágerSor** | Sorting game: the app only **deals songs**. Everybody writes them in sorted order on their own paper — nobody enters a guess. | Play, everybody places it on paper, reveal artist + year, next song. | No score; the papers are compared at the end. |

Both play one secret song per round (30 s preview) from the merged catalog pool,
never twice in the same game.

- Chart years and Deezer release dates are only a *scene filter / hint*; the gameplay
  year is the catalog's verified year (MusicBrainz/Wikidata, see concept §4.2).
- **Multi-phone play** (each player with their own phone and an online line) is
  planned only: concept §6.2/§5 and the `README` status table; it is not implemented.

## 2. Setup flow – three sequential screens

The setup is a wizard; each screen is full-width on a phone, with Back/Next at the
bottom. Reloading resumes at the same step (or in the running game); nothing is sent
to the server until “Start”.

### 2.1 Screen 1 – Sources

- **Databases**: one card per discovered catalog (see §2.2).
- **Extras** (a general section, more options can be added later):
  - **Music scene**: Hungarian / international (union when both are checked).
  - **Which songs? (verification)**: **Confirmed year** (verified / corroborated,
    default) and **Disputed** (sources disagree, the year is uncertain — off by
    default). Unverified songs have no trustworthy year and are never offered.

At least one database, one scene and one song type are required to continue.

### 2.2 Database cards

- checkbox: put the catalog in the game (several can be combined);
- name, chart title(s) and content version, e.g. "Billboard Year-End Hot 100"
  `v20261226` (date of the newest catalog update);
- stats: songs · playable · year span of playable songs, plus how many of the chosen
  selection come from this catalog;
- **Placements**: the year-end chart(s) inside that catalog (multi-select). Catalogs
  whose list is only *ordered* (German number-one hits by weeks at #1, UK top-ten
  table) have no year-end ranks and are marked as such; for those every playable
  song is used. Catalogs without any chart entries (the hand-curated "Own catalog")
  can still be used: the card says so and the game draws every playable song of that
  catalog.
- **Top**: any place, top 50 / 20 / 10 / 5 / 3 *within the chosen charts*;
- **From / To year**: the gameplay-year range for that catalog (defaults to the
  catalog's own playable span).

Songs that appear in several chosen catalogs are merged (normalized artist+title,
Deezer id, ISRC — and by song id) so the same recording never leaves the deck twice;
the placements of all copies are combined.

### 2.3 Screen 2 – Variant

Two cards: **SlágerLánc** and **SlágerSor** (see §1). The choice only affects screen 3
and the round flow.

### 2.4 Screen 3 – Settings (per variant)

**SlágerLánc**

- **Where does it start?** The starting song (seed): a random song, or a random song
  from a chosen year. It is shown with its year, starts the chain and scores nothing.
- There is nothing else to configure: **the reference always moves forward**. Round 1
  compares to the starting song's year; after the guess the revealed song's exact date
  becomes the reference for the next round, and so on. (Earlier builds offered other
  anchor strategies and a "reset to the lower year" mode; they were removed because
  they only confused the setup — the moving chain *is* the variant.)
- The player can refine the reference to a full date before answering ("I know the
  exact release date"): the newer/older answer is then checked against that date.

**SlágerSor**

- **What is random?**
  - *The song is fully random*: the whole pool is shuffled.
  - *The app picks a year, then a random song from it*: the app chooses a year at
    random, deals a random song of that year, then another year, and so on. A year
    never repeats as a block and no song is dealt twice. **The player never picks the
    year** — the app always chooses it.
- **Reveal the year after each song** (default on): the group needs the year to put
  the song on their paper. Off only hides the year in the reveal (the round list
  shows “—”).
- No reference date, no newer/older answers and no score in this variant.

**Both variants**: **Rounds** 5 / 10 / 15 / 20, the pool summary (“N playable songs
match · years …”) and **Start game** (disabled when the pool is empty or the database
year ranges are invalid).

## 3. Round screen – SlágerLánc

1. Big play button (30 s clip, replay allowed). The clip URL is delivered through an
   opaque token and refreshed from Deezer whenever needed, so expired links never
   block the game.
2. The reference is shown large ("Compare to 1975. jún."), plus the optional exact-date
   correction (year / month / day).
3. **▲ Newer / ▼ Older**, one tap. A rare date-challenge round instead asks for the
   year of a song whose release date is known to the day.
4. **Reveal details** (always shown immediately after answering):
   - artist, title, gameplay year and the exact stored date;
   - the reference the answer was compared to and what was chosen;
   - the **correct answer** in words: “The song IS newer than the shown year.” /
     “The song is older than the shown year.” / “Same year as shown” (a tie counts as
     wrong, the game avoids ties when possible);
   - the song's **chart placements** (source, year, rank).
5. **Next song** (or **See results** after the last round).

The active round keeps its stage when the page is reloaded; the session lives in
`data/game/sessions.db`, so a server restart does not lose the game.

### 3.1 Round types

- **Newer/older** (normal): compare the secret song with the reference date.
- **Date challenge** (rare, only for songs with a known month/day): the reference is
  hidden and the player enters the year.

### 3.2 Round screen – SlágerSor

1. Big play button (replay allowed; the clip features an opaque token).
2. "Write the song and year onto your paper list in sorted order."
3. **Reveal and continue** – shows artist, title and (if enabled) the year, then the
   next song starts. After the last song the round list is shown for the paper
   comparison; **Play again** deals a fresh deck with the same settings.

## 4. HTTP API (prefix `/api/game`)

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/meta` | Discovered catalogs (`status`, `version`, overview: song/playable/charted counts and per-status counts, year span, per-chart sources with year spans and entry counts), scene labels, song-status labels, source labels (bilingual). |
| POST | `/setup` | Pool preview for a setup body; `?all_playable=1` ignores the years/top rules (used for the per-card "N songs in the game"). |
| POST | `/sessions` | Create a game. Body: `kind` (`chain` default, `sort`), `databases[]`, `database_years{name:{from,to}}`, `scopes[]`, `statuses[]` (`verified`/`corroborated`/`disputed`), `charts[{source,top}]`, `chart_year_ranges{source:{from,to}}`, `rounds`, `seed_mode` (`random`/`year`), `seed_year` (chain) and `deal_mode` (`random`/`in_year`), `reveal_years` (sort). |
| GET | `/sessions` | Recent games. |
| GET | `/sessions/{id}` | Session state (no secret metadata; only the active round exposes an opaque `token` + the reference). |
| POST | `/sessions/{id}/round` | Start the next round. |
| POST | `/sessions/{id}/guess` | Chain only (400 for sort games). `{side: newer\|older, guess_year?, guess_month?, guess_day?}`; `{year}` on a date-challenge round. |
| POST | `/sessions/{id}/reveal` | Reveal the round. In a chain game without a guess it counts as a wrong guess; in a sort game it is the normal "reveal and continue" step (neutral). |
| POST | `/sessions/{id}/finish` | End the game, compute the result. |
| POST | `/sessions/{id}/replay` | Rematch with the same settings (fresh deck). |
| GET | `/preview/{token}` | Resolve an opaque token to a fresh Deezer preview URL (or the URL of a ready preview clip). |
| POST | `/deezer-gaps/scan` | Count songs without a Deezer track (`{database?}`). |
| POST | `/deezer-gaps/repair` | Retry the staged Deezer search (`{database?, limit?}`); with `limit` it runs synchronously, otherwise as a `deezer_gaps` job. |

Background collection jobs activate a console database, so the game holds the shared
state lock while it reads catalogs and writes its session; database switches and jobs
wait for it. The game never changes the active console database.

### 4.1 Deezer gaps (songs without a Deezer link)

`/deezer-gaps/scan` reports how many songs of a catalog (the active one by default)
have no Deezer track and how many were already tried. `/deezer-gaps/repair` runs the
staged Deezer search again (`find_deezer_match`: full credit → cleaned → loose →
title-only → Discogs suggestion) for the songs that were never checked, writes the
found track into the catalog (preferred if the song had none) and records failures in
the shared global song index so a later run does not repeat them. The console's
“Find missing Deezer links” card shows the counts and starts the background repair.

## 5. Catalog data the game uses

- Songs: active, with a gameplay year and a status in the chosen set
  (`verified`/`corroborated` by default, `disputed` optional).
- Streamable: a Deezer track (preview URL refreshed on demand). Songs without a Deezer
  track can still be played if a YouTube preview clip was built for them (§6) or after
  a successful Deezer gap repair (§4.1).
- The pool is deduplicated by normalized artist+title, Deezer id, ISRC *and* by song
  id, so one recording is never dealt twice.
- Placement filter: a chart entry whose `chart_year` equals the gameplay year, whose
  source is the chosen chart and whose `rank` is within the chosen top N. Order-only
  lists (`de_number_ones`, `uk_top10_ranked`) have no rank and are never used as a
  year-end placement; when a catalog only has such lists the catalog card says so.
- Per-catalog year range: gameplay year between the card's From/To.

## 6. YouTube preview clips (fallback for songs without Deezer)

Some songs have no Deezer track at all. The implemented path for those:

1. **Discogs** (optional personal access token, `DISCOGS_PAT`) tries to identify the
   row (spelling, main artist, release sides such as "The Model / Computer Love") and
   suggests better Deezer search strings. It is used only after the normal Deezer
   search fails and never provides the year.
2. If the song is still unplayable, the console's per-song action **"Download preview
   clip"** (manual, never automatic) searches YouTube, downloads the audio with
   `yt-dlp`, analyses it and cuts a ~30 s excerpt into
   `data/clips/<database>/<song_id>.m4a`.

The excerpt picks a vocal-friendly part acoustically: 40 s windows in 4 s steps,
scored by energy in an approximate 300–3000 Hz band (zero-crossing based), level
steadiness, modulation and silence ratio. It prefers a dense, steady part instead of
an intro. Songs tagged instrumental prefer a calm, steady part. Because no offline
speech model is assumed, the excerpt may occasionally need manual correction later.

API: `GET /api/clips/tools` (tool availability), `POST /api/songs/{id}/clip/search`
(candidate videos with scores), `POST /api/songs/{id}/clip`
(`{video_url?, start_s?, instrumental?}`, synchronous, ~30 s), `GET
/api/clips/{id}` (audio, whole-file 200 / real sub-range 206; `?download=1`),
`DELETE /api/songs/{id}/clip`. The
console's song dialog has the "Preview clip" section; a ready clip makes the song
playable (Deezer missing) and the game serves it through
`GET /api/game/preview/{token}/clip`.

A **ready clip counts as playable audio**: song items expose `stream_url`
(`/api/clips/{id}`) while `preview_url` stays empty (there is no Deezer track), and the
console player plays the clip without trying to refresh a Deezer link. An identified but
not yet built clip is shown as a `candidate` badge (not playable). YouTube video titles
are stored as the video's own title (never the URL).

Tools: `ffmpeg`/`ffprobe` (system) and `yt-dlp` (system binary or
`pip install 'slagersor[clips]'`). YouTube downloads are volatile (player changes,
SABR-only streams) and need a **JavaScript runtime** (node/deno/bun) for yt-dlp; the clip
builder adds the usual node install locations to `PATH` and retries once, so a service
started without a login shell (systemd) still works. When YouTube refuses the media URL
(“HTTP 403” / “the page needs to be reloaded”) the error message now says so; retrying
later usually helps. Failures are reported per song. Downloading copyrighted audio for public streaming needs a legal review — see
[03-song-collection.md §12](03-song-collection.md#12-legal-and-ethical-notes).

## 7. Planned: Discogs / YouTube / LLM verification pipeline (concept)

**Status: concept only — not implemented.** Nothing in this section runs today; the
existing code paths stay as described in §5–§6 (Deezer first, Discogs only as a last
search hint, manual clip downloads). The section records the intended design so the
pieces can be built step by step.

### 7.1 Goal

For every song that has no Deezer preview (the "no data, only metadata" case), build a
reproducible chain of evidence and a playable 30 s clip, and let a human (plus an LLM)
confirm the identification before the song enters the game pool:

```
chart row ─ Discogs release ─ YouTube video(s) ─ LLM check ─ excerpt ─ playable clip
```

- Discogs is the **identity** source: it maps a chart row to a concrete release/master
  (artist credit, title spelling, release year, tracklist, country, formats).
- YouTube provides **audio**: the Discogs identification is turned into a search
  (artist + title, "official audio"/topic channels first) and a candidate video list.
- The LLM is a **reviewer**, never the authority: it compares the Discogs data, the
  video title/description and (optionally) the transcript with the chart row, and
  returns a confidence + reasons. A human still confirms the final pick.

### 7.2 Discogs (already partially used)

- Personal access token (`DISCOGS_PAT`, free account, ~60 req/min), cached on disk,
  rate-limited (1.1 s), User-Agent set. No year authority: the gameplay year stays
  MusicBrainz/Wikidata or a manual lock.
- Search hierarchy: `/database/search?q=…&type=release` → best match by
  title/artist similarity → `/releases/{id}` for artists and tracklist.
- Used for: alternative Deezer search strings (already), the Discogs release page URL
  in the song dialog (planned), and the YouTube search query (planned: the official
  artist credit, not the chart's editorial one).
- Ambiguity rules: same title + different artist, compilations/tributes, and
  re-recordings are flagged instead of guessed.

### 7.3 YouTube (from the Discogs identification)

- The search uses the Discogs artist/title; candidate scoring currently prefers
  official/topic channels and penalises karaoke/cover/live/remix/reaction videos.
- Each candidate gets: video id, channel, duration, view count, score, and the
  Discogs release it was searched for. The planned flow stores the **link** (YouTube
  URL + Discogs release id) on the song, not just the audio.
- Long-term playback uses the server-side excerpt (see below) so players never see
  the YouTube URL; a maintained embed/link is kept for attribution only.

### 7.4 LLM check (needs key + LLM access)

- **Configuration**: an LLM endpoint + key (provided by the operator, e.g. an API base
  URL, model name and key in `.env`; never committed). One provider abstraction so a
  local model can be swapped in. Each check costs a request, so it is opt-in, cached
  and rate-limited (per song, not per round).
- **Input** (kept small and auditable): the chart row (year, artist, title, chart,
  rank), the Discogs release (artists, title, year, country, formats), and 1–5
  YouTube candidates (title, channel, duration). Optionally a speech transcript of a
  short excerpt when a speech-to-text model is available.
- **Task**: “Which candidate is the recording described by the chart row? Answer with
  JSON: `{choice, confidence, reason, year_evidence}`.” The prompt forbids inventing
  facts and requires quoting the fields it used.
- **Output**: stored next to the song (evidence row `source = "llm"`, provider/model,
  prompt hash, result JSON) so it is reproducible; the LLM answer is never trusted
  blindly — low confidence or a disagreement with Discogs/MusicBrainz flags the song
  for a human.
- **Use in the catalog**: LLM results can (a) pick the clip source, (b) suggest a
  Discogs release URL as a *manual* evidence candidate, and (c) propose lyrics/title
  normalisation. They cannot set `verified`/`corroborated` years by themselves; that
  keeps the concept §4.2 rule (“authoritative sources, human confirmation”) intact.

### 7.5 Server-side excerpt (30 s, with lyric content when possible)

- Download (yt-dlp) → decode (ffmpeg) → analysis → cut (~30 s) → store in
  `data/clips/<database>/<song_id>.m4a` (implemented today with an acoustic
  vocal-density heuristic; see §6).
- Planned improvement: when a speech-to-text model is configured, the excerpt is
  chosen by **where words are actually sung** (highest speech density in the
  transcript, avoiding long instrumental passages), falling back to the acoustic
  heuristic. Instrumental songs keep the calm-section rule.
- The clip is served as `audio/mp4` through the opaque game token; the file never
  leaves the server except to the player's browser.

### 7.5a Identify applies the year

“Identify (Discogs → YouTube → LLM)” is not only about the clip: the LLM is asked for the
first official release year (and date, when known) together with its chosen candidate,
preferring the Discogs release / video description and falling back to its own knowledge
(lower confidence, stated in the reason). When a year is found with confidence ≥ 0.6 — or
the Discogs release itself is dated — it is **applied to the song as a locked manual
decision**: `year`, `year_date`, status `verified` (the normal enrichment can later promote
it to corroborated), plus a `manual` evidence row and a `second:LLM <model>` row with the
video/release URL and the model's reasoning. A locked year is never overwritten. The API
can keep it informational with `POST /api/songs/{id}/identify {"apply_year": false}`.
Year sources, in order: the LLM's explicit year → the Discogs release year → (when the
candidate choice is confident but no year came back) the LLM dating its own identification
(“LLM knowledge”, second call) → a MusicBrainz search of the identified recording (stored as
regular `musicbrainz` evidence, not a manual lock). Low-confidence answers never apply a
year; an existing lock is never overwritten. Live examples: *Csak egy tánc volt* → 1967
(video), *Carolina* → 1974 (Discogs), both locked and playable with their clips.

### 7.5b Second source without Deezer/MusicBrainz

When neither Deezer nor MusicBrainz has the song, any reviewer-cited source can verify
the year: the console's manual override stores the source name (`second:<name>`), its
URL and a note, and `POST /api/songs/{id}/second-source` adds the same evidence row
without changing the year (for documenting a source next to a manual decision). Only a
manual override (`year_locked`) makes the year playable.

### 7.6 Operator flow (planned UI)

In the console, a song without a Deezer preview shows one card:

1. **Find on Discogs** → release candidates with links.
2. **Search YouTube with the Discogs credit** → scored candidates with links.
3. **Ask the LLM to pick** (when a key is configured) → result + confidence.
4. **Build clip** (existing action) → audition → *Approve* (song becomes playable).

Every step is optional and manual; auto-approval is deliberately out of scope until
the precision is measured on a labelled sample.

### 7.7 Open questions

- Which LLM provider/model and quota (the operator provides the key and endpoint).
- Whether to send short audio (or transcripts) to a remote LLM — privacy/licensing.
- Legal review of YouTube-sourced clips before public release (already noted in §6).
- Cost control: batch checks per catalog, cache prompts/results, skip songs that
  already have a Deezer preview.
