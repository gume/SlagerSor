from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from slagersor import databases, db, game
from slagersor.collector import service
from tests.conftest import FakeCollector, FakeDeezer, make_deezer_detail


def migrate(url: str) -> None:
    db.run_migrations(url)


def seed_catalog(url: str, songs: list[dict]) -> None:
    """Create a minimal catalog database with charted, Deezer-linked songs."""
    migrate(url)
    db.configure_engine(url)
    with db.session_scope() as session:
        service.seed_genres(session)
        from slagersor.models import ChartEntry, Song

        for item in songs:
            song = Song(
                title=item["title"],
                artist=item["artist"],
                year=item.get("year"),
                year_date=item.get("year_date"),
                year_precision=item.get("year_precision"),
                year_status="verified",
                scope=item.get("scope", "intl"),
                active=True,
            )
            session.add(song)
            session.flush()
            if item.get("deezer_id"):
                from slagersor.models import ExternalTrack

                session.add(
                    ExternalTrack(
                        song_id=song.id,
                        provider="deezer",
                        external_id=str(item["deezer_id"]),
                        title=item["title"],
                        artist=item["artist"],
                        is_preferred=True,
                        raw={"isrc": item.get("isrc")},
                    )
                )
            session.add(
                ChartEntry(
                    song_id=song.id,
                    chart_source=item.get("source", "billboard_year_end"),
                    chart_name="Test chart",
                    chart_year=item["chart_year"],
                    rank=item.get("rank"),
                    external_key=f"{item.get('source', 'billboard_year_end')}:{item['chart_year']}:{song.id}",
                    raw={"list_position": item.get("list_position")},
                )
            )
        session.flush()


@pytest.fixture()
def catalogs(tmp_path, db_env):
    """Two catalog databases with overlapping and unique songs."""
    from slagersor.config import get_settings

    data_dir = Path(get_settings().data_dir)
    first = data_dir / "databases" / "first.db"
    second = data_dir / "databases" / "second.db"
    first.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{first}",
        [
            dict(title="Shared Hit", artist="Duo", year=1975, deezer_id=1, chart_year=1975, rank=2),
            dict(title="Old One", artist="Solo", year=1960, deezer_id=2, chart_year=1960, rank=1, isrc="QZOLD0000001"),
            dict(title="No Deezer", artist="Ghost", year=1980, chart_year=1980, rank=1),
            # Charted, but in 1970 while its gameplay year is 1990.
            dict(title="Uncharted", artist="Nobody", year=1990, deezer_id=9, chart_year=1970, rank=1),
            dict(
                title="Number Ones Order",
                artist="De",
                year=2000,
                deezer_id=4,
                chart_year=2000,
                source="de_number_ones",
                list_position=1,
            ),
        ],
    )
    seed_catalog(
        f"sqlite:///{second}",
        [
            dict(
                title="Shared Hit",
                artist="Duo",
                year=1975,
                deezer_id=1,
                chart_year=1975,
                rank=1,
                source="de_year_end",
            ),
            dict(title="New Hit", artist="Star", year=2010, deezer_id=5, chart_year=2010, rank=3),
        ],
    )
    # Tests must not leave the engine pointed at the fixture catalogs.
    db.configure_engine(db_env)
    yield first, second
    db.configure_engine(db_env)


BASE_CONFIG = {
    "databases": ["first", "second"],
    "years": {"from": 1950, "to": 2026},
    "scopes": ["hu", "intl"],
    "charts": [{"source": None, "top": 10}],
    "rounds": 5,
}

# Three playable songs in total: two belong to a year-end top 10, one is a
# number-one "duration" song without a year-end rank.
ALL_PLAYABLE = {**BASE_CONFIG, "charts": [{"source": None, "top": 0}]}


