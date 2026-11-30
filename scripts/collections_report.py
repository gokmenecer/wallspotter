"""Weekly check of the wallpaper collections.
Usage: python3 scripts/collections_report.py [--days 7]
Lists each collection's size, the wallpapers added in the last N days with the collections they joined,
and those that joined none (candidates for a better title or a new collection)."""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pageinfo  # noqa: E402

days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
since = (date.today() - timedelta(days=days)).isoformat()
walls = [r for r in csv.DictReader(open(ROOT / "data" / "wallpapers.csv", encoding="utf-8")) if r["category"] == "originals"]
cache = pageinfo.load_cache(ROOT)
infos = {w["slug"]: pageinfo.info_for(ROOT, w, cache) for w in walls}
collections = json.loads((ROOT / "data" / "collections.json").read_text())
colls_of = pageinfo.collection_members(collections, walls, infos)

print(f"Collections ({len(walls)} original wallpapers):")
for co in collections:
    note = "" if len(co["items"]) >= 6 else "  (hidden: fewer than 6)"
    print(f"  {co['title']}: {len(co['items'])}{note}")
new = [w for w in walls if w["date"] >= since]
print(f"\nAdded since {since}: {len(new)}")
for w in new:
    names = ", ".join(co["title"] for co in colls_of.get(w["slug"], [])) or "-"
    print(f"  {w['date']} {w['title']}: {names}")
none = [w for w in new if not colls_of.get(w["slug"])]
print(f"\nIn no collection: {len(none)}")
for w in none:
    print(f"  {w['slug']} ({w['title']})")
