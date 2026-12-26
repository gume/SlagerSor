# 01 – Concept and Game Rules

Status: agreed baseline for implementation. Anything marked **open question** needs a
decision from the product owner; recommended defaults are given.

## 1. Vision

SlágerSor turns a playlist into a party game. A 30-second clip is played. Nobody has to
name the song or pick a year from a list — the question is always the same:

> **Where does this song belong on the timeline?**

Each player owns a *line*: the songs they have already identified, ordered
chronologically. A correct placement wins the song and makes the line longer (and the
game harder). A wrong placement wins nothing.

The game is played on phones as a web app served by a self-hosted backend. It needs no
installation; it works with one shared phone, with everyone on their own phone, or with
no player phones at all (pen and paper / year cards). The backend also hosts the catalog
admin/collection console. **Play is always online:** the 30-second preview clips are
streamed from Deezer at play time. There are no offline packs, no airplane-mode play and
no downloaded audio library.

### Design pillars

1. **The music is the star.** Big play button, one clip, one decision. No song-title
   multiple choice, no clutter during listening.
2. **Fair by verified data.** Every playable song has a verified original release year.
   Deezer release dates are hints only — compilation and remaster dates are a known trap.
3. **Plays in any room.** From one phone on a table to twelve people with their own
   devices, with a paper fallback that needs no player devices.
4. **Same mechanic everywhere.** Every mode uses the same placement rule, so players
   learn one game.
5. **Phone first, desktop for maintenance.** Playing is portrait mobile UX; catalog
   administration and statistics are desktop-friendly.
6. **One live catalog, streamed previews.** Songs and fixes are served from one catalog
   database; clips are the official 30 s Deezer previews streamed on demand. Offline
   packs, embedded audio and local MP3 libraries are deliberately out of scope.

## 2. Audience and session

- Friends, family, parties, club/quiz nights; 2–8 players for Classic mode, up to 12 in
  Party mode.
- Age: general audience; knowledge of older music helps but is not required.
- Session length: 15–45 minutes. A round takes roughly 30–60 seconds.
- Content: Hungarian and international songs, multiple genres, selectable year range.
- UI languages: **multi-language** architecture (all strings externalised, locale files,
  localized labels); **Hungarian and English** ship in v1, further languages can be
  added by translation files without code changes. Song titles and artist names are
  shown as catalogued.

## 3. Core concepts

| Term | Meaning |
| --- | --- |
| **Song** | One specific recording with a verified **gameplay year**, a 30 s preview, and tags (scope, genres). |
| **Line** | A player's ascending sequence of known songs (year plus title/artist). |
| **Seed** | The starting song on every line. Its year is visible; it scores no point and is not counted in the target. |
| **Gap / slot** | One of the possible insertion positions in a line: before the first, between two, after the last song. |
| **Pool / deck** | The set of songs matching the game's filters. Songs are drawn without replacement. |
| **Round** | One song is played and placed. |
| **Lock** | A player confirms a gap. A locked placement cannot be changed. |
| **Reveal** | Artist, title and year are shown, placements are checked and scores updated. |
| **Host** | The device/person that controls the flow (always present; in single-phone mode the phone itself). |
| **Room** | A live game session identified by a short join code. |

## 4. The two core rules

### 4.1 Placement rule (inclusive sorted order)

Let a line contain years `y1 ≤ y2 ≤ … ≤ yk`. There are `k + 1` gaps. Putting a song with
year `Y` into gap `i` is **correct** if the resulting line is still sorted ascending:

- gap 0 (before everything): `Y ≤ y1`
- gap `i` between `y_i` and `y_{i+1}`: `y_i ≤ Y ≤ y_{i+1}`
- gap `k` (after everything): `yk ≤ Y`

Consequences, deliberately chosen:

- **Equal years are accepted on either side.** With line `1975, 1985`, a song from 1985
  is correct between the two songs *and* after 1985. A song from 1975 is correct before
  1975 *and* between 1975 and 1985.