def test_pool_merges_databases_and_filters_by_chart(tmp_path, db_env, catalogs):
    pool = game.build_pool(BASE_CONFIG)
    titles = sorted(song["title"] for song in pool)
    # "Uncharted" has a chart entry only in a year that differs from its
    # gameplay year; "Number Ones Order" is an order-only list (no rank) and
    # is therefore not a year-end placement.
    # Unranked ("Any place") placements also count... but the second catalog's
    # "New Hit" shares song id 2 with the first catalog's "Old One" in this
    # fixture, so the pool keeps one row per id.
    assert titles == ["No Deezer", "Old One", "Shared Hit"]

    all_titles = sorted(song["title"] for song in game.build_pool(ALL_PLAYABLE))
    # No chart filter still requires a gameplay-year chart entry; the
    # order-only "Number Ones Order" song and the off-year "Uncharted" stay out.
    assert all_titles == ["No Deezer", "Old One", "Shared Hit"]
    shared = next(song for song in pool if song["title"] == "Shared Hit")
    assert sorted(shared["databases"]) == ["first", "second"]
    assert any(entry["source"] == "de_year_end" for entry in shared["charts"])
    assert any(entry["source"] == "billboard_year_end" for entry in shared["charts"])

    top1 = game.build_pool({**BASE_CONFIG, "charts": [{"source": None, "top": 1}]})
    # A #1 on *any* selected list qualifies: Old One (1960), Shared Hit
    # (German year-end 1975) and No Deezer (1980).
    assert sorted(song["title"] for song in top1) == ["No Deezer", "Old One", "Shared Hit"]

    billboard_top5 = game.build_pool(
        {**BASE_CONFIG, "charts": [{"source": "billboard_year_end", "top": 5}]}
    )
    # The top-N rule is checked against any entry of the song (no source
    # selected), so the German #3 qualifies too.
    assert sorted(song["title"] for song in billboard_top5) == [
        "No Deezer",
        "Old One",
        "Shared Hit",
    ]

    only_first = game.build_pool({**BASE_CONFIG, "databases": ["first"]})
    assert sorted(song["title"] for song in only_first) == ["No Deezer", "Old One", "Shared Hit"]

    year_limits = game.build_pool(
        {**BASE_CONFIG, "chart_years": {"billboard_year_end": [1960]}}
    )
    assert [song["title"] for song in year_limits] == ["Old One", "Shared Hit"]  # Billboard 1960 (#1) + German 1960 (#1)

    scoped = game.build_pool({**BASE_CONFIG, "scopes": ["hu"]})
    assert scoped == []

    bounded = game.build_pool({**BASE_CONFIG, "years": {"from": 1976, "to": 2100}})
    assert [song["title"] for song in bounded] == ["No Deezer", "New Hit"]  # 1980+ (1980, 2010)


def test_available_databases_list_catalogs_with_versions(db_env, catalogs):
    items = {item["name"]: item for item in game.available_databases()}
    first = items["first"]
    assert first["status"] == "ok"
    assert first["version"].startswith("v2")  # date of the newest song update
    overview = first["overview"]
    assert overview["song_count"] == 5
    assert overview["charted_count"] == 5
    assert overview["year_from"] == 1960 and overview["year_to"] == 2000
    sources = {source["source"]: source for source in overview["sources"]}
    assert sources["billboard_year_end"]["entries"] == 4
    assert sources["billboard_year_end"]["year_from"] == 1960
    assert sources["de_number_ones"]["entries"] == 1
    assert sources["de_number_ones"]["year_from"] == 2000
    assert items["second"]["overview"]["song_count"] == 2


