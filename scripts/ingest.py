"""Bring the channel's videos and playlists into data/videos.json.

    python scripts/ingest.py              # YouTube Data API if YT_API_KEY is set, else yt-dlp
    python scripts/ingest.py --source raw # rebuild from the snapshots in data/raw/

The script only writes data/videos.json (machine-owned) and data/inbox.yml (videos
the rules could not place). It never touches books.yml, collections.yml or
overrides.yml: those are people's decisions. Existing fields are kept when a source
does not provide them, so an API run after a yt-dlp run fills in dates and
descriptions without losing anything.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import catalog  # noqa: E402

DATA = catalog.DATA
OUT = DATA / "videos.json"
API = "https://www.googleapis.com/youtube/v3/"


# ------------------------------------------------------------------ sources

def from_raw() -> dict:
    """Snapshots read from the channel pages in a browser (first seed of the site)."""
    res = {"playlists": {}, "videos": {}}
    with (DATA / "raw" / "playlists.tsv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            res["playlists"][row["id"]] = {"title": row["title"], "count": int(row["count"]), "items": []}
    for p in sorted((DATA / "raw").glob("pl_*.tsv")):
        pid = p.stem[3:]
        items = []
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            _, vid, dur, title = line.split("\t", 3)
            items.append(vid)
            res["videos"].setdefault(vid, {"title": title, "seconds": catalog.parse_clock(dur), "kind": "video"})
        res["playlists"].setdefault(pid, {"title": pid, "count": len(items)})["items"] = items
    shorts_pid = catalog.load_yaml("collections.yml").get("shorts_playlist")
    raw = DATA / "shorts" / "raw.tsv"
    if raw.exists():
        ids = []
        for line in raw.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) < 4 or not parts[0].isdigit():
                continue
            _, vid, dur, title = parts[:4]
            if vid in ids:
                continue
            ids.append(vid)
            res["videos"][vid] = {"title": title, "seconds": catalog.parse_clock(dur), "kind": "short"}
        res["playlists"].setdefault(shorts_pid, {"title": "Shorts", "count": len(ids)})["items"] = ids
    return res


def _api(path: str, **params) -> dict:
    params["key"] = os.environ["YT_API_KEY"]
    url = API + path + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def _iso_duration(s: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s or "")
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + se


def _api_playlist_items(pid: str) -> list:
    ids, token = [], None
    while True:
        p = {"part": "contentDetails", "playlistId": pid, "maxResults": 50}
        if token:
            p["pageToken"] = token
        try:
            r = _api("playlistItems", **p)
        except Exception as e:  # a deleted or private playlist should not stop the run
            print(f"  ! playlist {pid}: {e}", file=sys.stderr)
            return ids
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            return ids


def from_api() -> dict:
    """Full read with the YouTube Data API v3: a few hundred quota units a run."""
    res = {"playlists": {}, "videos": {}}
    token = None
    while True:
        p = {"part": "snippet,contentDetails", "channelId": catalog.CHANNEL_ID, "maxResults": 50}
        if token:
            p["pageToken"] = token
        r = _api("playlists", **p)
        for pl in r.get("items", []):
            res["playlists"][pl["id"]] = {"title": pl["snippet"]["title"],
                                          "count": pl["contentDetails"]["itemCount"]}
        token = r.get("nextPageToken")
        if not token:
            break
    # Playlists named in the hand-edited files may belong to a partner channel.
    wanted = set(res["playlists"])
    for b in catalog.load_yaml("books.yml").get("books", []):
        for ed in b.get("editions", []):
            wanted.update(ed.get("playlists", []))
    cdata = catalog.load_yaml("collections.yml")
    for c in cdata.get("collections", []):
        wanted.update(c.get("playlists", []) + c.get("clips", []))
    wanted.add(cdata.get("shorts_playlist"))
    for pid in sorted(x for x in wanted if x):
        items = _api_playlist_items(pid)
        res["playlists"].setdefault(pid, {"title": pid, "count": len(items)})["items"] = items
    uploads = _api_playlist_items(catalog.UPLOADS_PLAYLIST)
    all_ids = list(dict.fromkeys(uploads + [v for p in res["playlists"].values() for v in p.get("items", [])]))
    shorts = set(res["playlists"].get(cdata.get("shorts_playlist"), {}).get("items", []))
    for i in range(0, len(all_ids), 50):
        r = _api("videos", part="snippet,contentDetails", id=",".join(all_ids[i:i + 50]))
        for v in r.get("items", []):
            sec = _iso_duration(v["contentDetails"]["duration"])
            res["videos"][v["id"]] = {
                "title": v["snippet"]["title"],
                "seconds": sec,
                "published": v["snippet"]["publishedAt"][:10],
                "description": v["snippet"].get("description", "")[:2000],
                "kind": "short" if v["id"] in shorts or sec <= 60 else "video",
            }
    res["playlists"][catalog.UPLOADS_PLAYLIST] = {"title": "Uploads", "count": len(uploads), "items": uploads}
    return res


def _ytdlp(url: str) -> dict:
    out = subprocess.run(
        ["yt-dlp", "--flat-playlist", "-J", "--extractor-args", "youtubetab:approximate_date", url],
        capture_output=True, text=True, timeout=600,
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-500:])
    return json.loads(out.stdout)


_GONE = {"[private video]", "[deleted video]", "[unavailable video]"}


def _usable(e) -> bool:
    return bool(e and e.get("id") and e.get("title") and e["title"].strip().lower() not in _GONE)


def from_ytdlp() -> dict:
    """Keyless fallback: reads the public channel pages. Dates are approximate."""
    res = {"playlists": {}, "videos": {}}
    base = catalog.CHANNEL_URL
    for tab, kind in (("videos", "video"), ("streams", "video"), ("shorts", "short")):
        try:
            data = _ytdlp(f"{base}/{tab}")
        except Exception as e:
            print(f"  ! {tab}: {e}", file=sys.stderr)
            continue
        for e in data.get("entries") or []:
            if not _usable(e):
                continue
            ts = e.get("timestamp")
            res["videos"][e["id"]] = {
                "title": e.get("title", ""),
                "seconds": int(e.get("duration") or 0),
                "kind": kind,
                **({"published": dt.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")} if ts else {}),
            }
    pls = _ytdlp(f"{base}/playlists")
    wanted = {e["id"]: e.get("title", "") for e in (pls.get("entries") or []) if e and e.get("id")}
    for b in catalog.load_yaml("books.yml").get("books", []):
        for ed in b.get("editions", []):
            for p in ed.get("playlists", []):
                wanted.setdefault(p, p)
    cdata = catalog.load_yaml("collections.yml")
    for c in cdata.get("collections", []):
        for p in c.get("playlists", []) + c.get("clips", []):
            wanted.setdefault(p, p)
    wanted.setdefault(cdata.get("shorts_playlist"), "Shorts")
    for pid, title in wanted.items():
        try:
            data = _ytdlp(f"https://www.youtube.com/playlist?list={pid}")
        except Exception as e:
            print(f"  ! playlist {pid}: {e}", file=sys.stderr)
            continue
        ids = []
        for e in data.get("entries") or []:
            if not _usable(e):
                continue
            ids.append(e["id"])
            res["videos"].setdefault(e["id"], {"title": e.get("title", ""), "seconds": int(e.get("duration") or 0),
                                               "kind": "video"})
        res["playlists"][pid] = {"title": data.get("title") or title, "count": len(ids), "items": ids}
    return res


def refresh_shorts_topics(merged: dict) -> None:
    """Re-run the shorts topic rules so new shorts get a first-pass topic.

    Hand corrections in data/shorts/overrides.tsv always win over the rules."""
    pid = catalog.load_yaml("collections.yml").get("shorts_playlist")
    ids = list(merged["playlists"].get(pid, {}).get("items") or [])
    ids += [v for v, x in merged["videos"].items() if x.get("kind") == "short" and v not in ids]
    lines = []
    for n, vid in enumerate(ids, 1):
        v = merged["videos"].get(vid)
        if not v:
            continue
        m, s = divmod(int(v.get("seconds") or 0), 60)
        title = catalog.clean_title(v.get("title") or "").replace("\t", " ")
        lines.append(f"{n}\t{vid}\t{m}:{s:02d}\t{title}")
    sdir = DATA / "shorts"
    (sdir / "raw.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(sdir / "classify.py"), str(sdir / "raw.tsv"), str(sdir)], check=True)


# ------------------------------------------------------------------ merge

def merge(old: dict, new: dict) -> dict:
    out = {"playlists": dict(old.get("playlists", {})), "videos": dict(old.get("videos", {}))}
    for pid, p in new["playlists"].items():
        cur = dict(out["playlists"].get(pid, {}))
        cur.update({k: v for k, v in p.items() if v not in (None, "", [])})
        out["playlists"][pid] = cur
    for vid, v in new["videos"].items():
        cur = dict(out["videos"].get(vid, {}))
        for k, val in v.items():
            if val in (None, "", 0) and cur.get(k):
                continue
            if k == "kind" and cur.get("kind") == "short":
                continue
            cur[k] = val
        cur.setdefault("first_seen", dt.date.today().isoformat())
        out["videos"][vid] = cur
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["auto", "api", "ytdlp", "raw"], default="auto")
    args = ap.parse_args()
    src = args.source
    if src == "auto":
        src = "api" if os.environ.get("YT_API_KEY") else "ytdlp"
    print(f"Reading the channel with: {src}")
    new = {"raw": from_raw, "api": from_api, "ytdlp": from_ytdlp}[src]()

    old = catalog.load_videos()
    before = set(old.get("videos", {}))
    merged = merge(old, new)
    merged["source"] = src
    merged["updated"] = dt.date.today().isoformat()
    OUT.write_text(json.dumps(merged, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    added = [v for v in merged["videos"] if v not in before]
    if src != "raw":
        refresh_shorts_topics(merged)
    cat = catalog.load_catalog()
    inbox = [{"id": it.id, "title": it.title, "seconds": it.seconds,
              "url": f"https://www.youtube.com/watch?v={it.id}", "book": None}
             for it in sorted(cat.unplaced, key=lambda i: i.published or "", reverse=True)]
    (DATA / "inbox.yml").write_text(
        "# Videos the rules could not place in a book or collection.\n"
        "# To place one, add its id under `videos:` on a book edition (books.yml) or a collection\n"
        "# (collections.yml), or give it a `book:` in overrides.yml.\n"
        + catalog.yaml.safe_dump({"videos": inbox}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8")

    new_unplaced = [i for i in inbox if i["id"] in added]
    summary = [f"{len(added)} new videos, {len(new_unplaced)} need tags"]
    body = [f"## {summary[0]}", "", f"Source: `{src}` on {merged['updated']}.", ""]
    for vid in added[:60]:
        it = cat.items.get(vid)
        if not it:
            continue
        where = it.book or ", ".join(it.collections) or (f"short: {it.topic}" if it.kind == "short" else "**needs a tag**")
        body.append(f"- [{it.label}](https://www.youtube.com/watch?v={vid}) · {catalog.fmt_duration(it.seconds)} · {where}")
    if len(added) > 60:
        body.append(f"- … and {len(added) - 60} more")
    if cat.warnings:
        body += ["", "### Worth a look", "Two videos share a lesson number (often a part 2 or a re-upload). "
                 "Give one a `number:` in `data/overrides.yml` if the order is wrong.", ""]
        body += [f"- {w}" for w in cat.warnings[:40]]
    body += ["", "Unplaced videos are listed in `data/inbox.yml`. Shorts without a topic go to *Unsorted* "
             "until `data/shorts/shorts-topics.csv` is updated (run `classify.py`)."]
    (ROOT_SUMMARY := catalog.ROOT / ".ingest-summary.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    (catalog.ROOT / ".ingest-title.txt").write_text(summary[0] + "\n", encoding="utf-8")
    print(summary[0])
    print(f"Summary written to {ROOT_SUMMARY.name}")


if __name__ == "__main__":
    main()
