# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests",
#     "pyyaml",
# ]
# ///

import json
import sys
import time
import urllib.parse
from pathlib import Path
import requests
import yaml

OUTPUT_JSON = Path("hungarian_songs.json")
OUTPUT_YAML = Path("hungarian_songs.yaml")

# Search queries to discover curated Hungarian playlists across eras
PLAYLIST_QUERIES = [
    "magyar 80-as évek",
    "magyar 90-es évek",
    "magyar 2000-es évek",
    "magyar retro slágerek",
    "magyar pop slágerek",
]

MAX_PLAYLISTS_PER_QUERY = 2
MAX_TRACKS_PER_PLAYLIST = 30
REQUEST_DELAY_SEC = 0.12  # Keeps you comfortably below 50 req / 5 sec


def api_get(url: str) -> dict | None:
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 429:
            print("  [Rate limit hit, sleeping 5s...]")
            time.sleep(5)
            resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        if "error" in data:
            return None
        return data
    except requests.RequestException as e:
        print(f"  [Request error for {url}: {e}]")
        return None


def search_playlists(query: str, limit: int = 2) -> list[dict]:
    encoded = urllib.parse.quote(query)
    url = f"https://api.deezer.com/search/playlist?q={encoded}&limit={limit}"
    data = api_get(url)
    return data.get("data", []) if data else []


def get_playlist_tracks(playlist_id: int, limit: int = 30) -> list[dict]:
    url = f"https://api.deezer.com/playlist/{playlist_id}/tracks?limit={limit}"
    data = api_get(url)
    return data.get("data", []) if data else []


def get_track_details(track_id: int) -> dict | None:
    url = f"https://api.deezer.com/track/{track_id}"
    return api_get(url)


def build_dataset() -> list[dict]:
    seen_ids: set[int] = set()
    dataset: list[dict] = []

    for query in PLAYLIST_QUERIES:
        print(f"\nSearching playlists for: '{query}'")
        playlists = search_playlists(query, limit=MAX_PLAYLISTS_PER_QUERY)

        for pl in playlists:
            pl_id = pl["id"]
            pl_title = pl.get("title", "Unknown")
            print(f"  -> Playlist: {pl_title} (ID: {pl_id})")

            tracks = get_playlist_tracks(pl_id, limit=MAX_TRACKS_PER_PLAYLIST)
            time.sleep(REQUEST_DELAY_SEC)

            for t in tracks:
                track_id = t.get("id")
                if not track_id or track_id in seen_ids:
                    continue
                seen_ids.add(track_id)

                # Fetch full track metadata to get release_date
                details = get_track_details(track_id)
                time.sleep(REQUEST_DELAY_SEC)
                if not details:
                    continue

                release_date = details.get("release_date", "")
                year_str = release_date[:4] if len(release_date) >= 4 else ""
                if not year_str.isdigit():
                    continue

                # Skip tracks without a 30s preview
                if not details.get("preview"):
                    continue

                entry = {
                    "deezer_id": track_id,
                    "title": details.get("title", ""),
                    "artist": details.get("artist", {}).get("name", ""),
                    "album": details.get("album", {}).get("title", ""),
                    "year": int(year_str),
                    "release_date": release_date,
                    "source_playlist": pl_title,
                    # Optional field you can manually fix later if a song is a remaster/compilation
                    "verified_year": False,
                }
                dataset.append(entry)
                print(f"     + [{entry['year']}] {entry['artist']} - {entry['title']}")

    # Sort chronologically for easier manual sanity-checking
    dataset.sort(key=lambda x: (x["year"], x["artist"], x["title"]))
    return dataset


def main():
    print("Building Hungarian song dataset from Deezer playlists...")
    dataset = build_dataset()

    if not dataset:
        print("No tracks collected.")
        sys.exit(1)

    OUTPUT_JSON.write_text(
        json.dumps(dataset, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    OUTPUT_YAML.write_text(
        yaml.safe_dump(dataset, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )

    print(f"\nDone! Saved {len(dataset)} unique songs to:")
    print(f"  - {OUTPUT_JSON}")
    print(f"  - {OUTPUT_YAML}")


if __name__ == "__main__":
    main()