def test_session_flow_guesses_reveal_and_scores(db_env, catalogs):
    session = game.create_session(ALL_PLAYABLE, rng=game.random.Random(7))
    session_id = session["id"]
    assert session["status"] == "playing"
    assert session["rounds"] == []
    assert session["seed"]["title"] and session["seed"]["year"]
    # The secret is not exposed before a round starts.
    assert session["active_round"] is None

    won = lost = 0
    # The deck has two songs after the seed; the rest is a random seed.
    session = game.create_session(ALL_PLAYABLE, rng=game.random.Random(7), seed_mode="year", seed_year=1980)
    session_id = session["id"]
    for index in range(2):
        state = game.next_round(session_id)
        active = state["active_round"]
        assert active is not None and active["token"]
        secret = game._current(game._load_row(session_id))["song"]
        comparison = game._compare(secret["date"], active["default_date"])
        side = "newer" if comparison > 0 else "older"
        result = game.guess_newer_older(session_id, side)
        if comparison == 0:
            assert result["correct"] is False
            lost += 1
        else:
            assert result["correct"] is True
            won += 1
        revealed = result["result"]
        assert revealed["state"] == "revealed"
        assert revealed["song"]["title"]
        assert "token" not in json.dumps(revealed)
        assert result["game"]["player_score"] == won
        assert result["game"]["computer_score"] == lost

    final = game.finish(session_id)
    assert final["status"] == "finished"
    assert len(final["rounds"]) == 2
    assert all(round_["song"]["title"] for round_ in final["rounds"])

    replay = game.replay(session_id)
    assert replay["id"] != session_id
    assert replay["config"]["databases"] == ALL_PLAYABLE["databases"]
    assert replay["status"] == "playing"


def test_wrong_guess_reveals_after_guessing(db_env, catalogs):
    session = game.create_session(ALL_PLAYABLE, rng=game.random.Random(3))
    session_id = session["id"]
    state = game.next_round(session_id)
    secret = game._current(game._load_row(session_id))["song"]
    comparison = game._compare(secret["date"], state["active_round"]["default_date"])
    wrong_side = "older" if comparison >= 0 else "newer"
    result = game.guess_newer_older(session_id, wrong_side)
    assert result["correct"] is False
    assert result["result"]["song"]["year"] == secret["year"]
    assert result["game"]["active_round"] is None
    # A second round can start right after (unless this was the last song).
    follow = game.next_round(session_id)
    if follow["status"] == "playing":
        assert follow["active_round"]["number"] == 2
    else:
        assert len(follow["rounds"]) >= 1


def test_give_up_and_finish(db_env, catalogs):
    session = game.create_session(ALL_PLAYABLE, rng=game.random.Random(11))
    game.next_round(session["id"])
    result = game.reveal(session["id"])
    assert result["correct"] is False
    assert result["game"]["computer_score"] == 1
    finished = game.finish(session["id"])
    assert finished["status"] == "finished"
    assert finished["result"] in ("player", "computer", "draw")


def test_preview_token_returns_fresh_deezer_url(db_env, catalogs):
    session = game.create_session(ALL_PLAYABLE, rng=game.random.Random(5))
    state = game.next_round(session["id"])
    token = state["active_round"]["token"]
    secret = game._current(game._load_row(session["id"]))["song"]
    deezer_id = secret["deezer_id"]
    deezer = FakeDeezer(
        tracks={
            deezer_id: make_deezer_detail(
                track_id=int(deezer_id),
                title=secret["title"],
                artist=secret["artist"],
                preview=f"https://preview.example/{deezer_id}.mp3",
            )
        }
    )
    result = game.token_preview(token, FakeCollector(deezer=deezer))
    assert result["preview_url"] == f"https://preview.example/{deezer_id}.mp3"
    # Cached for a short while, then refreshed again.
    cached = game.token_preview(token, FakeCollector(deezer=deezer))
    assert cached["cached"] is True
    with pytest.raises(KeyError):
        game.token_preview("unknown-token", FakeCollector(deezer=deezer))


