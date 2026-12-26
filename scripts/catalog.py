"""Shared catalogue logic: loads the data files and places every video in the library.

Used by build.py (to write the site), ingest.py (to write the tagging inbox) and
check.py (to fail a pull request when the data is inconsistent).
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

CHANNEL_URL = "https://www.youtube.com/@gardenofilm"
CHANNEL_ID = "UC_ING8slQbpvxRHYp99stJQ"
UPLOADS_PLAYLIST = "UU_ING8slQbpvxRHYp99stJQ"


# --------------------------------------------------------------------------- text

_SUFFIX = re.compile(
    r"(ust[aā]dh|shaykh|sheikh|shaikh)\s+abd?u?l?[\s-]?a?ziz\b.*|abdul?aziz\s+al[\s-]?ha?qq?a?n.*|حفظه الله.*",
    re.I,
)
_HASHTAG = re.compile(r"\s*#\w+")


def clean_title(raw: str) -> str:
    """Drop the channel's repeated suffixes and hashtags; keep the lesson's own words."""
    raw = raw or ""
    t = _HASHTAG.sub("", raw).strip()
    parts = [p.strip() for p in re.split(r"\s*\|\|?\s*", t)]
    kept = [p for p in parts if p and not _SUFFIX.match(p) and p.lower() != "garden of ilm"]
    t = " | ".join(kept) if kept else t
    t = re.sub(r"\s*-\s*Benefits from Replying Crystal Clear\s*$", "", t)
    return t.strip(" -|") or raw


_NUM_PATTERNS = [
    re.compile(r"^\s*[LP](\d+)\b"),
    re.compile(r"\bLesson\s*(\d+)", re.I),
    re.compile(r"\bLektion\s*(\d+)", re.I),
    re.compile(r"\bFolge\s*(\d+)", re.I),
    re.compile(r"\bEp(?:isode)?\.?\s*(\d+)", re.I),
    re.compile(r"\bPart\s*(\d+)", re.I),
    re.compile(r"\bSession\s*(\d+)\s*$", re.I),
]


def lesson_number(title: str) -> int | None:
    for p in _NUM_PATTERNS:
        m = p.search(title or "")
        if m:
            return int(m.group(1))
    return None


_DAY = re.compile(r"Day\s*(\d+)\s*Session\s*(\d+)", re.I)


def dawrah_day(title: str):
    m = _DAY.search(title or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def short_label(title: str) -> str:
    """Title as shown inside a numbered list: drop the leading L1 | and the dawrah tail."""
    t = clean_title(title)
    t = re.sub(r"^\s*[LP]\d+\s*\|\s*", "", t)
    t = re.sub(r"\s*\|?\s*Shaykh Muhammad Hisham'?s Foundational Dawrah.*$", "", t, flags=re.I)
    t = re.sub(r"\s*\|\s*Replying Crystal Clear to the People of Takfeer\s*(-\s*)?", " ", t).strip()
    return t.strip(" |-") or clean_title(title)


def fold(s: str) -> str:
    """Lower-case, strip diacritics and apostrophes: 'Qawā'id' -> 'qawaid'."""
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[’'ʿʾ‘`]", "", s)
    return s.lower()


def fmt_duration(sec: int | None) -> str:
    if not sec:
        return ""
    h, r = divmod(int(sec), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_hours(sec: int) -> str:
    if not sec:
        return ""
    h = sec / 3600
    if h < 1:
        return f"{round(sec / 60)} min"
    return f"{h:.0f} hours" if h >= 10 else f"{h:.1f} hours".replace(".0 ", " ")


def parse_clock(s: str) -> int | None:
    if not s:
        return None
    try:
        parts = [int(x) for x in s.strip().split(":")]
    except ValueError:
        return None
    sec = 0
    for p in parts:
        sec = sec * 60 + p
    return sec


# --------------------------------------------------------------------------- data

def load_yaml(name: str):
    p = DATA / name
    if not p.exists():
        return {}
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def load_videos() -> dict:
    p = DATA / "videos.json"
    if not p.exists():
        return {"playlists": {}, "videos": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def load_shorts_topics() -> dict:
    """id -> row from the hand-checked shorts taxonomy."""
    p = DATA / "shorts" / "shorts-topics.csv"
    out = {}
    if p.exists():
        with p.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                out[row["id"]] = row
    return out


@dataclass
class Item:
    id: str
    title: str          # raw YouTube title
    label: str          # cleaned title for lists
    seconds: int
    published: str | None
    kind: str           # video | short
    description: str = ""
    book: str | None = None
    edition: int | None = None
    number: int | None = None
    collections: list = field(default_factory=list)
    topic: str | None = None
    subtopic: str | None = None
    also_in: list = field(default_factory=list)
    sensitive: bool = False
    lang: str = "en"
    format: str = "lesson"
    source_lesson: str | None = None
    takeaways: list = field(default_factory=list)
    chapters: list = field(default_factory=list)
    hidden: bool = False


@dataclass
class Catalog:
    sciences: dict
    levels: dict
    books: list
    books_by_slug: dict
    collections: list
    coll_by_slug: dict
    playlists: dict
    items: dict
    shorts_order: list
    unplaced: list
    problems: list
    warnings: list = field(default_factory=list)


def _playlist_items(playlists: dict, pid: str) -> list:
    return list((playlists.get(pid) or {}).get("items") or [])


def load_catalog() -> Catalog:
    bdata = load_yaml("books.yml")
    cdata = load_yaml("collections.yml")
    overrides = load_yaml("overrides.yml") or {}
    vdata = load_videos()
    shorts = load_shorts_topics()
    playlists = vdata.get("playlists", {})
    problems: list[str] = []
    warnings: list[str] = []

    items: dict[str, Item] = {}
    for vid, v in vdata.get("videos", {}).items():
        items[vid] = Item(
            id=vid,
            title=v.get("title") or "",
            label=short_label(v.get("title") or ""),
            seconds=int(v.get("seconds") or 0),
            published=v.get("published"),
            kind=v.get("kind", "video"),
            description=v.get("description", ""),
        )

    books = bdata.get("books", [])
    by_slug = {}
    for b in books:
        if b["slug"] in by_slug:
            problems.append(f"books.yml: slug '{b['slug']}' is used twice")
        by_slug[b["slug"]] = b
        b.setdefault("aliases", [])
        b["sections"] = []
        for ei, ed in enumerate(b.get("editions", [])):
            ids, seen = [], set()
            for pid in ed.get("playlists", []):
                for vid in _playlist_items(playlists, pid):
                    if vid not in seen and vid in items:
                        seen.add(vid)
                        ids.append(vid)
            for vid in ed.get("videos", []) or []:
                if vid in items and vid not in seen:
                    seen.add(vid)
                    ids.append(vid)
                elif vid not in items:
                    problems.append(f"books.yml: {b['slug']} / {ed.get('label')} lists video {vid}, which is not in videos.json")
            if ed.get("match"):
                rx = re.compile(ed["match"], re.I)
                extra = [i for i in items.values() if i.id not in seen and i.kind == "video" and rx.search(i.title)]
                extra.sort(key=lambda i: (lesson_number(i.title) or 9999, i.published or ""))
                ids += [i.id for i in extra]
            sec = {"label": ed.get("label", "Lessons"), "lang": ed.get("lang", "en"),
                   "playlists": ed.get("playlists", []), "ids": ids,
                   "expected": sum((playlists.get(p) or {}).get("count") or 0 for p in ed.get("playlists", []))}
            b["sections"].append(sec)
            for pos, vid in enumerate(ids, 1):
                it = items[vid]
                if it.book is None:
                    it.book, it.edition = b["slug"], ei
                    it.number = lesson_number(it.title) or pos
                    if sec["lang"] != "en":
                        it.lang = sec["lang"]

    collections = [c for c in cdata.get("collections", [])]
    coll_by_slug = {c["slug"]: c for c in collections}
    for c in collections:
        ids, seen = [], set()
        for pid in c.get("playlists", []):
            for vid in _playlist_items(playlists, pid):
                if vid in items and vid not in seen:
                    seen.add(vid)
                    ids.append(vid)
        for vid in c.get("videos", []) or []:
            if vid in items and vid not in seen:
                seen.add(vid)
                ids.append(vid)
            elif vid not in items:
                problems.append(f"collections.yml: {c['slug']} lists video {vid}, which is not in videos.json")
        if c.get("match"):
            rx = re.compile(c["match"], re.I)
            extra = [i for i in items.values() if i.id not in seen and i.kind == "video" and rx.search(i.title)]
            extra.sort(key=lambda i: (lesson_number(i.title) or 9999, i.published or ""))
            ids += [i.id for i in extra]
        c["ids"] = ids
        c["expected"] = sum((playlists.get(p) or {}).get("count") or 0 for p in c.get("playlists", []))
        c["clip_ids"] = [v for p in c.get("clips", []) for v in _playlist_items(playlists, p) if v in items]
        c["clips_expected"] = sum((playlists.get(p) or {}).get("count") or 0 for p in c.get("clips", []))
        for vid in ids + c["clip_ids"]:
            items[vid].collections.append(c["slug"])
        if c.get("lang"):
            for vid in ids:
                items[vid].lang = c["lang"]
        # Dawrah modules: match each session to the text it teaches.
        if c.get("modules"):
            mods = [{**m, "rx": re.compile(m["match"], re.I), "ids": []} for m in c["modules"]]
            c["intro_ids"] = []
            for vid in ids:
                t = items[vid].title
                hit = next((m for m in mods if m["rx"].search(t)), None)
                (hit["ids"] if hit else c["intro_ids"]).append(vid)
                if hit and items[vid].book is None:
                    items[vid].book = hit["book"]
                    items[vid].number = lesson_number(t) or len(hit["ids"])
            for m in mods:
                m.pop("rx")
                if m["book"] not in by_slug:
                    problems.append(f"collections.yml: {c['slug']} module points at unknown book '{m['book']}'")
                    continue
                # A book's "Dawrah" edition is fed by that Dawrah's own sub-playlist. Until the
                # sub-playlist has been read, fill it from the sessions matched here.
                b = by_slug[m["book"]]
                for ei, sec in enumerate(b["sections"]):
                    titles = " ".join((playlists.get(p) or {}).get("title", "") for p in sec["playlists"])
                    if not sec["ids"] and c.get("short", c["title"]).split(":")[0] in titles + " " + sec["label"]:
                        sec["ids"] = list(m["ids"])
                        for pos, vid in enumerate(m["ids"], 1):
                            if items[vid].book in (None, m["book"]):
                                items[vid].book, items[vid].edition = m["book"], ei
                                items[vid].number = lesson_number(items[vid].title) or pos
            c["module_list"] = mods
        if c.get("hidden"):
            for vid in ids:
                items[vid].hidden = True

    # Shorts and their topics.
    shorts_pid = cdata.get("shorts_playlist")
    shorts_order = [v for v in _playlist_items(playlists, shorts_pid) if v in items]
    for vid in shorts_order:
        items[vid].kind = "short"
    for vid, row in shorts.items():
        if vid not in items:
            continue
        it = items[vid]
        it.kind = "short"
        it.topic = row.get("topic") or None
        it.subtopic = row.get("subtopic") or None
        it.also_in = [a.strip() for a in (row.get("also_in") or "").split(";") if a.strip()]
        it.sensitive = (row.get("sensitive") or "").lower() == "yes"
        if vid not in shorts_order:
            shorts_order.append(vid)

    # Hand overrides win over everything above.
    for vid, ov in (overrides.get("videos") or {}).items():
        if vid not in items:
            problems.append(f"overrides.yml: video '{vid}' is not in videos.json")
            continue
        it = items[vid]
        if "book" in ov:
            if ov["book"] and ov["book"] not in by_slug:
                problems.append(f"overrides.yml: {vid} points at unknown book '{ov['book']}'")
            it.book = ov["book"]
        for k in ("number", "topic", "subtopic", "source_lesson", "takeaways", "chapters", "hidden"):
            if k in ov:
                setattr(it, k, ov[k])
        if ov.get("title"):
            it.label = ov["title"]

    # Format facet.
    for it in items.values():
        if it.kind == "short":
            it.format = "short"
        elif "benefits" in it.collections or (it.collections and "crystal-clear" in it.collections and it.id in coll_by_slug["crystal-clear"]["clip_ids"]):
            it.format = "benefit"
        elif any(coll_by_slug[c].get("type") == "dawrah" for c in it.collections):
            it.format = "dawrah"
        elif any(coll_by_slug[c].get("type") == "flagship" for c in it.collections):
            it.format = "lesson"
        elif any(c in ("lectures", "live-qa", "khutbahs") for c in it.collections):
            it.format = "lecture"
        elif any(c in ("answers-to-important-questions", "fatawa-translation", "from-the-scholars") for c in it.collections):
            it.format = "answer"
        elif it.book:
            it.format = "lesson"
        else:
            it.format = "other"

    # Duplicate part numbers inside one edition are worth a human look.
    for b in books:
        for sec in b["sections"]:
            nums = {}
            for vid in sec["ids"]:
                n = lesson_number(items[vid].title)
                if n and n in nums and items[vid].book == b["slug"]:
                    warnings.append(f"{b['slug']} / {sec['label']}: lesson {n} appears twice ({nums[n]}, {vid})")
                nums.setdefault(n, vid)

    unplaced = [it for it in items.values()
                if not it.hidden and it.kind != "short" and not it.book and not it.collections]

    return Catalog(
        sciences=bdata.get("sciences", {}), levels=bdata.get("levels", {}),
        books=books, books_by_slug=by_slug, collections=collections, coll_by_slug=coll_by_slug,
        playlists=playlists, items=items, shorts_order=shorts_order, unplaced=unplaced, problems=problems,
        warnings=warnings,
    )
