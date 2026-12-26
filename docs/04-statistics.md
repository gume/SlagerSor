# 04 – Statistics and Difficulty

Status: plan. Defines what the game records, how "easy" and "hard" songs are computed,
privacy rules, admin views and tests. Schema lives in
[02-software-plan.md §5.2](02-software-plan.md#52-statistics).

## 1. Purpose

The game should learn which songs are easy or hard to place, so the host can:

- see which songs are reliably recognized (good for casual games) and which are obscure
  or ambiguous (good for experts, or candidates for review);
- filter the pool by difficulty;
- spot songs with bad data: if a supposedly famous song is almost always missed, its
  year or audio might be wrong.

Statistics never change a score in a running game. They are aggregate, anonymous and
computed per song.

## 2. What is recorded

**One attempt = one committed placement of a round song by one player in a scored round.**

Recorded at reveal in the same transaction as the score update:

| Field | Meaning |
| --- | --- |
| `event_key` | Idempotency key `{game_uuid}:{round}:{seat}`; unique on the backend (`{local_game_uuid}:{round}:{seat}` in the offline IndexedDB store). |
| `song_id`, `mode` | Which song, `classic` or `party`. |
| `correct` | Whether the locked gap was valid (computed by the server). |
| `placement_lower_year`, `placement_upper_year` | Years adjacent to the chosen gap (`null` for before-first / after-last). Useful later for detecting "off by one decade" patterns. |
| `line_length`, `gap_index`, `gap_count` | Context of the attempt. An attempt in a 1-song line is trivially easier than in a 9-song line. |
| `response_ms` | Time from the player's placement window start (handoff dismissed / round start) to lock; nullable. |
| `player_ref` | Optional random UUID generated in the browser and stored locally. Not linked to a name or account; used only for future skill modelling. |
| `created_at` | Server UTC timestamp. |

Aggregates updated in the same transaction:

- `song_stats`: `attempts`, `correct`, `timeouts`, `aborted_audio_failures`,
  `response_ms_sum`, `last_attempted_at`.
- `song_mode_stats`: same counters split by `mode`.

**Not recorded as attempts (excluded from accuracy):**

- Seeds, replaced songs (audio failed before any lock) and aborted rounds.
- Timeouts / no lock / disconnected players: counted in `timeouts`, not in `attempts`.
  Rationale: a ringing phone or a disconnect says nothing about the song's difficulty.
- Paper-mode manual host taps by default (self-reported); only if the host explicitly
  enables "record manual results in statistics" for the room do they count. Even then
  they are marked with the mode and included; there is no separate flag in v1.
- Free-play/no-roster paper rounds (host does not mark anybody → nothing to record).
- Duplicate reveals / repeated commands (idempotency key prevents double counting).

Attempts are written only for finished scored rounds. An interrupted round after locks
are in but before reveal records nothing.

## 3. Metrics

For each song, over all recorded attempts (`n = attempts`, `c = correct`):

- **Raw accuracy:** `acc = c / n` (shown only alongside `n`).
- **Smoothed accuracy (Beta prior):**

  `acc_smooth = (c + α) / (n + 2α)`, with `α = 2` (prior mean 0.5, prior strength 4).

- **Difficulty index:** `D = 1 − acc_smooth`, from 0 (very easy) to 1 (very hard).
  Undefined/0 attempts → `acc_smooth = 0.5`, `D = 0.5`, tier `unrated`.
- **Easy/Hard tiers** only when `n ≥ 10` (minimum sample size):

  | Tier | Rule |
  | --- | --- |
  | `easy` | `n ≥ 10` and `acc_smooth ≥ 0.70` |
  | `medium` | `n ≥ 10` and `0.40 ≤ acc_smooth < 0.70` |
  | `hard` | `n ≥ 10` and `acc_smooth < 0.40` |
  | `unrated` | `n < 10` |

Why smoothing: one lucky correct answer must not make a song "hard", and one miss must
not make it "easy". Examples (α = 2):

| c / n | raw | smoothed | tier at n≥10 |
| --- | --- | --- | --- |
| 10 / 10 | 1.00 | 12/14 = 0.857 | easy |
| 8 / 10 | 0.80 | 10/14 = 0.714 | easy |
| 7 / 10 | 0.70 | 9/14 = 0.643 | medium |
| 5 / 10 | 0.50 | 7/14 = 0.500 | medium |
| 2 / 10 | 0.20 | 4/14 = 0.286 | hard |
| 1 / 1 | 1.00 | 3/6 = 0.500 | unrated |
| 0 / 9 | 0.00 | 2/13 = 0.154 | unrated (n < 10) |
| 0 / 15 | 0.00 | 2/19 = 0.105 | hard |

Additional unranked signals shown in admin:

- **Timeout ratio** `timeouts / (attempts + timeouts)` — context only; timeouts are not
  part of accuracy.
- `avg_response_ms = response_ms_sum / attempts`.
- `avg_line_length = mean(line_length)` for attempts — tells whether accuracy was earned
  on short or long lines.

`α = 2`, minimum `n = 10`, tier thresholds 0.70 / 0.40 are configuration constants in one
module and may be tuned; if tuned, document the change and bump a `stats_version` in
reports (stored values `attempts/correct` never change, only derived tiers).

### 3.1 Context caveat

Placement difficulty depends on the line: a gap between 1979 and 1981 is much tighter
than "after 1965" on a 2-song line. Accuracy mixes all contexts, and early-game attempts
on a growing line average out. For v1:

- Difficulty is a simple, transparent, pooled accuracy — good enough to sort songs into
  easy/medium/hard and to flag suspicious cases.
- The event log keeps `line_length`, gap years and `player_ref` so a future version can
  fit a proper model (Rasch/Item Response Theory or Elo for songs and players, or
  accuracy conditioned on gap width). That is **not** v1; see §8.

### 3.2 Per-mode and per-setup views

- The default difficulty uses all modes pooled (`song_stats`).
- Admin can show a `classic` vs `party` breakdown from `song_mode_stats`. Once a mode has
  enough attempts, a notable gap (e.g. Party much easier because people hear guesses) is
  visible but not used for filters in v1.
- Device setup is not part of the per-song aggregate; single-phone vs dedicated
  differences are absorbed in mode/paper exclusions.

### 3.3 Offline / static-profile statistics

The static PWA (no backend, doc 05) uses the **same formulas and event rules**, stored
locally:

- Each downloaded pack may carry a build-time snapshot per song: `attempts`, `correct`
  (global server stats at export; optional). The pack's `tier` if present is ignored and
  recomputed from counts.
- Local play appends events to an IndexedDB `attempts` store (same fields as the backend
  event log except server ids; keyed by local game/round/seat) and updates local
  counters per song id: `local_attempts`, `local_correct`, `local_timeouts`,
  `response_ms_sum`.
- Displayed metrics combine snapshot + local counts:
  `n = snapshot.attempts + local_attempts`, `c = snapshot.correct + local_correct`, then
  the same smoothing/tier table and minimum sample size apply. If there is no snapshot,
  snapshot counts are zero and songs start as `unrated`.
- Local stats are never uploaded. Clearing site data resets local counters (the snapshot
  returns on pack re-download). Songs whose id is no longer in an active pack are ignored
  (and may be pruned).
- Mode split (`classic`/`party`) is kept locally too, so the admin-style per-mode view can
  exist in a local "My stats" screen later; the difficulty filter uses pooled counts.
- Seeds, timeouts, audio replacements, aborted rounds and default paper self-reports are
  excluded exactly as on the backend. Local events are idempotent by game/round/seat key.

## 4. Flags for the catalog maintainer

Computed on the fly in admin reports (not stored):

- **Very hard candidate:** `n ≥ 20` and `acc_smooth < 0.30`.
- **Very easy candidate:** `n ≥ 20` and `acc_smooth > 0.85`.
- **Suspicious data candidate:** a song that passes the "well-known" check (e.g. placed
  in a mainstream preset or high play count, editable later) but is `hard` with `n ≥ 20`
  — prompt admin to re-check year/audio, not auto-change anything.
- **High timeout rate:** `timeouts ≥ 10` and `timeouts / (attempts + timeouts) > 0.5`
  — possibly connection/UI issue or a very long line; context only.
- **Unrated but often skipped?** No: skipped/timeouts are excluded; songs with many
  timeouts and few attempts are shown in a separate "needs attention" list.

The flag thresholds are heuristics, not gameplay truth.

## 5. How difficulty is used in the game

- Setup filter **Difficulty**: `Any` (default) / `Easy` / `Medium` / `Hard`.
  `Easy/Medium/Hard` include only songs with that tier (`n ≥ 10`); `unrated` songs are
  included only under `Any`. The live pool count on the setup screen reflects this.
- The filter is applied before the pool-size check and deck shuffle.
- Because song accuracy depends on the line (and popular "easy" songs get selected more
  often under a difficulty filter), treat tier filters as a convenience, not a ranking.
- Reveal screen: optionally show a small difficulty badge (e.g. "Hard · 41% correct,
  38 plays") once `n ≥ 10`. Proposal: show it in v1 only after reveal; it never affects
  scoring. If it distracts, it can be hidden behind an info tap.
- In admin, difficulty filters combine with scope/genre/year for catalog curation.

## 6. Privacy and trust

- No accounts, no IPs, no device fingerprints in statistics. `player_ref` is a random
  UUID stored in the browser's localStorage; it is optional and can be cleared with site
  data. Aggregate tables do not need it; the event log keeps it only for future skill
  modelling.
- Stats are aggregate and anonymous; no individual leaderboards in v1.
- Nicknames live only in room/game history; analytics-style per-player profiles are out
  of scope.
- Paper-mode self-reported results are excluded by default so host bias or
  misunderstanding does not pollute song difficulty.
- Retention proposal: raw `attempts` 180 days (then pruned, aggregates remain); game
  history 12 months (configurable). Pruning command in admin/CLI later.
- All statistics endpoints are admin-only. Players see only their own result during
  reveal and optional difficulty badge.
- **Offline/static play:** all statistics stay in the device's IndexedDB; nothing is
  sent over the network. Pack snapshots contain no personal data (only aggregate song
  counts). A future opt-in anonymous sync is not part of v1.

## 7. Backend and admin details

**Write path:** `stats.record_round(results)` called inside the reveal transition for
scored rounds. For each committed result:

```text
BEGIN IMMEDIATE
  INSERT INTO attempts (... event_key ...) ON CONFLICT(event_key) DO NOTHING
  if inserted:
    UPSERT song_stats SET attempts += 1, correct += ?, response_ms_sum += ?, ...
    UPSERT song_mode_stats (song_id, mode) ...
COMMIT
```

Timeouts update only `timeouts` counters (keyed per round/seat so repeated expiry
handlers cannot double count; the engine transition itself is idempotent).

**Computation helper (single source):**

```python
def difficulty(attempts: int, correct: int) -> dict:
    alpha = 2.0
    n, c = attempts, correct
    acc_raw = c / n if n else None
    acc_smooth = (c + alpha) / (n + 2 * alpha)
    if n < 10:
        tier = "unrated"
    elif acc_smooth >= 0.70:
        tier = "easy"
    elif acc_smooth >= 0.40:
        tier = "medium"
    else:
        tier = "hard"
    return {"attempts": n, "correct": c, "acc_raw": acc_raw,
            "acc_smooth": acc_smooth, "difficulty": 1 - acc_smooth, "tier": tier}
```

Used by admin stats endpoints, export, reveal badge and deck filter. Deck queries can
also express the tier condition in SQL (`(correct + 2.0) / (attempts + 4.0) >= 0.70 AND
attempts >= 10`).

**Admin endpoints** (see doc 02 §6.4):

- `GET /api/admin/stats/summary` – total attempts, correct rate, plays by mode, songs
  rated/easy/medium/hard, attempts last 7/30 days, top attempts.
- `GET /api/admin/stats/songs?sort=difficulty|attempts|correct|year&tier=&min_attempts=&scope=&genre=&year_from=&year_to=&q=&page=` –
  paginated rows: song, year, scope, rating fields, tier, timeouts, avg response,
  last played. Sort by difficulty means lowest `acc_smooth` first (hardest).
- Song detail admin view shows per-mode stats and attempts-by-mode counts.

**Recompute/rebuild:** aggregates are derived from `attempts`; a maintenance command
(`rebuild-stats`) truncates `song_stats`/`song_mode_stats` and recomputes from the event
log inside one transaction. Needed after formula/schema changes or bug fixes; tests
assert equality with incremental updates.

**Export:** admin CSV export of stats includes `song_id,title,artist,year,scope,
attempts,correct,acc_raw,acc_smooth,difficulty,tier,timeouts,avg_response_ms,
last_attempted_at`.

## 8. Deliberately out of scope for v1 (future model)

- Player skill ratings, matchmaking, personalized difficulty.
- Elo/Rasch/IRT updates per attempt; gap-width-conditioned logistic regression;
  confidence intervals.
- Per-genre/decade difficulty calibration and automatic deck balancing.
- Public song leaderboards or "hardest song of the week".

The event log fields are chosen so these can be added later without recollecting data.

## 9. Testing

- `difficulty()` table tests for all boundary cases: n=0, n=9 vs n=10, thresholds at
  exactly 0.70 and 0.40 (smoothed values chosen accordingly), correct=0, correct=n.
- Aggregate upsert idempotency: same `event_key` twice does not change aggregates;
  concurrent duplicate reveals in one transaction.
- Timeouts increment only `timeouts`; timeouts for the same seat/round count once.
- Paper-mode default marks do not create attempts; opt-in does.
- Seeds, aborted rounds, audio replacements create no attempts.
- Rebuild from attempts equals incremental aggregates.
- Deck filter: tier predicates match the Python helper (property-style test over
  generated counters), minimum attempts respected, unrated excluded from tier filters and
  included in Any.
- API tests for admin stats sorting/filtering/authorization.
- Offline/local stats (Vitest, shared vectors): snapshot + local merge matches server
  formula; local event idempotency; clearing/reset; songs missing from the active pack;
  no network calls from local stats.

## 10. Open points

1. `α = 2`, minimum 10 attempts, thresholds 0.70/0.40 — accept as initial values?
   (Recommended: yes; tune after real play data.)
2. Should the reveal badge be visible to players by default? (Recommended: yes, only
   after reveal and only with `n ≥ 10`.)
3. Raw attempt retention (180 days) and game history (12 months) — acceptable?
4. Do we need per-device-setup stats later? Not stored separately now; can be added by
   adding a column to `attempts` later if needed.