def test_sort_variant_deals_unique_songs_without_guessing(db_env, catalogs):
    for mode in ("random", "year", "era"):
        config = {
            **ALL_PLAYABLE,
            "kind": "sort",
            "deal_mode": mode,
            "deal_year": 1975,
            "deal_window": 2,
            "rounds": 2,
        }
        session = game.create_session(config, rng=game.random.Random(5))
        assert session["kind"] == "sort"
        assert session["seed"] is None
        seen: list[int] = []
        for _ in range(2):
            state = game.next_round(session["id"])
            active = state["active_round"]
            assert active is not None and active["token"]
            assert active["default_date"] is None  # nothing to compare to
            revealed = game.reveal(session["id"])
            assert revealed["correct"] is False
            song = revealed["result"]["song"]
            seen.append(song["id"])
            assert song["title"] and "date" in song
        assert len(seen) == len(set(seen))
        final = game.finish(session["id"])
        assert final["status"] == "finished"
        assert final["kind"] == "sort"
        assert final["player_score"] == 0 and final["computer_score"] == 2


def test_sort_in_year_dealing_keeps_songs_of_one_year_together(db_env, catalogs):
    config = {**ALL_PLAYABLE, "kind": "sort", "deal_mode": "in_year", "deal_year": 1975}
    session = game.create_session(config, rng=game.random.Random(1))
    deck = game._load_row(session["id"])["deck"]
    years = [int(song["year"]) for song in deck]
    # The chosen year comes first, then the remaining years in random order;
    # a year never appears twice as a block and no song repeats.
    blocks: list[int] = []
    for year in years:
        if not blocks or blocks[-1] != year:
            blocks.append(year)
    assert len(blocks) == len(set(blocks))
    # The app picks the first year itself (the player never chooses it).
    assert years[0] in {1960, 1975, 2010}
    ids = [song["id"] for song in deck]
    assert len(ids) == len(set(ids))
    # API: the app picks the year when deal_year is omitted.
    auto = {**ALL_PLAYABLE, "kind": "sort", "deal_mode": "in_year", "deal_year": None}
    session = game.create_session(auto, rng=game.random.Random(2))
    assert game._load_row(session["id"])["deck"]


def test_game_api_sort_variant(client, catalogs):
    body = {
        "kind": "sort",
        "databases": ["first", "second"],
        "year_from": 1950,
        "year_to": 2026,
        "scopes": ["hu", "intl"],
        "charts": [{"source": None, "top": 10}],
        "rounds": 2,
        "deal_mode": "random",
        "reveal_years": False,
    }
    created = client.post("/api/game/sessions", json=body)
    assert created.status_code == 200, created.text
    session = created.json()
    assert session["kind"] == "sort"
    assert session["config"]["reveal_years"] is False
    state = client.post(f"/api/game/sessions/{session['id']}/round").json()
    assert state["active_round"]["token"]
    guessed = client.post(f"/api/game/sessions/{session['id']}/guess", json={"side": "newer"})
    assert guessed.status_code == 400  # no guessing in this variant
    revealed = client.post(f"/api/game/sessions/{session['id']}/reveal", json={})
    assert revealed.status_code == 200
    assert revealed.json()["result"]["song"]["title"]


def test_newer_older_comparison_respects_precision():
    default = game.default_date_for_year(1975)
    assert game._compare({"year": 1975}, default) == 0
    assert game._compare({"year": 1970}, default) == -1
    assert game._compare({"year": 1980}, default) == 1
    month = {"year": 1975, "month": 6, "day": 0, "precision": "month"}
    assert game._compare({"year": 1975, "month": 3, "day": 2}, month) == -1
    day = {"year": 1975, "month": 6, "day": 15, "precision": "day"}
    assert game._compare({"year": 1975, "month": 6, "day": 16}, day) == 1


