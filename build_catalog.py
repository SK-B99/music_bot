"""
Scans ./library/<Artist>/<Album>/<track>.mp3 and generates catalog.json.

Run this once, and again any time you add new music:
    python build_catalog.py
"""

import json
from pathlib import Path

LIBRARY_DIR = Path("library")
CATALOG_FILE = Path("catalog.json")
AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".m4a"}


def scan_library() -> list[dict]:
    catalog = []
    if not LIBRARY_DIR.exists():
        print(f"No '{LIBRARY_DIR}' folder found. Create it and add music first.")
        return catalog

    for artist_dir in LIBRARY_DIR.iterdir():
        if not artist_dir.is_dir():
            continue
        for album_dir in artist_dir.iterdir():
            if not album_dir.is_dir():
                continue
            for track_file in album_dir.iterdir():
                if track_file.suffix.lower() in AUDIO_EXTENSIONS:
                    catalog.append(
                        {
                            "artist": artist_dir.name,
                            "album": album_dir.name,
                            "track": track_file.stem,
                            "file_path": str(track_file),
                        }
                    )
    return catalog


if __name__ == "__main__":
    catalog = scan_library()
    with open(CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)
    print(f"Wrote {len(catalog)} tracks to {CATALOG_FILE}")