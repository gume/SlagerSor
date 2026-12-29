from __future__ import annotations

import csv
import io
import json

from slagersor.db import session_scope
from slagersor.models import ChartEntry, Song
from tests.test_admin_overhaul import _seed


def _seed_catalog() -> None:
    _seed(
        [
            {"title": "Mack the Knife", "artist": "Bobby Darin", "year": 1959},
            {"title": "Africa", "artist": "Toto", "year": 1982},
        ]
    )
    with session_scope() as session:
        song = session.query(Song).filter_by(title="Africa").one()
        session.add(
            ChartEntry(
                song_id=song.id,
                chart_source="year_end",
                chart_name="Year-End Hot 100",
                chart_year=1982,
                chart_date="1982-12-25",
                rank=3,
                external_key="1982:3",
            )
        )


def _rows(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


def test_export_csv_has_title_date_and_placements(client):
    _seed_catalog()
    response = client.get("/api/songs/table/export?format=csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers["content-disposition"]
    rows = _rows(response.text.lstrip("\ufeff"))
    assert [row["title"] for row in rows] == ["Mack the Knife", "Africa"]
    africa = rows[1]
    assert africa["year"] == "1982"
    assert africa["artist"] == "Toto"
    assert africa["chart_placements"] == "1982 1982-12-25:3"
    assert africa["chart"] == "Year-End Hot 100"
    # Every exported record ends with an (empty) note column for the reviewer.
    assert "note" in rows[0]


def test_export_json_and_import_round_trip(client):
    _seed_catalog()
    exported = client.get("/api/songs/table/export?format=json")
    assert exported.status_code == 200
    payload = exported.json()
    assert payload["songs"][0]["title"] == "Mack the Knife"
    assert payload["songs"][1]["chart_placements"] == "1982 1982-12-25:3"
    # Nothing changed: importing the export back is a no-op.
    same = client.post(
        "/api/songs/table/import", json={"content": exported.text, "format": "json"}
    ).json()
    assert same["updated"] == 0 and same["unchanged"] == 2, same

    # Review: fix a year and its date, add a note.
    for song in payload["songs"]:
        if song["title"] == "Mack the Knife":
            song["year"] = 1958
            song["year_date"] = "1958-08-01"
            song["note"] = "Billboard chart appearance is 1958 (book)"
    report = client.post(
        "/api/songs/table/import", json={"content": json.dumps(payload), "format": "json"}
    ).json()
    assert report["updated"] == 1, report
    detail = client.get(f"/api/songs/{payload['songs'][0]['id']}").json()
    assert detail["year"] == 1958
    assert detail["year_date"] == "1958-08-01"
    assert detail["year_locked"] is True
    # The manual lock is documented (manual evidence row or status note).
    notes = " ".join(
        [detail["status_note"] or ""]
        + [(item["detail"] or "") for item in detail["evidence"]]
    ).lower()
    assert "1958 (book)" in notes, detail["evidence"]


def test_import_csv_matches_by_title_and_dry_run_saves_nothing(client):
    _seed_catalog()
    exported = client.get("/api/songs/table/export?format=csv").text
    rows = _rows(exported.lstrip("\ufeff"))
    # Drop the id from the second row: matched by artist+title instead.
    rows[1]["id"] = ""
    rows[1]["year"] = "1983"
    rows[1]["year_locked"] = "1"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    content = buffer.getvalue()

    dry = client.post(
        "/api/songs/table/import", json={"content": content, "format": "csv", "dry_run": True}
    ).json()
    assert dry["updated"] == 1 and dry["dry_run"] is True, dry
    assert client.get("/api/songs?q=Africa").json()["items"][0]["year"] == 1982

    real = client.post(
        "/api/songs/table/import", json={"content": content, "format": "csv"}
    ).json()
    assert real["updated"] == 1, real
    assert client.get("/api/songs?q=Africa").json()["items"][0]["year"] == 1983


def test_import_reports_unknown_and_invalid_rows(client):
    _seed_catalog()
    exported = client.get("/api/songs/table/export?format=csv").text
    rows = _rows(exported.lstrip("\ufeff"))
    rows.append({"id": "", "artist": "Nobody", "title": "Nowhere", "year": ""})
    rows[0]["year"] = "nineteen"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    report = client.post(
        "/api/songs/table/import", json={"content": buffer.getvalue(), "format": "csv"}
    ).json()
    assert [item["title"] for item in report["not_found"]] == ["Nowhere"]
    assert report["invalid"] and "year" in report["invalid"][0]["error"].lower()


def test_import_writes_corrected_title_and_artist(client):
    _seed_catalog()
    exported = client.get("/api/songs/table/export?format=csv").text
    rows = _rows(exported.lstrip("\ufeff"))
    # A wrong spelling is fixed in the review file.
    assert rows[0]["title"] == "Mack the Knife"
    rows[0]["title"] = "Mack the Knife (Edit; 2006 Remaster)"
    rows[0]["artist"] = "Bobby Darin & Orchestra"
    rows[0]["year_date"] = "1959-01"
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    report = client.post(
        "/api/songs/table/import", json={"content": buffer.getvalue(), "format": "csv"}
    ).json()
    assert report["updated"] == 1, report
    assert {"title", "artist"} <= set(report["changes"][0]["fields"])
    song_id = rows[0]["id"]
    detail = client.get(f"/api/songs/{song_id}").json()
    assert detail["title"] == "Mack the Knife (Edit; 2006 Remaster)"
    assert detail["artist"] == "Bobby Darin & Orchestra"

    # An untouched export no longer reports the same row as changed.
    again = client.post(
        "/api/songs/table/import",
        json={"content": client.get("/api/songs/table/export?format=csv").text, "format": "csv"},
    ).json()
    assert again["updated"] == 0, again


def test_import_keeps_artist_and_title_when_unchanged(client):
    _seed_catalog()
    exported = client.get("/api/songs/table/export?format=json").json()
    for song in exported["songs"]:
        if song["title"] == "Africa":
            song["year"] = 1981
    report = client.post(
        "/api/songs/table/import", json={"content": json.dumps(exported), "format": "json"}
    ).json()
    assert report["updated"] == 1, report
    africa = next(song for song in exported["songs"] if song["title"] == "Africa")
    detail = client.get(f"/api/songs/{africa['id']}").json()
    assert detail["title"] == "Africa"
    assert detail["artist"] == "Toto"
    # A row without an id and with its ORIGINAL title still matches.
    africa["id"] = ""
    again = client.post(
        "/api/songs/table/import", json={"content": json.dumps(exported), "format": "json"}
    ).json()
    assert again["unchanged"] == 2 and again["not_found"] == [], again