- Duplicate years on a line are allowed. Display order among equal years is the order
  they were placed.
- A wrong placement never modifies the line.
- There is always a seed, so there is always at least one visible anchor year.

The UI shows the rule implicitly: gaps are offered between cards, and the year labels of
the neighbouring songs are visible. During reveal the app shows the true year and whether
the chosen gap was valid.

> No numeric year input, no tolerance window, no "within ±1 year". Placement on the line
> *is* the guess.

### 4.2 Year rule (what year is shown and played)

The gameplay year is the **year of first official public release of the specific
recording used for the played preview**, in any market.

- Reissues, remasters, "Best of" compilations and anniversary editions do **not** change
  the year.
- A re-recording (e.g. a 1995 re-recorded version of a 1980 song) is a different
  recording and uses its own first-release year. Covers are their own recordings too.
- Live versions are separate recordings; the catalog prefers the well-known studio
  recording unless a live version is deliberately curated.
- Only the year matters for play (not month/day), though the full date is stored as
  evidence.
- A song is playable only after verification against authoritative sources:
  **MusicBrainz** as the primary source, with a keyless second source (Wikidata linked
  by MusicBrainz id) or a manually reviewed source providing corroboration. If sources
  disagree it is `disputed` and excluded until a human resolves it. Details:
  [03-song-collection.md](03-song-collection.md).

## 5. Game modes

The implemented v0.1 single-phone game has two variants (doc
[06-party-game.md](06-party-game.md)): **SlágerLánc** (timeline chain: the shown year
moves forward, guess newer/older) and **SlágerSor** (the app only deals songs; the
players sort them on paper). The classic/party mode descriptions below remain the
long-term target.

### 5.1 Classic mode (Klasszikus mód)

Turn-based, exclusive, sharing one phone. **The active player is the only person who
places the song.**

- **Players:** 2–8 on one shared phone.
- **Target:** first player to collect **10** won songs (configurable 3–15). The seed does
  not count.
- **Start:** every player receives a face-up seed song from the pool (different songs;
  removed from the draw pile). Its year is visible to its owner. The seed is not scored.
- **Turn order:** random or chosen by the host; clockwise afterwards.

Turn sequence:

1. Handoff screen: "Pass the phone to *Name*". The previous player's screen is hidden.
2. The active player taps **Start round**. A song is drawn from the catalog on the server
   and its 30 s Deezer preview is streamed through the server audio proxy to this phone.
   The clip can be replayed any number of times; no timer by default (optional turn
   timer, default off).
3. The player's own line (seed + won songs, with years) is shown. The player taps a gap
   and confirms. Placement is locked.
4. Reveal: title, artist, year, chosen gap, result.
   - **Correct:** the song is appended to that player's line at the chosen gap and is
     worth 1 point.
   - **Wrong:** the song is discarded; no point, line unchanged.
5. If the player reached the target, the game ends immediately and they win. Otherwise
   the phone is passed to the next player.

**Deck exhaustion / tie:** the pool requirement below makes exhaustion practically
impossible in Classic mode. If it still happens (e.g. audio failures used replacements),
the player with the most won songs wins; if tied, the game is a shared win.

Not in v1: dedicated-device Classic mode (host playing audio, active player on own
phone). The room engine is designed so it can be added later.

### 5.2 Party mode

Every song is for everyone. All players place the same song on their own line; a correct
placement adds the year to that player's line.

- **Players:** 2–12 (shared-phone variant recommended up to 8).
- **Target:** first player to reach **7** won songs (configurable 3–12).
- **Seed:** one common seed song, drawn from the pool, shown with its year on every
  player's line. Not scored, removed from the draw pile.
- **Placement timer:** default **45 seconds** (20–120 s, or off). On single-phone
  pass-around it is per player; in dedicated mode it runs simultaneously for everyone.
  When it expires, players who have not locked get no point for the round.
