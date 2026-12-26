"""Fail a pull request when the hand-edited data does not hang together."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import catalog  # noqa: E402

cat = catalog.load_catalog()
errors = list(cat.problems)
levels = set(cat.levels)
for b in cat.books:
    if b["science"] not in cat.sciences:
        errors.append(f"books.yml: {b['slug']} has unknown science '{b['science']}'")
    if b.get("level") not in levels:
        errors.append(f"books.yml: {b['slug']} has unknown level '{b.get('level')}'")
    for ed in b.get("editions", []):
        for p in ed.get("playlists", []):
            if p not in cat.playlists:
                errors.append(f"books.yml: {b['slug']} / {ed.get('label')} names playlist {p}, which the channel does not list")
for c in cat.collections:
    for p in c.get("playlists", []) + c.get("clips", []):
        if p not in cat.playlists:
            errors.append(f"collections.yml: {c['slug']} names playlist {p}, which the channel does not list")
used = {p for b in cat.books for ed in b.get("editions", []) for p in ed.get("playlists", [])}
used |= {p for c in cat.collections for p in c.get("playlists", []) + c.get("clips", [])}
from catalog import load_yaml, UPLOADS_PLAYLIST  # noqa: E402
used.add(load_yaml("collections.yml").get("shorts_playlist"))
loose = [f"{pid} ({p.get('title', '')})" for pid, p in cat.playlists.items() if pid not in used and pid != UPLOADS_PLAYLIST]
if loose:
    print("Playlists not used by any book or collection yet (add them when they are ready):\n  " + "\n  ".join(loose))
slugs = {b["slug"] for b in cat.books}
courses = load_yaml("courses.yml") or {}
placed = []
for i, lv in enumerate(courses.get("levels", []), 1):
    for sl in lv.get("books", []):
        if sl not in slugs:
            errors.append(f"courses.yml: level {i} names book '{sl}', which books.yml does not have")
        elif sl in placed:
            errors.append(f"courses.yml: book '{sl}' is listed twice")
        placed.append(sl)
missing = sorted(slugs - set(placed))
if missing:
    print("Books not in the study programme yet (courses.yml):\n  " + "\n  ".join(missing))
if cat.warnings:
    print("Worth a look (not blocking): two videos share a lesson number, often a part 2 or a re-upload:\n  "
          + "\n  ".join(cat.warnings))
if errors:
    print("Data problems:\n  " + "\n  ".join(errors))
    sys.exit(1)
print(f"Data OK: {len(cat.books)} books, {len(cat.collections)} collections, {len(cat.items)} videos, "
      f"{len(cat.unplaced)} waiting in the inbox.")