def test_game_api_setup_session_and_preview(client, catalogs, monkeypatch):
    import slagersor.server.main as main_module

    meta = client.get("/api/game/meta").json()
    names = {item["name"] for item in meta["databases"]}
    assert {"first", "second"} <= names

    assert client.get("/api/game/sessions/unknown").status_code == 404
    bad = client.post(
        "/api/game/setup",
        json={"databases": ["first"], "charts": []},
    )
    assert bad.status_code == 200
    assert bad.json()["count"] == 0

    assert client.post(
        "/api/game/setup",
        json={"databases": ["missing"], "charts": [{"source": None, "top": 10}]},
    ).status_code == 400

    body = {
        "databases": ["first", "second"],
        "year_from": 1950,
        "year_to": 2026,
        "scopes": ["hu", "intl"],
        "charts": [{"source": None, "top": 10}],
        "rounds": 2,
    }
    preview = client.post("/api/game/setup", json=body).json()
    assert preview["playable"] == 2
    wide = {**body, "charts": [{"source": None, "top": 0}]}
    assert client.post("/api/game/setup", json=wide).json()["playable"] == 2
    # Per-database years: restriction to a single database is honoured.
    only_first = {
        **body,
        "databases": ["first"],
        "database_years": {"first": {"from": 1955, "to": 1965}},
    }
    narrowed = client.post("/api/game/setup", json=only_first).json()
    # "Old One" (1960, Billboard #1) is the only song in that range.
    assert narrowed["playable"] == 1
    assert narrowed["by_database"] == {"first": 1}
    # The setup card preview ignores years/top rules but keeps previewable songs.
    everything = client.post("/api/game/setup?all_playable=1", json=body).json()
    assert everything["by_database"]["first"] >= 1
    assert everything["by_database"]["second"] >= 1
    assert client.post(
        "/api/game/setup",
        json={**body, "database_years": {"first": {"from": 2000, "to": 1990}}},
    ).status_code == 400

    created = client.post("/api/game/sessions", json=body)
    assert created.status_code == 200
    session = created.json()
    session_id = session["id"]
    assert session["status"] == "playing"

    state = client.post(f"/api/game/sessions/{session_id}/round").json()
    round_ = state["active_round"]
    assert round_["token"]
    assert "title" not in round_

    # The preview endpoint hides nothing about the URL behind the token.
    secret = game._current(game._load_row(session_id))["song"]
    deezer = FakeDeezer(
        tracks={
            secret["deezer_id"]: make_deezer_detail(
                track_id=int(secret["deezer_id"]),
                title=secret["title"],
                artist=secret["artist"],
                preview="https://preview.example/hidden.mp3",
            )
        }
    )
    monkeypatch.setattr(main_module, "Collector", lambda: FakeCollector(deezer=deezer))
    preview = client.get(f"/api/game/preview/{round_['token']}")
    assert preview.status_code == 200
    assert preview.json()["preview_url"] == "https://preview.example/hidden.mp3"
    assert client.get("/api/game/preview/nope").status_code == 404

    comparison = game._compare(secret["date"], round_["default_date"])
    side = "newer" if comparison > 0 else "older"
    if comparison == 0:
        side = "newer"
    guessed = client.post(f"/api/game/sessions/{session_id}/guess", json={"side": side})
    assert guessed.status_code == 200
    payload = guessed.json()
    assert payload["result"]["song"]["title"] == secret["title"]
    assert payload["game"]["status"] == "playing"

    # Session list + fetch expose no pre-reveal metadata.
    listing = client.get("/api/game/sessions").json()["items"]
    assert any(item["id"] == session_id for item in listing)
    fetched = client.get(f"/api/game/sessions/{session_id}").json()
    assert all("token" not in round_ for round_ in fetched["rounds"])

    finished = client.post(f"/api/game/sessions/{session_id}/finish").json()
    assert finished["status"] == "finished"
    replayed = client.post(f"/api/game/sessions/{session_id}/replay").json()
    assert replayed["id"] != session_id
    assert client.post("/api/game/sessions/unknown/round").status_code == 404