- **Setup variants:** see section 6.

Round sequence:

1. The song starts on the host/shared phone (the only device that plays audio). Players
   who use phones choose a gap on their own line and lock it.
2. When everybody has locked — or the timer ends — the reveal happens simultaneously on
   all screens: title, artist, year, and each player's result.
3. Every player whose gap was valid adds the song to their line (+1 point). Others
   (wrong or not locked) gain nothing.
4. If exactly one player reaches the target, they win. If several reach it in the same
   round, play **sudden-death rounds**:
   - only the tied leaders can win; everyone else keeps playing for fun and statistics;
   - a round in which at least one tied leader is correct and at least one is wrong ends
     the game — the correct tied leaders win (shared if more than one);
   - if all tied leaders are correct or all are wrong, the tie continues.
5. If the pool runs out before a winner, the player(s) with the most won songs win
   (shared win on a tie).

## 6. Device setups

| Setup | Classic mode | Party mode |
| --- | --- | --- |
| **A. Single shared phone** | v1 – primary | v1 |
| **B. Dedicated host device + personal phones** | not in v1 | v1 – primary |
| **C. Host device + pen & paper / year cards** | not applicable | v1 |

All three setups run against the self-hosted backend; every round is served from the
catalog database and previews are streamed from Deezer. Exactly one device plays audio in
each round, so there is no echo and the "what was that song?" question is shared. Personal
phones stay silent.

### 6.1 Single shared phone

One phone runs the whole game session and talks to the game backend for the deck, secret
song, timers and scoring; no network connection between players' devices is needed
because there are no other devices.

- **Classic mode:** as in 5.1 — the phone is handed to the active player, their line is
  shown, the clip plays, they place the song.
- **Party mode (pass-around):**
  1. Round starts: the shared phone plays the clip. Everybody hears it.
  2. Handoff: "Pass the phone to *Name*". Each player, in a fixed order, sees only their
     own line, may replay the clip, picks a gap, and locks. After locking, the screen is
     cleared before the phone is passed on. Pending choices of other players are never
     shown. Per-player timer: 30 s by default (only runs while that player is placing).
  3. After the last player locks, the phone shows the shared reveal and all results, then
     the next round starts.
- Audio comes from the shared phone's speaker.

### 6.2 Dedicated host device + personal phones

A dedicated device (phone, tablet, laptop or TV browser) is the **host**. It plays the
songs and shows the join code / QR code and the reveal. Every player joins the same room
on their own phone and only sees their own line and placement controls.

Flow:

1. Host creates a Party room on the host device; settings are chosen on the host.
2. Host screen shows a join code and a QR code containing the join URL. Players enter a
   nickname once. No account and no app install; players just open the join URL in their
   phone browser.
3. Lobby shows who has joined. Host starts the game.
4. Round: host device loads and plays the clip and shows "Listening…" with a countdown
   and the number of locked-in players. It must **not** show title, artist or year
   before the reveal. Player phones show their line, gap buttons, a replay button only if
   audio is routed to them (default: silent), and a lock button.
5. All phones lock or the timer expires → server reveals simultaneously: title, artist,
   year, per-player correctness, updated lines and scores.
6. Next round starts from the host; reveal is automatic when all locked / timer ends.

All phones must be synchronized. The server is authoritative for the secret song, timer
deadline, locking and results; see the protocol in
[02-software-plan.md](02-software-plan.md). The host device can be any browser, not
necessarily a phone. Players may be in the same room (normal case) or remote with an
external voice call.

### 6.3 Host device + pen & paper / year cards

Like dedicated mode, but players use **no phones at all**. Only the host device is
needed. It plays the clip, keeps time, and reveals the answer. Players maintain their
lines on paper, with pens and printed year cards.

