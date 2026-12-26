# /// script
# requires-python = ">=3.10"
# dependencies = [
#     "requests",
#     "pygame",
# ]
# ///

import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path
import requests
import pygame

SONGS_DIR = Path("songs")
LIBRARY_FILE = SONGS_DIR / "library.json"


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]+', "", name).strip().replace(" ", "_")


def fetch_deezer_track(query: str) -> dict | None:
    encoded_query = urllib.parse.quote(query)
    search_url = f"https://api.deezer.com/search?q={encoded_query}&limit=1"

    search_resp = requests.get(search_url, timeout=10)
    search_resp.raise_for_status()
    data = search_resp.json().get("data", [])

    if not data:
        return None

    track_id = data[0]["id"]

    # Second call to get the exact release_date
    track_url = f"https://api.deezer.com/track/{track_id}"
    track_resp = requests.get(track_url, timeout=10)
    track_resp.raise_for_status()
    track = track_resp.json()

    return {
        "deezer_id": track["id"],
        "title": track["title"],
        "artist": track["artist"]["name"],
        "album": track["album"]["title"],
        "year": track.get("release_date", "")[:4],
        "preview_url": track.get("preview"),
    }


def save_track(info: dict) -> Path:
    SONGS_DIR.mkdir(parents=True, exist_ok=True)

    safe_artist = sanitize_filename(info["artist"])
    safe_title = sanitize_filename(info["title"])
    mp3_path = SONGS_DIR / f"{info['year']}_{safe_artist}_{safe_title}_{info['deezer_id']}.mp3"

    print(f"Downloading 30s preview to {mp3_path}...")
    audio_resp = requests.get(info["preview_url"], timeout=15)
    audio_resp.raise_for_status()
    mp3_path.write_bytes(audio_resp.content)

    # Update library.json
    library = []
    if LIBRARY_FILE.exists():
        library = json.loads(LIBRARY_FILE.read_text(encoding="utf-8"))

    # Avoid duplicate entries for the same deezer_id
    library = [item for item in library if item.get("deezer_id") != info["deezer_id"]]
    entry = {
        "deezer_id": info["deezer_id"],
        "title": info["title"],
        "artist": info["artist"],
        "album": info["album"],
        "year": info["year"],
        "file": mp3_path.name,
    }
    library.append(entry)
    LIBRARY_FILE.write_text(json.dumps(library, indent=2, ensure_ascii=False), encoding="utf-8")

    return mp3_path


def play_file(mp3_path: Path) -> None:
    try:
        pygame.mixer.init()
        pygame.mixer.music.load(str(mp3_path))
        pygame.mixer.music.play()
        print("Playing... (Press Ctrl+C to stop)")

        while pygame.mixer.music.get_busy():
            time.sleep(0.2)
    except KeyboardInterrupt:
        pygame.mixer.music.stop()
        print("\nPlayback stopped.")
    except pygame.error as e:
        print(f"Audio playback skipped ({e}). You can play the saved file directly.")
    finally:
        pygame.mixer.quit()


def main():
    args = sys.argv[1:]
    no_play = "--no-play" in args
    query_parts = [a for a in args if a != "--no-play"]
    query = " ".join(query_parts) if query_parts else "Daft Punk Get Lucky"

    print(f"Searching Deezer for: '{query}'...")

    info = fetch_deezer_track(query)
    if not info:
        print("No track found.")
        return

    print("\n--- Track Info ---")
    print(f"Title:   {info['title']}")
    print(f"Artist:  {info['artist']}")
    print(f"Album:   {info['album']}")
    print(f"Year:    {info['year']}")
    print(f"ID:      {info['deezer_id']}")
    print("------------------\n")

    if not info["preview_url"]:
        print("No preview URL available for this track.")
        return

    mp3_path = save_track(info)
    print(f"Saved: {mp3_path} ({mp3_path.stat().st_size // 1024} KB)")
    print(f"Updated metadata: {LIBRARY_FILE}")

    if not no_play:
        play_file(mp3_path)


if __name__ == "__main__":
    main()