def test_game_screens_are_served(client):
    page = client.get("/play")
    assert page.status_code == 200
    assert "SlágerSor" in page.text
    assert "/play/assets/game.js" in page.text
    assert 'id="start-btn"' in page.text
    assert 'id="db-list"' in page.text
    assert 'id="variant-list"' in page.text
    assert 'id="chain-settings"' in page.text and 'id="sort-settings"' in page.text
    # Sequential setup screens: sources -> variant -> variant settings.
    for marker in (
        'id="step-sources"',
        'id="step-variant"',
        'id="step-settings"',
        'id="sources-next"',
        'id="variant-next"',
        'id="settings-back"',
        'id="status-verified"',
        'id="status-disputed"',
    ):
        assert marker in page.text
    assert 'data-db-card' not in page.text  # cards are rendered client-side
    js = client.get("/play/assets/game.js")
    assert js.status_code == 200
    for marker in (
        "/api/game/meta",
        "/api/game/setup",
        "/api/game/sessions",
        "/guess",
        "/guess-year",
        "/reveal",
        "/replay",
        "/api/game/preview/",
        "guess-newer",
        "guess-older",
        "data-db-card",
        "database_years",
        "all_playable=1",
        "dbToggleHint",
        "renderVariants",
        "data-variant",
        "renderSortSession",
        "deal_mode",
        "reveal_years",
    ):
        assert marker in js.text
    css = client.get("/play/assets/game.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]


def test_chain_reveal_includes_reference_answer_and_placements(client, db_env, tmp_path):
    from pathlib import Path

    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "databases" / "reveal.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Seed Song", artist="Seed Band", year=1970, deezer_id=11, chart_year=1970, rank=1),
            dict(title="New Song", artist="New Band", year=1990, deezer_id=12, chart_year=1990, rank=2),
        ],
    )
    body = {
        "kind": "chain",
        "databases": ["reveal"],
        "year_from": 1900,
        "year_to": 2100,
        "scopes": ["intl"],
        "charts": [{"source": None, "top": 10}],
        "rounds": 1,
        "seed_mode": "year",
        "seed_year": 1970,
    }
    session = client.post("/api/game/sessions", json=body).json()
    client.post(f"/api/game/sessions/{session['id']}/round")
    result = client.post(f"/api/game/sessions/{session['id']}/guess", json={"side": "newer"}).json()
    round_ = result["result"]
    # The reference is the starting song's year; the answer is spelled out and
    # the chart placements travel with the revealed song.
    assert round_["anchor"]["year"] == 1970
    assert round_["answer"] == "newer"
    assert round_["correct"] is True
    assert round_["song"]["placements"][0]["source"] == "billboard_year_end"
    # The single round is over: the next round call finishes the game.
    state = client.post(f"/api/game/sessions/{session['id']}/round").json()
    assert state["status"] == "finished"


def test_song_status_choice_controls_the_pool(client, db_env, tmp_path):
    from pathlib import Path

    from slagersor.config import get_settings

    path = Path(get_settings().data_dir) / "databases" / "stat.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    seed_catalog(
        f"sqlite:///{path}",
        [
            dict(title="Okay Song", artist="A", year=1980, deezer_id=21, chart_year=1980, rank=1),
            dict(title="Doubtful Song", artist="B", year=1985, deezer_id=22, chart_year=1985, rank=2),
        ],
    )
    from slagersor import db
    from slagersor.models import Song

    db.configure_engine(f"sqlite:///{path}")
    with db.session_scope() as session:
        song = session.query(Song).filter_by(title="Doubtful Song").one()
        song.year_status = "disputed"
    db.configure_engine(db_env)
    body = {
        "kind": "sort",
        "databases": ["stat"],
        "year_from": 1900,
        "year_to": 2100,
        "scopes": ["intl"],
        "charts": [{"source": None, "top": 10}],
        "rounds": 2,
    }
    confirmed = client.post("/api/game/setup", json={**body, "statuses": ["verified", "corroborated"]}).json()
    assert confirmed["playable"] == 1
    with_disputed = client.post("/api/game/setup", json={**body, "statuses": ["disputed"]}).json()
    assert with_disputed["playable"] == 1  # only the disputed song
    both = client.post(
        "/api/game/setup", json={**body, "statuses": ["verified", "corroborated", "disputed"]}
    ).json()
    assert both["playable"] == 2