- **Material:** each player needs a way to keep an ordered line — either write
  titles/years on paper, or arrange year cards (the catalog's revealed years can be
  printed as cards in a later tool; any number cards or handwritten year slips work).
- **Starting anchor:** at game start the host screen shows the common seed song (title,
  artist, year). Every player copies it as the first entry of their line. In a
  cards-only variant they just need the seed's **year** written on a card; the host
  screen therefore always shows the year in large type at startup.
- **Round:** host plays the clip → countdown → players arrange/write their placement
  privately → host taps **Reveal** (or timer expires): title, artist and year are shown
  in large type, with a "place this year" hint. Players check themselves and add the
  song if correct. Host taps **Next round**.
- **Optional host scoreboard:** the host can register the players' names and, after each
  reveal, tap who was correct (+1). This gives the Party win condition and sudden-death
  handling on the host screen without players needing devices. If no roster is used, the
  host just runs rounds indefinitely (free play).
- **Statistics:** manual host taps are self-reported and therefore excluded from global
  song-difficulty statistics by default. A room setting "record manual results in
  statistics" can opt in; default off.

### 6.4 Streaming-only (no offline play)

All setups require the backend and an internet connection. The host/shared phone streams
the 30 s Deezer preview of the round's song through the backend audio proxy; the backend
refreshes expired preview URLs from the Deezer track id when needed.

- **No offline packs, no airplane-mode play, no embedded or downloaded audio library.**
  The earlier serverless/static PWA profile has been dropped.
- **No client-side statistics:** because every game runs online, attempts are recorded
  directly by the backend (section 9). There is no local statistics store.
- **Preview availability is part of playability:** a song without a working Deezer preview
  is not playable and never enters a deck. If streaming fails during a round, the
  audio-failure rule in section 10 applies (replace before any lock, abandon after a
  lock).
- **Catalog freshness:** curation changes take effect on the next round; nothing is
  frozen into a downloaded catalog.
