"""Gökmen's own AmbiDance songs used as Reels music (data/music, since 2026-12-21).
No numpy here, so the Reel workflow can pick and credit a song with only Pillow installed.
The cutting to length is in scripts/music.py (cut_track)."""
import json
from pathlib import Path

MUSIC_DIR = Path(__file__).resolve().parent.parent / "data" / "music"


def own_tracks():
    f = MUSIC_DIR / "tracks.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def next_track(used):
    """The next song in the rotation: the one after the most recently used file (`used`: file names, oldest first)."""
    tracks = own_tracks()
    if not tracks:
        return None
    files = [t["file"] for t in tracks]
    last = next((u for u in reversed(used) if u in files), None)
    return tracks[(files.index(last) + 1) % len(tracks)] if last else tracks[0]


def track_info(file):
    return next((t for t in own_tracks() if t["file"] == file), None)