- **Licensing:** previews are streamed from Deezer's official URLs as part of play; clips
  are never redistributed, bundled, embedded or offered as downloads. See
  [03-song-collection.md §12](03-song-collection.md#12-legal-and-ethical-notes) and
  [05-streaming-and-console.md](05-streaming-and-console.md).

What runs where:

| Capability | Full self-hosted instance |
| --- | --- |
| Classic, single phone | Yes (online) |
| Party, single phone | Yes (online) |
| Party, dedicated host + phones | Yes (online) |
| Party, host + paper | Yes (online) |
| Global statistics | Yes |
| Admin UI, collection CLI, audio proxy | Yes |
| Offline play / downloaded packs | No — deliberately not supported |

## 7. Game setup and content filters

Chosen by the host before the game (defaults in **bold**):

| Option | Values | Notes |
| --- | --- | --- |
| Mode | **Classic**, Party | Determines flow, target, timer defaults. |
| Setup | **Single phone**, Host + phones, Host + paper | Availability depends on mode (section 6). |
| Scope | **Both**, Hungarian bands, International bands | A song is either `hu` (Hungarian music scene) or `intl`; "Both" is the union. Hungarian means acts/bands of the Hungarian scene, regardless of the language they sing in. |
| Genres | **Any**, multi-select | Controlled tags, curated: Pop, Rock, Disco/Funk, Dance/Electronic, Hip-hop/Rap, R&B/Soul, Folk/World, Jazz/Blues, Metal, Classical/Film, Other. Multiple genres per song allowed. |
| Years | **1960–current year** | Inclusive from/to filter on the gameplay year. |
| Difficulty | **Any**, Easy, Medium, Hard | Uses the statistics tiers (requires enough attempts); unrated songs appear under Any only. Details in [04-statistics.md](04-statistics.md). |
| Only verified songs | **on, locked** | Only `verified` or `corroborated` songs with a working preview are eligible. Cannot be turned off in normal play. |
| Target | **10** (Classic) / **7** (Party) | 3–15 / 3–12. |
| Place timer | Classic: **off**; Party: **45 s** | 20–120 s or off; in shared-phone Party it is per player. |
| Host player / order | **random** | For Classic. |

Host may also configure things that are natural per setup (e.g. "silent personal
phones", always on; paper roster optional).

### 7.1 Pool size requirement

All songs are drawn without replacement from the filtered pool, including seeds.

- **Classic mode:** worst case before somebody reaches the target with `N` players is
  `N` seeds + `N × (target − 1)` misses + 1 winning song = **`N × target + 1`** songs.
  The game cannot start if the pool is smaller. Example: 8 players, target 10 → 81 songs.
- **Party mode:** each round uses one song. No finite worst-case guarantee exists (all
  players could keep failing), but the game needs at least `target` songs to be winnable.
  Recommended pool: at least `3 × target`; the setup screen warns below that. If the pool
  runs out, the game ends with the highest line winning (shared on a tie).

The setup screen always shows how many songs match the filters and why a start is
blocked if constraints are not met.

### 7.2 Deck rules

- Filters are fixed when the game starts; the draw pile is a random permutation of the
  matching pool.
- Seeds are drawn first and removed from the pile; they never appear as round songs.
- The same song never appears twice in one game.
- Song selection is logged with the game (server-side) for reproducibility; the draw
  seed is not exposed to clients before the game ends.
- **Audio failure:** if the clip cannot be loaded or played on the audio device *before
  any placement has been locked*, the host may replace the song. It returns to the
  bottom of the pile unused and a new song is drawn; no points, no statistics, no round
  counted. After a lock, a failed clip is handled as an abandoned round: no points, no
  statistics, new song.
- Hosts may abort a game; aborted games record no statistics for the unfinished round.

## 8. Player experience

### 8.1 Screen flow (common)

```
Home ── Create room ── Setup ── Lobby ── Round (listen → place) ── Reveal ── Scoreboard ── …
  └── Join room (code / QR link) ── Lobby ── Round (place) ── Reveal ── Scoreboard ── … ── Results
```

Key moments:

- **Home:** "Create game" and "Join game" (code), served by the backend; language switch.
- **Setup (host):** mode, setup, filters with live matching-song count, target, timer.
  Start disabled with a clear explanation when the pool is too small or the host lacks
  other setup requirements.
- **Lobby:** join code, QR, player list; host sees readiness; players wait for the host
  to start. Paper mode shows the seed song/year and briefing.
- **Listen / place:** one big play button (replay allowed), song hidden, line visible with
  gap buttons. The current selection is highlighted; **Confirm** locks it. After locking
  no changes. Timer bar is shown when a timer is active.
- **Reveal:** title, artist and year in large type; the chosen gap and the correct
  position; confetti-free, fast animation; updated lines and scores. In party mode a
  per-player result list.
- **Results:** winner, final lines, per-round summary; host can start a rematch with the
  same settings (new draw) or return to setup.
- **Tutorial:** three short illustrated cards on first visit (place between years, equal
  years are neighbours, seed is free). Skippable; available from Help.

### 8.2 Placement UI

- The line is rendered vertically, oldest at the top, with the year on every card.
- Between every two cards, and above the first / below the last, is a full-width
  **"Place here"** gap button. Tapping it selects that gap (clear visual and screen-reader
  state); a fixed bottom bar shows "Place [song] between 1979 and 1985" (or "before
  1979" / "after 2003") and **Confirm**.
- On phones, gaps are at least 44 px tall; the list scrolls; years stay legible without
  horizontal scrolling.
- Selection can be changed freely before confirming; after confirmation only reveal
  follows.
- Incorrect/disabled affordances, colors and animations must not be the only signal
  (icons + text + ARIA labels).

### 8.3 Audio

- Source: the 30-second Deezer preview of the canonical track, always streamed at play
  time. In the game the backend proxies the preview through an opaque, round-scoped URL
  so clients never see the Deezer URL or song metadata before reveal; the collection
  console plays the Deezer preview URL directly in an `<audio>` element. The backend
  refreshes expired preview URLs from the Deezer track id. There is no offline playback,
  embedded audio pack or downloaded audio library — see
  [05-streaming-and-console.md](05-streaming-and-console.md).
- Playback: one clip, auto-started from a user gesture (Start round / Play); replay
  button restarts from the beginning. No seeking, no skipping to identify. Playback
  stops at the end of the clip.
- Audio always plays on exactly one device: the shared phone, the host device, or (for
  future dedicated Classic) the active player's phone. Personal phones in dedicated
  Party mode are silent.
- A device volume/replay affordance is available during listening.
- The Screen Wake Lock API is used where supported to keep the host/active screen awake.

### 8.4 Accessibility and localisation

- Touch targets ≥ 44 px, WCAG AA contrast, scalable text, no information conveyed by
  colour alone, reduced-motion support.
- Countdowns are also conveyed numerically; locking gives haptic feedback where
  available and a visible state change.
- The game is inherently audio-based; a transcript/subtitle would spoil the question.
  Hearing-impaired players can play as the placer if someone else describes nothing —
  not a supported mode. This limitation is stated honestly.
- All UI strings live in translation files (`hu`, `en`); song titles/artists are shown as
  catalogued.

## 9. Winning, scoring and statistics (summary)

- Score = number of correctly placed round songs on your line. Seeds do not count.
- No speed bonus, no partial credit, no stealing, no penalties beyond gaining nothing.
- Every locked placement in a scored round is recorded anonymously (mode, gap context,
  correct/incorrect, response time) to compute song difficulty. Timeouts, disconnected
  players, seeds, aborted rounds and (by default) paper-mode manual taps are excluded.
- Difficulty tiers and the easy/hard flags are defined in
  [04-statistics.md](04-statistics.md); the host can filter the pool by tier.
- All statistics are stored and aggregated server-side; clients never hold authoritative
  statistics and there is no offline/local statistics store.

## 10. Edge cases and rulings

| Situation | Rule |
| --- | --- |
| Song year equals a neighbouring year | Both adjacent gaps are correct (inclusive rule). |
| Several songs share a year on a line | Allowed; all gaps that keep the line sorted are correct. |
| First song / empty line | Cannot happen: every player has a seed or common seed. |
| Wrong placement | No line change, no point; in Classic mode the turn passes to the next player. |
| Preview URL expired / missing | Backend re-fetches the track from Deezer by its track id and updates the preferred preview URL. If the preview is still unreachable before any lock, the host replaces the song. |
| No lock before timer ends | No point. Not counted as a song attempt in statistics; recorded separately as a timeout. |
| Seed accidentally drawn as round song | Impossible — seeds are removed from the pile. |
| Audio fails before any lock | Host replaces the song; no round, no points, no stats. A new song is drawn and the failed song returns to the bottom of the pile unused. |
| Audio fails after a lock | Abandoned round: no points, no stats, new song. |
| Network connection lost | The round cannot continue without the backend; clients show "Reconnecting…" and resume from the authoritative snapshot. If the round deadline passes, normal timeout rules apply. There is no offline fallback. |
| Timer expiry while nobody locked | No points, no placed attempts (each active player gets one timeout), song is consumed, next round. Paper mode shows the reveal automatically. |
| Pool exhausted | Classic: cannot happen when start rule is enforced. Party: game ends, most won songs wins, shared win on tie. |
| Several players reach target in Party | Sudden-death rounds among tied leaders (5.2). |
| Player disconnects (dedicated) | In a running round they count as not locked (no point). They may rejoin the same seat with their stored token while the game is active. Host may remove them in the lobby or mark them inactive. |
| Host disconnects (dedicated) | Room pauses (timers frozen at the next safe point) for up to 30 minutes; host resumes with the host token. No host migration in v1. Player phones show "Waiting for host". |
| Player joins after game start | Not allowed in v1 (reconnect with an existing seat only). |
| Host leaves / aborts | Game ends without results; unfinished round gives no stats. |
| Phone locked / browser backgrounded on a player device | WebSocket reconnects; snapshot restores state. If the timer expired meanwhile the placement counts as not locked. |
| Two taps on Confirm | First lock wins; later commands are ignored (idempotent). |
| Route/changing song later found disputed | Hidden from future draws immediately; current game reveal stands. |
| Paper-mode disagreement | Host ruling is final; host taps are self-reported. |
| Offensive/explicit preview | Not filtered in v1; explicit flag/filter is a future option. |
| Same title, different recordings | Separate catalog entries; the heard preview determines which one is played. |
| Rematch | Same settings, fresh random seeds and deck; previous game's songs may reappear in a new game. |

## 11. Non-goals for v1

- Accounts, profiles, friends, online matchmaking, chat, tournaments.
- Remote play with built-in voice/video (an external call is fine).
- Offline play, airplane mode, downloadable catalog/audio packs, embedded clips, local MP3
  libraries, service-worker app caching, peer-to-peer and other backend-less play, and
  local/client-side statistics.
- Public redistribution or bundling of preview audio clips.
- In-game purchases, ads, subscriptions, monetisation.
- Official questions/cards or affiliation with any commercial timeline game.
- Importing arbitrary user audio into the shared catalog, full-length streaming, or
  downloading full tracks.
- Cheat-proofing against people looking at each other's phones or searching the web —
  this is a social party game; the server only prevents accidental early disclosure in
  the data it sends.

## 12. Future ideas (not committed)

- Dedicated-device Classic mode; team play; "guess the year" numeric variant as a
  separate mode; themed/decade deck presets; artist/theme curated collections; optional
  anonymous shareable result cards; richer difficulty model (player skill + line-context
  adjusted); printable year-card generator for paper mode; community translations.

## 13. Decisions confirmed and open points

Confirmed by the product owner (2026-12):

- **Name:** Classic mode / Klasszikus mód; Party mode / Party mód.
- **Languages:** multi-language architecture; Hungarian + English first.
- **Catalog DB:** SQLite.
- **No Discogs token required:** year verification uses MusicBrainz + keyless sources
  (Wikidata / manual review). A **personal Discogs token** (`DISCOGS_PAT`, free
  account) is optional and is used only to *identify* songs for the search / YouTube
  fallback, never to set the year. **LLM-based checking** (planned, doc 06 §7) is
  likewise opt-in: it needs an operator-provided key and endpoint and only reviews a
  candidate, a human still confirms.
- **Streaming-only, online play:** no offline play, no airplane mode, no downloadable or
  embedded audio packs. Every clip is the 30 s Deezer preview streamed at play time.
- **Web UI:** mobile-first web app served by FastAPI with plain HTML/CSS/JS assets; no
  React/Node build step, no offline PWA/service worker. The collection console uses the
  same approach with EN/HU toggle and dark/light theme.

Recommended defaults still open for confirmation (used unless changed):

1. **Default targets:** Classic 10, Party 7 — keep? (Recommended: yes.)
2. **Scope of v1:** all three Party setups plus single-phone Classic, in the milestone
   order of the software plan? (Recommended: yes.)
3. **Paper-mode scoreboard:** optional host roster with manual correct/incorrect taps, or
   purely free play? (Recommended: optional roster; no stats unless explicitly enabled.)
4. **Catalog size for first playable:** 100 verified Hungarian + 100 verified
   international songs as the initial target, then grow via presets. (Recommended: yes.)
5. **Admin authentication:** single admin password for the console and admin API before
   the game backend is exposed publicly (planned phase 2 of
   [02-software-plan.md](02-software-plan.md)).
