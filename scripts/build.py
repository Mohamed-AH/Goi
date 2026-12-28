"""Build the static site into dist/.

    python scripts/build.py            # full site for Cloudflare Pages
    python scripts/build.py --preview  # links end in index.html (for file previews)

No framework and no server: every book, collection and lesson gets a real HTML page,
and the browser-side scripts add search, progress and the player.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import catalog as C  # noqa: E402

ROOT = C.ROOT
SRC = ROOT / "src"
OUT = ROOT / "dist"


def stamp(rel: str) -> str:
    """Short content hash, so phones fetch a new stylesheet or script the day it changes."""
    import hashlib
    return hashlib.sha1((SRC / rel).read_bytes()).hexdigest()[:8]

h = lambda s: html.escape(str(s or ""), quote=True)  # noqa: E731

FORMAT_NAMES = OrderedDict([
    ("lesson", "Full lessons"), ("dawrah", "Dawrah sessions"), ("answer", "Q&A answers"),
    ("lecture", "Lectures"), ("benefit", "Benefits"), ("short", "Shorts"), ("post", "Written answers"), ("other", "Other"),
])

def emblem(root: str, size: int = 44) -> str:
    """The channel's own emblem: the gold book on a black disc."""
    return (f'<img class="emblem" src="{root}assets/img/emblem.png" alt="" width="{size}" height="{size}" '
            f'decoding="async">')


class Site:
    def __init__(self, preview: bool):
        self.preview = preview
        self.cat = C.load_catalog()
        self.cfg = C.load_yaml("site.yml")
        self.load_honorifics()
        self.pages: list[str] = []
        self.today = dt.date.today().isoformat()
        it = self.cat.items
        self.visible = {k: v for k, v in it.items() if not v.hidden}
        self.lastmod: dict = {}
        self.load_posts()
        self.rename_unsorted()

    # ------------------------------------------------------------ helpers
    HON = {"latin": {"r": "rahimahullah", "h": "hafidhahullah"},
           "arabic": {"r": "رحمه الله", "h": "حفظه الله"}}

    def load_honorifics(self):
        data = C.load_yaml("scholars.yml") or {}
        style = data.get("style", "latin")
        words = self.HON.get(style, self.HON["latin"])
        self.hon_map = {}
        for n in data.get("names", []):
            w = words.get(n.get("hon"))
            if w:
                cls = "hon ar" if style == "arabic" else "hon"
                lang = ' lang="ar" dir="rtl"' if style == "arabic" else ""
                self.hon_map[h(n["name"])] = f'<span class="{cls}"{lang}>{w}</span>'
        names = sorted(self.hon_map, key=len, reverse=True)
        # A name followed by an honorific already (from a title or description) is left alone.
        self.hon_re = re.compile("(" + "|".join(re.escape(x) for x in names) + r")(?![\w-])(?!,? *(?:rahima|hafi|حفظه|رحمه))") if names else None

    def hh(self, text) -> str:
        """Escape text and add the honorific after each scholar named in it."""
        out = h(text)
        if self.hon_re:
            out = self.hon_re.sub(lambda m: m.group(1) + " " + self.hon_map[m.group(1)], out)
        return out

    def write(self, path: str, body: str, *, title: str, desc: str = "", cls: str = "", head: str = "",
              nav: str = ""):
        depth = path.count("/")
        root = "/" if path == "404.html" else "../" * depth
        self._root = root
        full = OUT / path
        full.parent.mkdir(parents=True, exist_ok=True)
        page_title = f"{title} · {self.cfg['name']}" if title != self.cfg["name"] else title
        canon = self.cfg["base_url"].rstrip("/") + "/" + path.replace("index.html", "")
        robots = '<meta name="robots" content="noindex">' if self.cfg.get("noindex") else ""
        doc = f"""<!DOCTYPE html>
<html lang="en" data-root="{root}"{' data-ix="index.html"' if self.preview else ''}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{h(page_title)}</title>
<meta name="description" content="{h(desc or self.cfg['tagline'])}">
{robots}
<link rel="canonical" href="{h(canon)}">
<meta property="og:title" content="{h(page_title)}">
<meta property="og:description" content="{h(desc or self.cfg['tagline'])}">
<meta property="og:type" content="website">
<meta name="theme-color" content="#0c0a08">
<link rel="icon" href="{root}assets/img/favicon.png" type="image/png">
<link rel="apple-touch-icon" href="{root}assets/img/apple-touch-icon.png">
<link rel="preload" href="{root}assets/fonts/archivo-latin-variable.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{root}assets/css/site.css?v={stamp('css/site.css')}">
<link rel="alternate" type="application/rss+xml" title="New lessons" href="{root}feed.xml">
<script>try{{var t=localStorage.getItem('goi:theme');if(t)document.documentElement.dataset.theme=t}}catch(e){{}}</script>
{head}
</head>
<body class="{cls}">
<a class="skip" href="#main">Skip to content</a>
{self.header(nav)}
<main id="main">
{body}
</main>
{self.footer()}
<script src="{root}assets/js/app.js?v={stamp('js/app.js')}" defer></script>
</body>
</html>
"""
        full.write_text(doc, encoding="utf-8")
        self.pages.append(path)

    def u(self, target: str = "") -> str:
        """Relative link from the page being written. target is a site path like 'books/x/'."""
        t, _, frag = target.lstrip("/").partition("#")
        if self.preview and (t == "" or t.endswith("/")):
            t += "index.html"
        return (self._root or "./") + t + ("#" + frag if frag else "")

    def header(self, nav: str) -> str:
        links = [("books/", "Books", "books"), ("courses/", "Courses", "courses"),
                 ("questions/", "Questions", "questions"),
                 ("lessons/", "Search", "search"), ("mine/", "My study", "mine")]
        # The Dawrahs, Crystal Clear and other series sit under Courses.
        if nav in ("dawrah", "crystal"):
            nav = "courses"
        items = "".join(
            f'<a href="{self.u(p)}"{" aria-current=page" if nav == k else ""}>{n}</a>' for p, n, k in links)
        return f"""<header class="top">
 <div class="top-in">
  <a class="brand" href="{self.u('')}" aria-label="{h(self.cfg['name'])}, home">{emblem(self._root)}<span class="wm-box"><span class="wm">Garden of Ilm</span><span class="wm-ar" lang="ar">{h(self.cfg['ar'])}</span></span></a>
  <nav class="nav" aria-label="Main">{items}</nav>
  <button class="theme" type="button" aria-label="Switch light or dark" data-theme-toggle><span></span></button>
 </div>
</header>"""

    def footer(self) -> str:
        return f"""<footer class="foot">
 <div class="foot-in">
  <div class="foot-mark">{emblem(self._root, 52)}<div><b>Garden of Ilm</b> <span lang="ar">{h(self.cfg['ar'])}</span><br>Lessons of {self.hh(self.cfg['teacher'])}, in English, upon the way of the Salaf.</div></div>
  <div class="foot-links">
   <a href="{self.u('start/')}">Start here</a><a href="{self.u('books/')}">Books</a><a href="{self.u('courses/')}">Courses</a><a href="{self.u('questions/')}">Questions</a>
   <a href="{self.u('about/')}">About</a><a href="{h(self.cfg['channel'])}" rel="noopener">YouTube channel ↗</a>
   {self.sok_link(self.cfg['sok']['name'] + ' ↗') if self.cfg.get('sok') else ''}
  </div>
  <p class="foot-note">Every lesson is free. Videos play from the Garden of Ilm YouTube channel.</p>
 </div>
</footer>"""

    def thumb(self, vid: str, alt: str = "", size: str = "mqdefault") -> str:
        return (f'<img class="th" src="https://i.ytimg.com/vi/{h(vid)}/{size}.jpg" alt="{h(alt)}" loading="lazy" '
                f'decoding="async" width="320" height="180" onerror="this.remove()">')

    def wlink(self, vid: str, ctx: str = "") -> str:
        """Link to a lesson page. File previews skip the 800 short pages and open YouTube instead."""
        if self.preview and self.cat.items[vid].kind == "short":
            return f"https://www.youtube.com/shorts/{vid}"
        return self.u("watch/" + vid + "/") + ctx

    def book(self, slug):
        return self.cat.books_by_slug.get(slug)

    def lesson_count(self, b) -> int:
        """Lessons in the longest English explanation: the size of the course, not the sum of copies."""
        en = [s for s in b["sections"] if s["lang"] == "en"]
        return max([max(len(s["ids"]), s["expected"]) for s in en] or [0])

    def explanations(self, b) -> int:
        return len([s for s in b["sections"] if s["lang"] == "en"])

    def book_seconds(self, b) -> int:
        return sum(self.cat.items[v].seconds for s in b["sections"] if s["lang"] == "en" for v in s["ids"])

    def row(self, vid: str, num=None, label=None, meta="", ctx="") -> str:
        it = self.cat.items[vid]
        n = num if num is not None else (it.number or "")
        lab = label or self.title(vid)
        dur = C.fmt_duration(it.seconds)
        return (f'<li class="row" data-vid="{h(vid)}"><a href="{self.wlink(vid, ctx)}">'
                f'<span class="num">{h(n)}</span><span class="rt">{h(lab)}'
                f'{f"<small>{h(meta)}</small>" if meta else ""}</span>'
                f'<span class="dur">{h(dur)}</span><span class="tick" aria-hidden="true"></span></a></li>')

    # ------------------------------------------------------------ pages
    def build(self):
        if OUT.exists():
            shutil.rmtree(OUT)
        OUT.mkdir()
        shutil.copytree(SRC, OUT / "assets")
        self.home()
        self.books_index()
        for b in self.cat.books:
            self.book_page(b)
        self.dawrah_index()
        for c in self.cat.collections:
            if c.get("hidden"):
                continue
            if c["slug"] == "crystal-clear":
                self.crystal_clear(c)
            elif c.get("type") == "dawrah":
                self.dawrah_page(c)
            else:
                self.series_page(c)
        self.questions()
        self.answers()
        self.archive()
        self.start()
        self.courses()
        self.about()
        self.mine()
        self.not_found()
        for vid in self.visible:
            if not (self.preview and self.cat.items[vid].kind == "short"):
                self.watch(vid)
        self.data_files()
        print(f"Built {len(self.pages)} pages into {OUT.relative_to(ROOT)}/")
        if self.cat.problems:
            print("Problems found:\n  " + "\n  ".join(self.cat.problems))

    # ---------------------------------------------------------------- home
    def home(self):
        self._root = ""
        cat, cfg = self.cat, self.cfg
        lessons = [i for i in self.visible.values() if i.kind != "short"]
        shorts = [i for i in self.visible.values() if i.kind == "short"]
        n_books = len([b for b in cat.books if any(s["lang"] == "en" for s in b["sections"])])
        n_lessons = self.total_lessons()
        cc = cat.coll_by_slug["crystal-clear"]
        fd = cat.coll_by_slug["foundational-1445"]
        cc_sec = sum(cat.items[v].seconds for v in cc["ids"])
        fd_sec = sum(cat.items[v].seconds for v in fd["ids"])
        mods = "".join(
            f'<li><a href="{self.u("books/" + m["book"] + "/")}">{h(self.book(m["book"])["title"])}</a>'
            f'<span>{len(m["ids"])}</span></li>' for m in fd["module_list"])
        start = "".join(self.start_step(i, s, compact=True) for i, s in enumerate(cfg["start_path"], 1))
        shelf = "".join(self.cover(b) for b in cat.books if any(s["lang"] == "en" for s in b["sections"]))
        topics = self.topic_tree()
        tlist = "".join(
            f'<li><a href="{self.u("questions/" + self.slug(t) + "/")}"><span>{h(t)}</span><b>{n}</b></a></li>'
            for t, n in ((t, sum(len(x["v"]) + len(x["p"]) for x in subs.values())) for t, subs in self.qtree().items())
            if t not in ("Unsorted", self.BROAD))
        perks = "".join(f"<li><b>{h(t['lead'])}</b> {h(t['text'])}</li>" if isinstance(t, dict) else f"<li>{h(t)}</li>"
                        for t in cfg.get("benefits", []))
        latest = sorted((i for i in lessons if i.lang == "en" and i.published), key=lambda i: i.published, reverse=True)[:3]
        stack = "".join(self.thumb(i.id, "", "hqdefault") for i in reversed(latest))
        lat = "".join(
            f'<a class="vid" href="{self.wlink(i.id)}"><span class="vt">{self.thumb(i.id, "", "hqdefault")}'
            f'<b>{h(C.fmt_duration(i.seconds))}</b></span><span class="vm">{h(self.kind_label(i))}</span>'
            f'<span class="vh">{h(f"Lesson {i.number}" if i.book and i.number else self.title(i.id))}</span></a>' for i in latest)
        tag = h(cfg.get('headline') or cfg['tagline'])
        if cfg.get("tagline_mark") and h(cfg["tagline_mark"]) in tag:
            tag = tag.replace(h(cfg["tagline_mark"]), f'<span class="hl">{h(cfg["tagline_mark"])}</span>', 1)
        sok = self.sok_band()
        intro = ""
        if cfg.get("intro"):
            intro = '<p class="hero-lede">' + h(cfg["intro"].format(books=n_books, lessons=f"{n_lessons:,}", shorts=f"{len(shorts):,}")) + "</p>"
            cta = cfg.get("cta")
            if cta:
                intro += (f'<p class="hero-cta"><a class="btn" href="{self.u(cta["link"])}">{h(cta["label"])}</a>'
                          f'<a class="btn ghost" href="{self.u("start/")}">New here? Start here</a></p>')
        recent_shorts = [cat.items[v] for v in cat.shorts_order if v in self.visible and not cat.items[v].sensitive][:8]
        qs = "".join(
            f'<li><a href="{self.wlink(i.id)}"><span class="q">{h(i.label)}</span>' +
            (f'<small>{h(i.topic)}</small>' if i.topic and i.topic != self.BROAD else "") + '</a></li>' for i in recent_shorts)
        body = f"""
<section class="hero">
 <div class="wrap hero-in">
  <div class="hero-t">
   <p class="kicker">Garden of Ilm · Lessons of {self.hh(cfg['teacher'])}</p>
   <h1>{tag}</h1>
   {intro}
   <form class="bigsearch" action="{self.u('lessons/')}" role="search">
    <label class="sr" for="q">Search the lessons</label>
    <input id="q" name="q" type="search" autocomplete="off" placeholder="Tawheed, wudu, riba, a book…">
    <button type="submit">Search</button>
   </form>
   <p class="stats"><span><b>{n_books}</b> books</span><span><b>{n_lessons:,}</b> lessons</span><span><b>{len(shorts):,}</b> short answers</span><span><b>{len(self.posts):,}</b> written answers</span><span><b>Free</b> always</span></p>
   <div class="continue" data-continue hidden></div>
  </div>
  {f'<figure class="stack" aria-hidden="true">{stack}<figcaption>New on the channel</figcaption></figure>' if stack else ''}
 </div>
</section>
{f'<section class="perks"><ul class="wrap" aria-label="Why study here">{perks}</ul></section>' if perks else ''}
{self.benefit_band()}
{f"""<section class="wrap band latest">
 <div class="band-h"><h2>New on the channel</h2><a href="{self.u('lessons/')}">All lessons</a></div>
 <div class="vids">{lat}</div>
</section>""" if lat else ''}

<section class="wrap flagships">
 <a class="flag oxblood" href="{self.u('crystal-clear/')}" data-progress="{h(' '.join(cc['ids']))}">
  <span class="flag-k">Flagship series</span>
  <span class="flag-t">Replying Crystal Clear to the People of Takfeer</span>
  <span class="flag-m">{len(cc['ids'])} parts · {C.fmt_hours(cc_sec)} · {len(cc['clip_ids'])} short benefits</span>
  <span class="flag-d">{self.hh(cc['intro'])}</span>
  <span class="bar"><i></i></span>
  <span class="flag-go" data-go>Start with Part 1</span>
 </a>
 <div class="flag grove" data-progress="{h(' '.join(fd['ids']))}">
  <a class="flag-link" href="{self.u('dawrah/foundational-1445/')}">
   <span class="flag-k">Dawrah · {h(fd['year'])}</span>
   <span class="flag-t">The Foundational Dawrah</span>
   <span class="flag-m">15 days · {len(fd['ids'])} sessions · {len(fd['module_list'])} texts · {C.fmt_hours(fd_sec)}</span>
   <span class="bar"><i></i></span>
  </a>
  <ol class="mods">{mods}</ol>
 </div>
</section>

<section class="wrap band">
 <div class="band-h"><h2>Start here</h2><a href="{self.u('start/')}">The path for newcomers</a></div>
 <ol class="steps">{start}</ol>
</section>

<section class="shelf-band">
 <div class="wrap band-h"><h2>The shelf</h2><a href="{self.u('books/')}">All {n_books} books by science</a></div>
 <div class="covers scroller" tabindex="0" aria-label="Books">{shelf}</div>
</section>

<section class="wrap band two">
 <div>
  <div class="band-h"><h2>Questions, answered</h2><a href="{self.u('questions/')}">{len(shorts) + len(self.posts):,} answers by topic</a></div>
  <ul class="topics">{tlist}</ul>
 </div>
 <div>
  <div class="band-h"><h2>Newest answers</h2></div>
  <ul class="qlist">{qs}</ul>
 </div>
</section>
{sok}
"""
        site_ld = self.ld({"@context": "https://schema.org", "@type": "WebSite", "name": cfg["name"],
                           "alternateName": cfg.get("ar", ""), "url": cfg["base_url"].rstrip("/") + "/",
                           "inLanguage": "en", "description": cfg["tagline"]})
        self.write("index.html", body, title=cfg["name"], cls="home", head=site_ld,
                   desc=f"{cfg['tagline']} {n_books} classical texts, the Foundational Dawrah, Crystal Clear Reply "
                        f"and {len(shorts)} short answers from {cfg['teacher']}.")

    def benefit_band(self) -> str:
        """One of the Ustadh's short benefits from X, a different one each day (picked in the browser)."""
        pool = [r for r in self.posts if r["k"] == "note" and 70 <= len(r["a"]) <= 300 and not r.get("m")
                and re.search(r"[A-Za-z]{3}", r["a"]) and "http" not in r["a"] and r["tp"] != self.BROAD]
        pool = sorted(pool, key=lambda r: -r.get("lk", 0))[:40]
        if not pool:
            return ""
        items = "".join(
            f'<figure class="bday" data-bday{"" if i == 0 else " hidden"}><blockquote>{self.post_html(r["a"])}</blockquote>'
            f'<figcaption>{self.hh(self.cfg["teacher"])} · <a href="{self.u(self.post_url(r))}">{h(r["tp"])}</a></figcaption></figure>'
            for i, r in enumerate(pool))
        return (f'<section class="wrap band benefit"><div class="band-h"><h2>A benefit for today</h2>'
                f'<a href="{self.u("questions/")}">{len(self.posts):,} written answers by topic</a></div>{items}</section>')

    def kind_label(self, i) -> str:
        """A short line above a video card: its book, course or kind."""
        if i.book and self.book(i.book):
            return self.book(i.book)["title"]
        for c in self.cat.collections:
            if i.id in c.get("ids", []) and not c.get("hidden"):
                return c.get("short") or c["title"]
        return {"benefit": "Benefit", "dawrah": "Dawrah"}.get(i.format, "Lesson")

    def sok_link(self, text: str) -> str:
        sk = self.cfg.get("sok")
        return f'<a href="{h(sk["url"])}" rel="noopener">{h(text)}</a>' if sk else ""

    def sok_band(self) -> str:
        sk = self.cfg.get("sok")
        if not sk:
            return ""
        return f"""<section class="sok">
 <div class="wrap sok-in">
  <div><h2>Want a structured path?</h2>
  <p>{h(sk['pitch'])}</p></div>
  <a class="btn" href="{h(sk['url'])}" rel="noopener">Visit {h(sk['name'])} ↗</a>
 </div>
</section>"""

    def total_lessons(self) -> int:
        """Unique lessons known, plus the YouTube count for series not read yet."""
        seen, extra = set(), 0
        for b in self.cat.books:
            for s in b["sections"]:
                if s["lang"] != "en":
                    continue
                seen.update(s["ids"])
                if not s["ids"]:
                    extra += s["expected"]
        seen.update(self.cat.coll_by_slug["crystal-clear"]["ids"])
        return len(seen) + extra

    @staticmethod
    def tracks(b):
        """Each English explanation of a book as its own group, for progress."""
        en = [sec for sec in b["sections"] if sec["lang"] == "en" and sec["ids"]]
        return "|".join(" ".join(sec["ids"]) for sec in en), "|".join(sec["label"] for sec in en)

    def book_playlists(self) -> set:
        out = set()
        for b in self.cat.books:
            for s in b["sections"]:
                if s["lang"] == "en":
                    out.update(s["playlists"])
        for c in self.cat.collections:
            if c.get("type") in ("flagship", "dawrah"):
                out.update(c.get("playlists", []))
        return out

    @staticmethod
    def slug(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", C.fold(s.replace("Q&A", "QA"))).strip("-")

    def cover(self, b) -> str:
        """A book shown face-on, with its whole title, so nothing is cut on a phone."""
        n = self.lesson_count(b)
        sci = self.cat.sciences.get(b["science"], {}).get("name", "")
        ids, labels = self.tracks(b)
        author = f'<span class="cv-a">{self.hh(b["author"])}</span>' if b.get("author") else ""
        return (f'<a class="cover" href="{self.u("books/" + b["slug"] + "/")}" data-level="{h(b["level"])}" '
                f'data-progress="{h(ids)}" data-labels="{h(labels)}" style="--tint:{h(b.get("tint", "#2a2a2a"))}">'
                f'<span class="cv-frame"><span class="cv-ar" lang="ar">{h(b.get("ar", ""))}</span>'
                f'<span class="cv-t">{h(b["title"])}</span>{author}</span>'
                f'<span class="cv-f"><span class="cv-n">{n} {"lesson" if n == 1 else "lessons"}</span>'
                f'<span class="bar"><i></i></span><small class="cv-p" data-pct></small></span>'
                f'<span class="sr">{h(sci)}</span></a>')

    def start_step(self, i, s, compact=False) -> str:
        if s.get("book"):
            b = self.book(s["book"])
            link, title, ar, n = "books/" + b["slug"] + "/", b["title"], b.get("ar", ""), self.lesson_count(b)
            meta = f'{h(b.get("en", ""))}'
            k = self.explanations(b)
            ex = f" · {k} explanations" if k > 1 else ""
        else:
            c = self.cat.coll_by_slug[s["collection"]]
            link, title, ar, n = "dawrah/" + c["slug"] + "/", c["title"], c.get("ar", ""), len(c["ids"])
            meta = h(c.get("year", ""))
            ex = ""
        return (f'<li class="step"><a href="{self.u(link)}"><span class="step-n">{i}</span>'
                f'<span class="step-t">{h(title)}</span><span class="step-m">{meta}</span>'
                + ("" if compact else '<span class="step-note">' + h(s.get("note", "")) + '</span>') +
                f'<span class="step-c">{n} lessons{ex}</span></a></li>')

    def topic_tree(self):
        tree: "OrderedDict[str, tuple]" = OrderedDict()
        raw = {}
        for vid in self.cat.shorts_order:
            it = self.cat.items[vid]
            if it.hidden:
                continue
            t = it.topic or "Unsorted"
            raw.setdefault(t, OrderedDict()).setdefault(it.subtopic or t, []).append(vid)
        order = sorted(raw, key=lambda t: (t in ("Unsorted", self.BROAD), t == "About the channel",
                                           -sum(len(v) for v in raw[t].values())))
        for t in order:
            subs = OrderedDict(sorted(raw[t].items(), key=lambda kv: -len(kv[1])))
            tree[t] = (sum(len(v) for v in subs.values()), subs)
        return tree

    # ---------------------------------------------------------------- books
    def books_index(self):
        self._root = "../"
        cat = self.cat
        levels = "".join(f'<button type="button" data-level="{k}">{h(v)}</button>' for k, v in cat.levels.items())
        rows = []
        for key, sci in cat.sciences.items():
            bs = [b for b in cat.books if b["science"] == key and any(s["lang"] == "en" for s in b["sections"])]
            if not bs:
                continue
            rows.append(f"""<section class="shelf-row" id="{key}">
 <header><h2>{h(sci['name'])}</h2><p class="ar" lang="ar">{h(sci['ar'])}</p><p>{h(sci['blurb'])}</p></header>
 <div class="covers">{''.join(self.cover(b) for b in bs)}</div>
</section>""")
        de = [b for b in cat.books if any(s["lang"] == "de" for s in b["sections"])]
        de_html = "".join(
            f'<li><a href="{self.u("books/" + b["slug"] + "/")}#deutsch">{h(b["title"])}</a></li>' for b in de)
        body = f"""
<section class="wrap page-h">
 <h1>Books</h1>
 <p class="lede">Every text the Ustadh teaches on the channel, one book each, however many playlists it is spread across on YouTube. The gold line on a book fills as you finish its lessons.</p>
 <div class="chips" data-level-filter role="group" aria-label="Filter by level"><button type="button" data-level="" aria-pressed="true">All levels</button>{levels}</div>
</section>
<div class="wrap shelves">{''.join(rows)}</div>
<section class="wrap band">
 <div class="band-h"><h2>Auf Deutsch</h2></div>
 <ul class="inline-list">{de_html}</ul>
</section>"""
        self.write("books/index.html", body, title="Books", nav="books",
                   desc="The classical texts taught on Garden of Ilm, by science and level.")

    def book_page(self, b):
        self._root = "../../"
        cat = self.cat
        sci = cat.sciences.get(b["science"], {})
        en_ids = [v for s in b["sections"] if s["lang"] == "en" for v in s["ids"]]
        tr_ids, tr_labels = self.tracks(b)
        secs = []
        tabs = []
        for i, s in enumerate(b["sections"]):
            sid = "deutsch" if s["lang"] == "de" else f"ed{i + 1}"
            count = len(s["ids"]) or s["expected"]
            tabs.append(f'<a href="#{sid}" class="tab">{self.hh(s["label"])} <span class="tab-n">{count}</span></a>')
            if s["ids"]:
                lis = "".join(self.row(v, num=cat.items[v].number if cat.items[v].book == b["slug"] else n,
                                       label=self.row_label(v, b), meta=self.dayline(v))
                              for n, v in enumerate(s["ids"], 1))
                missing = s["expected"] - len(s["ids"])
                more = (f'<p class="note">{missing} more on YouTube arrive with the next sync.</p>'
                        if missing > 2 else "")
                inner = f'<ol class="rows">{lis}</ol>{more}'
            else:
                pl = s["playlists"][0] if s["playlists"] else ""
                inner = (f'<div class="pending"><p>{s["expected"]} lessons. The lesson list arrives with the next sync '
                         f'from YouTube; until then you can follow them in order there.</p>'
                         f'<a class="btn ghost" href="https://www.youtube.com/playlist?list={h(pl)}" rel="noopener">'
                         f'Open the playlist on YouTube ↗</a></div>')
            prog = ' data-progress="' + h(" ".join(s["ids"])) + '"' if s["ids"] else ""
            secs.append(f'<section class="edition" id="{sid}"{" lang=de" if s["lang"] == "de" else ""}{prog}>'
                        f'<h2><span class="ed-t">{self.hh(s["label"])}</span><span class="ed-c">{count} {"lessons" if count != 1 else "lesson"}'
                        f'<small class="ed-pct" data-pct></small></span></h2>{inner}</section>')
        sec = self.book_seconds(b)
        n = self.lesson_count(b)
        facts = [f"<dt>Science</dt><dd><a href='{self.u('books/')}#{b['science']}'>{h(sci.get('name', ''))}</a></dd>",
                 f"<dt>Level</dt><dd>{h(cat.levels.get(b['level'], ''))}</dd>"]
        if b.get("author"):
            facts.insert(0, f"<dt>Author</dt><dd>{self.hh(b['author'])}</dd>")
        k = self.explanations(b)
        facts.append(f"<dt>Lessons</dt><dd>{n}{' · ' + C.fmt_hours(sec) if sec else ''}</dd>")
        if k > 1:
            facts.append(f"<dt>Explanations</dt><dd>{k} on the channel</dd>")
        dawrahs = [c for c in cat.collections if c.get("module_list") and any(m["book"] == b["slug"] for m in c["module_list"])]
        dlinks = "".join(f'<a class="pill" href="{self.u("dawrah/" + c["slug"] + "/")}">Part of {h(c["title"])}, {h(c.get("year", ""))}</a>' for c in dawrahs)
        body = f"""
<section class="book-h" style="--tint:{h(b.get('tint', '#2a2a2a'))}" data-progress="{h(tr_ids)}" data-labels="{h(tr_labels)}">
 <div class="wrap book-h-in">
  <p class="crumbs"><a href="{self.u('books/')}">Books</a> / <a href="{self.u('books/')}#{b['science']}">{h(sci.get('name', ''))}</a></p>
  <p class="ar-title" lang="ar">{h(b.get('ar', ''))}</p>
  <h1>{h(b['title'])}</h1>
  {f"<p class='en'>{self.hh(b['en'])}</p>" if b.get('en') else ''}
  <dl class="facts">{''.join(facts)}</dl>
  {self.finished_note(b) if en_ids else ''}
  <div class="book-act"><a class="btn" data-resume href="{self.u('watch/' + en_ids[0] + '/') if en_ids else '#ed1'}">{'Start with lesson 1' if en_ids else 'See the lessons'}</a><span class="bar wide"><i></i></span><span class="pct" data-pct></span></div>
  {dlinks}
 </div>
</section>
<div class="wrap">
 {f'<nav class="tabs" aria-label="Explanations of this text">{"".join(tabs)}</nav>' if len(tabs) > 1 else ''}
 {''.join(secs)}
</div>"""
        self.write(f"books/{b['slug']}/index.html", body, title=b["title"], nav="books",
                   desc=f"{b['title']} ({b.get('en', '')}) by {b.get('author', '')}: {n} lessons in English with {self.cfg['teacher']}.")

    def finished_note(self, b) -> str:
        """Shown by the script once any English explanation is finished."""
        sk = self.cfg.get("sok")
        more = (f'<p>Want a structured path with notes and a live Q&amp;A with the Ustadh? '
                f'{self.sok_link("See " + sk["name"])}.</p>') if sk else ""
        return f"""<div class="finished" data-finished hidden>
   <p class="fin-t">You have finished {h(b['title'])}. May Allah bless what you learned.</p>
   <p>Did you understand it well? Go back over any lesson you are unsure of, then take the next book from the <a href="{self.u('books/')}#{h(b['science'])}">shelf</a>.</p>
   {more}
  </div>"""

    def title(self, vid) -> str:
        """The name a lesson goes by everywhere on the site."""
        it = self.cat.items[vid]
        if "crystal-clear" in it.collections and vid in self.cat.coll_by_slug["crystal-clear"]["ids"]:
            return self.cc_label(vid)
        if C.dawrah_day(it.title):
            return self.dawrah_title(vid)
        return it.label

    def row_label(self, vid, b) -> str:
        if C.dawrah_day(self.cat.items[vid].title):
            n = C.lesson_number(self.cat.items[vid].title)
            return f"Lesson {n}" if n else "Session"
        lab = self.cat.items[vid].label
        lab = re.sub(r"^\s*(lesson|lektion|folge)\s*\d+\s*[:|-]?\s*", "", lab, flags=re.I)
        return lab or self.cat.items[vid].label

    # -------------------------------------------------------------- dawrahs
    def dawrah_index(self):
        self._root = "../"
        cs = [c for c in self.cat.collections if c.get("type") == "dawrah" and not c.get("hidden")]
        cs.sort(key=lambda c: (c.get("status") != "live", c.get("slug") != "foundational-1445"))
        rows = []
        for c in cs:
            n = len(c["ids"]) or c["expected"]
            live = '<span class="live">Live now</span>' if c.get("status") == "live" else ""
            rows.append(f"""<li class="drow {h(c.get('colour', 'ink'))}"><a href="{self.u('dawrah/' + c['slug'] + '/')}">
 <span class="dy">{h(c.get('year', ''))}</span>
 <span class="dt">{h(c['title'])}{live}</span>
 <span class="dm">{n} sessions{' · ' + str(len(c['module_list'])) + ' texts' if c.get('module_list') else ''}{' · with ' + h(c['partner']) if c.get('partner') else ''}</span>
 <span class="dd">{self.hh(c.get('intro', ''))}</span></a></li>""")
        series = [c for c in self.cat.collections if c.get("type") == "series" and not c.get("hidden")]
        srows = "".join(f'<li><a href="{self.u("series/" + c["slug"] + "/")}"><span>{h(c["title"])}</span>'
                        f'<b>{len(c["ids"]) or c["expected"]}</b></a></li>' for c in series)
        body = f"""
<section class="wrap page-h">
 <h1>Dawrahs</h1>
 <p class="lede">Intensive courses taught over days: a set of texts, in a set order, from the first session to the last. Pick one and the site keeps your place.</p>
</section>
<div class="wrap"><ol class="dlist">{''.join(rows)}</ol></div>
<section class="wrap band"><div class="band-h"><h2>Other series</h2></div><ul class="topics">{srows}</ul></section>"""
        self.write("dawrah/index.html", body, title="Dawrahs", nav="dawrah",
                   desc="The Foundational Dawrah, the Ramadan Dawrahs and the live special lessons.")

    def dawrah_page(self, c):
        self._root = "../../"
        cat = self.cat
        ids = c["ids"]
        secs = sum(cat.items[v].seconds for v in ids)
        ctx = f"?c={c['slug']}"
        views = ""
        if c.get("module_list"):
            mods = []
            for i, m in enumerate(c["module_list"], 1):
                b = self.book(m["book"])
                lis = "".join(self.row(v, num=n, label=self.dawrah_label(v, b), meta=self.dayline(v), ctx=ctx)
                              for n, v in enumerate(m["ids"], 1))
                mods.append(f"""<section class="module" data-progress="{h(' '.join(m['ids']))}">
 <header><span class="mod-n">{i}</span><div><h3><a href="{self.u('books/' + b['slug'] + '/')}">{h(b['title'])}</a></h3>
 <p>{self.hh(b.get('en', ''))}{' · ' + self.hh(b['author']) if b.get('author') else ''}</p></div>
 <span class="mod-c">{len(m['ids'])} {'sessions' if len(m['ids']) != 1 else 'session'}</span><span class="bar"><i></i></span></header>
 <ol class="rows">{lis}</ol></section>""")
            days = OrderedDict()
            for v in ids:
                d = C.dawrah_day(cat.items[v].title)
                days.setdefault(d[0] if d else 0, []).append(v)
            dhtml = []
            for d, vs in days.items():
                lis = "".join(self.row(v, num=(C.dawrah_day(cat.items[v].title) or (0, ""))[1],
                                       label=self.dawrah_title(v), ctx=ctx) for v in vs)
                dhtml.append(f'<section class="day"><h3>{"Day " + str(d) if d else "Introduction"}</h3><ol class="rows">{lis}</ol></section>')
            intro = "".join(self.row(v, num="·", ctx=ctx) for v in c.get("intro_ids", []))
            views = f"""
<div class="viewtabs" role="tablist" aria-label="View">
 <button role="tab" aria-selected="true" aria-controls="by-text" id="t-text">By text</button>
 <button role="tab" aria-selected="false" aria-controls="by-day" id="t-day">Day by day</button>
</div>
{f'<ol class="rows intro-row">{intro}</ol>' if intro else ''}
<div id="by-text" role="tabpanel" aria-labelledby="t-text" class="modules">{''.join(mods)}</div>
<div id="by-day" role="tabpanel" aria-labelledby="t-day" class="days" hidden>{''.join(dhtml)}</div>"""
        else:
            if ids:
                views = f'<ol class="rows">{"".join(self.row(v, num=n, ctx=ctx) for n, v in enumerate(ids, 1))}</ol>'
            else:
                views = self.pending(c)
        first = ids[0] if ids else None
        live = '<span class="live">Live now</span>' if c.get("status") == "live" else ""
        body = f"""
<section class="coll-h {h(c.get('colour', 'ink'))}" data-progress="{h(' '.join(ids))}">
 <div class="lattice" aria-hidden="true"></div>
 <div class="wrap coll-h-in">
  <p class="crumbs"><a href="{self.u('dawrah/')}">Dawrahs</a>{' / ' + h(c.get('year', '')) if c.get('year') else ''}</p>
  <h1>{h(c['title'])}{live}</h1>
  {f"<p class='sub'>{self.hh(c['sub'])}</p>" if c.get('sub') else ''}
  <p class="lede">{self.hh(c.get('intro', ''))}{(' ' + self.sok_link('Visit ' + self.cfg['sok']['name'] + ' ↗')) if self.cfg.get('sok') and c.get('partner') == self.cfg['sok']['name'] else ''}</p>
  <p class="coll-m"><b>{len(ids) or c['expected']}</b> sessions{f" <i></i> <b>{len(c['module_list'])}</b> texts" if c.get('module_list') else ''}{f' <i></i> <b>{C.fmt_hours(secs)}</b>' if secs else ''}{' <i></i> with ' + h(c['partner']) if c.get('partner') else ''}</p>
  <div class="book-act">{f'<a class="btn" data-resume data-ctx="{ctx}" href="{self.wlink(first)}{ctx}">Start with session 1</a>' if first else ''}<span class="bar wide"><i></i></span><span class="pct" data-pct></span></div>
 </div>
</section>
<div class="wrap coll-body">{views}</div>"""
        self.write(f"dawrah/{c['slug']}/index.html", body, title=c["title"], nav="dawrah",
                   desc=c.get("intro", c["title"]))

    def pending(self, c) -> str:
        pl = (c.get("playlists") or [""])[0]
        return (f'<div class="pending"><p>{c["expected"]} videos. The list arrives with the next sync from YouTube.</p>'
                f'<a class="btn ghost" href="https://www.youtube.com/playlist?list={h(pl)}" rel="noopener">Open the playlist on YouTube ↗</a></div>')

    def dawrah_label(self, vid, b) -> str:
        t = self.cat.items[vid].label
        t = re.sub(r"^(The )?" + re.escape(b["title"]) + r"\s*", "", t, flags=re.I)
        n = C.lesson_number(self.cat.items[vid].title)
        return f"Lesson {n}" if n else (t or "Session")

    def dawrah_title(self, vid) -> str:
        it = self.cat.items[vid]
        b = self.book(it.book) if it.book else None
        n = C.lesson_number(it.title)
        return f"{b['title']}{', lesson ' + str(n) if n else ''}" if b else it.label

    def dayline(self, vid) -> str:
        d = C.dawrah_day(self.cat.items[vid].title)
        return f"Day {d[0]}, session {d[1]}" if d else ""

    def crystal_clear(self, c):
        self._root = "../"
        cat = self.cat
        ids = c["ids"]
        secs = sum(cat.items[v].seconds for v in ids)
        ctx = "?c=crystal-clear"
        parts = "".join(
            self.row(v, num=C.lesson_number(cat.items[v].title) or n, ctx=ctx,
                     label=self.cc_label(v)) for n, v in enumerate(ids, 1))
        clips = "".join(self.row(v, num="", ctx="") for v in c["clip_ids"])
        missing = c["clips_expected"] - len(c["clip_ids"])
        body = f"""
<section class="coll-h oxblood cc" data-progress="{h(' '.join(ids))}">
 <div class="wrap coll-h-in">
  <p class="crumbs">Flagship series</p>
  <p class="ar-title" lang="ar">{h(c.get('ar', ''))}</p>
  <h1>Replying <em>Crystal Clear</em> to the People of Takfeer</h1>
  <p class="lede">{self.hh(c['intro'])}</p>
  <p class="coll-m"><b>{len(ids)}</b> parts <i></i> <b>{C.fmt_hours(secs)}</b> <i></i> <b>{len(c['clip_ids'])}</b> short benefits</p>
  <div class="book-act"><a class="btn" data-resume data-ctx="{ctx}" href="{self.u('watch/' + ids[0] + '/')}{ctx}">Start with Part 1</a><span class="bar wide"><i></i></span><span class="pct" data-pct></span></div>
 </div>
</section>
<div class="wrap two-col">
 <section><h2 class="h2">The parts, in order</h2><ol class="rows parts">{parts}</ol></section>
 <aside><h2 class="h2">Benefits from the series</h2><p class="note">Short extracts, a few minutes each. A good way in before Part 1.</p><ol class="rows small">{clips}</ol>
 {f'<p class="note">{missing} more benefits arrive with the next sync.</p>' if missing > 0 else ''}</aside>
</div>"""
        self.write("crystal-clear/index.html", body, title="Crystal Clear Reply", nav="crystal", cls="cc-page",
                   desc=f"Replying Crystal Clear to the People of Takfeer: all {len(ids)} parts in order, with benefits.")

    def cc_label(self, vid) -> str:
        it = self.cat.items[vid]
        n = C.lesson_number(it.title)
        extra = re.sub(r"^.*Takfeer\s*-?\s*", "", it.title) if "-" in it.title else ""
        return f"Part {n}" + (f": {extra.strip()}" if extra.strip() else "") if n else it.label

    def series_page(self, c):
        self._root = "../../"
        ids = c["ids"]
        lis = "".join(self.row(v, num=n, ctx=f"?c={c['slug']}") for n, v in enumerate(ids, 1)) if ids else ""
        body = f"""
<section class="wrap page-h">
 <p class="crumbs"><a href="{self.u('dawrah/')}">Series</a></p>
 <h1{' lang=ar' if c.get('lang') == 'ar' else ''}>{h(c['title'])}</h1>
 {f"<p class='lede'>{self.hh(c['sub'])}</p>" if c.get('sub') else ''}
</section>
<div class="wrap">{f'<ol class="rows">{lis}</ol>' if ids else self.pending(c)}</div>"""
        self.write(f"series/{c['slug']}/index.html", body, title=c["title"], nav="dawrah")

    # ------------------------------------------------------------ questions
    # ------------------------------------------------------------ questions: videos and written answers
    def load_posts(self):
        """The Ustadh's posts on X (data/posts/posts.json, written by scripts/posts.py)."""
        p = C.DATA / "posts" / "posts.json"
        raw = json.loads(p.read_text(encoding="utf-8"))["posts"] if p.exists() else []
        self.posts = [r for r in raw if not r.get("hide") and not r.get("hold")]
        self.post_by_id = {r["i"]: r for r in self.posts}

    # The topic rules leave some answers in no topic. Visitors see them as one broad topic of its own.
    BROAD, BROAD_SUB = "Broader Q&A", "Questions on many subjects"

    def rename_unsorted(self):
        for it in self.cat.items.values():
            if it.kind == "short" and (it.topic or "Unsorted") == "Unsorted":
                it.topic, it.subtopic = self.BROAD, self.BROAD_SUB
        for r in self.posts:
            if r["tp"] == "Unsorted":
                r["tp"], r["st"] = self.BROAD, self.BROAD_SUB

    def qtree(self):
        """topic -> subtopic -> {"v": short video ids, "p": written posts}, biggest topics first."""
        raw: dict = {}
        for vid in self.cat.shorts_order:
            it = self.cat.items[vid]
            if not it.hidden:
                t = it.topic or "Unsorted"
                raw.setdefault(t, {}).setdefault(it.subtopic or t, {"v": [], "p": []})["v"].append(vid)
        for r in sorted(self.posts, key=lambda r: (-r.get("lk", 0), r["i"])):
            raw.setdefault(r["tp"], {}).setdefault(r["st"] or r["tp"], {"v": [], "p": []})["p"].append(r)
        size = lambda subs: sum(len(x["v"]) + len(x["p"]) for x in subs.values())
        order = sorted(raw, key=lambda t: (t in ("Unsorted", self.BROAD), t == "About the channel", -size(raw[t])))
        return OrderedDict((t, OrderedDict(sorted(raw[t].items(), key=lambda kv: -(len(kv[1]["v"]) + len(kv[1]["p"])))))
                           for t in order)

    def post_url(self, r) -> str:
        return ("answers/" + r["s"] + "/") if r["pg"] else ("questions/" + self.slug(r["tp"]) + "/#p-" + r["i"])

    def post_html(self, text: str) -> str:
        """His words as he wrote them: links made clickable, Arabic lines set right to left."""
        out = []
        for line in text.split("\n"):
            esc = h(line)

            def link(m):
                url = html.unescape(m.group(0))
                yt = re.search(r"(?:youtu\.be/|v=|shorts/)([\w-]{11})", url)
                if yt and yt.group(1) in self.visible:
                    return f'<a href="{self.wlink(yt.group(1))}">{h(self.title(yt.group(1)))}</a>'
                short = re.sub(r"^https?://(www\.)?", "", url)
                short = short if len(short) <= 40 else short[:38] + "…"
                return f'<a href="{h(url)}" rel="noopener nofollow">{h(short)}</a>'
            esc = re.sub(r"https?://[^\s<]+", link, esc)
            if re.search(r"[\u0600-\u06FF]", line) and not re.search(r"[A-Za-z]{3}", re.sub(r"https?://\S+", "", line)):
                esc = f'<span class="ar-line" lang="ar" dir="rtl">{esc}</span>'
            out.append(esc)
        return "<br>".join(out)

    def post_row(self, r) -> str:
        date = dt.date.fromisoformat(r["d"]).strftime("%-d %b %Y")
        meta = (f'<time datetime="{r["d"]}">{date}</time>'
                + (f' · <a href="{self.u(self.post_url(r))}">Open</a>' if r["pg"] else "")
                + f' · <a href="https://x.com/Alhaqqan90/status/{r["i"]}" rel="noopener">On X</a>')
        if r["k"] == "qa":
            lab = "Question" if r.get("qk") == "ask" else "In reply to"
            return (f'<li class="qrow pq" id="p-{r["i"]}"><p class="pq-q"><span>{lab}</span>{h(r["t"])}</p>'
                    f'<div class="pq-a">{self.post_html(r["a"])}</div><p class="pq-m">{meta}</p></li>')
        return (f'<li class="qrow pb" id="p-{r["i"]}"><blockquote class="pq-a">{self.post_html(r["a"])}</blockquote>'
                f'<p class="pq-m">{meta}</p></li>')

    def short_row(self, v) -> str:
        it = self.cat.items[v]
        return (f'<li class="qrow" data-vid="{h(v)}" data-t="{h(C.fold(it.label))}">'
                f'<a href="{self.wlink(v)}"><span class="q">{h(it.label)}</span>'
                f'<span class="dur">{C.fmt_duration(it.seconds)}</span><span class="tick" aria-hidden="true"></span></a></li>')

    def ld(self, obj) -> str:
        return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False).replace("</", "<\\/") + "</script>"

    def crumbs_ld(self, trail) -> str:
        base = self.cfg["base_url"].rstrip("/") + "/"
        return self.ld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": base + u} for i, (n, u) in enumerate(trail, 1)]})

    def questions(self):
        tree = self.qtree()
        n_v = sum(len(x["v"]) for subs in tree.values() for x in subs.values())
        n_p = sum(len(x["p"]) for subs in tree.values() for x in subs.values())
        cards = []
        for t, subs in tree.items():
            v = sum(len(x["v"]) for x in subs.values())
            p = sum(len(x["p"]) for x in subs.values())
            parts = ([f"{v} video{'s' if v != 1 else ''}"] if v else []) + ([f"{p} written"] if p else [])
            self._root = "../"
            names = ", ".join(list(subs)[:4]) if t != self.BROAD else "Answers on subjects beyond the topics above"
            cards.append(f'<li><a href="{self.u("questions/" + self.slug(t) + "/")}"><b>{h(t)}</b>'
                         f'<span class="tc-n">{" · ".join(parts)}</span><span class="tc-s">{h(names)}</span></a></li>')
            self.topic_page(t, subs)
        self._root = "../"
        body = f"""
<section class="wrap page-h">
 <h1>Questions</h1>
 <p class="lede">{n_v} short video answers and {n_p:,} written answers from the Ustadh, sorted into {len([t for t in tree if t != self.BROAD])} topics: prayer, marriage, money, games, belief and more.</p>
 <form class="bigsearch" action="{self.u('lessons/')}" role="search">
  <label class="sr" for="qq">Search the questions</label>
  <input id="qq" name="q" type="search" autocomplete="off" placeholder="Combine prayers, music, crypto…">
  <button type="submit">Search</button>
 </form>
</section>
<div class="wrap"><ul class="tcards">{''.join(cards)}</ul>
<p class="note qsrc">The written answers are the Ustadh's own posts on X, answering questions people sent him. Each one links back to the post. The asker's name is left out.</p></div>"""
        self.write("questions/index.html", body, title="Questions", nav="questions",
                   head=self.crumbs_ld([("Questions", "questions/")]),
                   desc=f"{n_v} short video answers and {n_p:,} written answers by topic from {self.cfg['teacher']}.")

    def topic_page(self, t, subs):
        sid = self.slug(t)
        self._root = "../../"
        idx, blocks = [], []
        total = 0
        for s, x in subs.items():
            n = len(x["v"]) + len(x["p"])
            total += n
            ss = sid + "-" + self.slug(s) if s != t else sid + "-all"
            idx.append(f'<li><a href="#{ss}">{h(s)} <span>{n}</span></a></li>')
            vids = (f'<ul class="qrows">{"".join(self.short_row(v) for v in x["v"])}</ul>') if x["v"] else ""
            posts = (f'<ul class="qrows posts">{"".join(self.post_row(r) for r in x["p"])}</ul>') if x["p"] else ""
            vh = f'<h3 class="kind">Short videos <span>{len(x["v"])}</span></h3>' if x["v"] and x["p"] else ""
            ph = f'<h3 class="kind">Written answers <span>{len(x["p"])}</span></h3>' if x["p"] and x["v"] else ""
            support = ""
            if s == "Hard feelings and hard questions":
                support = ('<aside class="support"><p><b>If you are struggling right now,</b> please talk to someone you trust, '
                           'a parent, an imam or a doctor, today. If you are in danger, call your local emergency number. '
                           'You are not alone, and reaching out is not a weakness.</p></aside>')
            blocks.append(f'<section class="sub" id="{ss}"><h2>{h(s)} <span>{n}</span></h2>{support}{vh}{vids}{ph}{posts}</section>')
        note = ""
        body = f"""
<section class="wrap page-h">
 <p class="crumbs"><a href="{self.u('questions/')}">Questions</a></p>
 <h1>{h(t)}</h1>
 <p class="lede">{total} answers from the Ustadh{" on subjects beyond the other topics" if t == self.BROAD else ""}: short videos and his written answers to questions people asked him.</p>
 {note}
 <div class="filter"><label class="sr" for="qf">Filter this topic</label><input id="qf" type="search" placeholder="Filter {h(t if "Q&A" in t else t.lower())}…" autocomplete="off" data-qfilter><span data-qcount></span></div>
</section>
<div class="wrap qgrid">
 <nav class="qindex" aria-label="Subtopics"><ol>{''.join(idx)}</ol></nav>
 <div class="qbody topic">{''.join(blocks)}<p class="empty" data-qempty hidden>Nothing here matches. Try fewer words, or <a href="{self.u('lessons/')}">search everything</a>.</p></div>
</div>"""
        self.write(f"questions/{sid}/index.html", body, title=f"{t}: questions answered", nav="questions",
                   head=self.crumbs_ld([("Questions", "questions/"), (t, f"questions/{sid}/")]),
                   desc=f"{total} answers on {t.lower()} from {self.cfg['teacher']}: short videos and written answers.")

    def answer_page(self, r, tree):
        self._root = "../../"
        tsl = self.slug(r["tp"])
        sub = tree.get(r["tp"], {}).get(r["st"] or r["tp"], {"v": [], "p": []})
        date = dt.date.fromisoformat(r["d"]).strftime("%-d %B %Y")
        xurl = f"https://x.com/Alhaqqan90/status/{r['i']}"
        if r["k"] == "qa":
            lab = "The question" if r.get("qk") == "ask" else "He was replying to"
            pic = '<p class="pq-pic">The question came with a picture, which you can see on X.</p>' if r.get("qm") else ""
            long_q = len(r["t"]) > 120
            h1 = (r["t"][:110].rsplit(" ", 1)[0] + "…") if long_q else r["t"]
            head_html = f'<p class="kicker">Written answer · {h(r["st"])}</p><h1 class="ah1">{h(h1)}</h1>'
            # The full question shows under the heading only when the heading had to be shortened,
            # or when he was replying to a post rather than a question.
            qbox = (f'<section class="ask"><h2>{lab}</h2><p>{h(r["q"])}</p>{pic}</section>'
                    if long_q or r.get("qk") != "ask" or pic else "")
            alab = "The Ustadh's answer"
        else:
            head_html = f'<p class="kicker">A benefit from the Ustadh · {h(r["st"])}</p><h1 class="ah1">{h(r["t"])}</h1>'
            qbox, alab = "", "In full"
        media = (f'<p class="pq-pic">This post has a {r["m"]}. <a href="{xurl}" rel="noopener">Watch it on X</a>.</p>'
                 if r.get("m") else "")
        support = ""
        if r["st"] == "Hard feelings and hard questions":
            support = ('<aside class="support"><p><b>If you are struggling right now,</b> please talk to someone you trust, '
                       'a parent, an imam or a doctor, today. If you are in danger, call your local emergency number. '
                       'You are not alone, and reaching out is not a weakness.</p></aside>')
        more_p = [x for x in sub["p"] if x["i"] != r["i"] and x["pg"]][:6]
        rel_v = "".join(self.short_row(v) for v in sub["v"][:5])
        rel_p = "".join(f'<li class="qrow"><a href="{self.u(self.post_url(x))}"><span class="q">{h(x["t"])}</span>'
                        f'<span class="dur"></span><span></span></a></li>' for x in more_p)
        related = ""
        if rel_v or rel_p:
            related = (f'<section class="related"><h2>More on {h(r["st"].lower())}</h2>'
                       + (f'<h3 class="kind">Short videos</h3><ul class="qrows">{rel_v}</ul>' if rel_v else "")
                       + (f'<h3 class="kind">Written answers</h3><ul class="qrows">{rel_p}</ul>' if rel_p else "")
                       + f'<p><a class="btn ghost" href="{self.u("questions/" + tsl + "/")}">All of {h(r["tp"])}</a></p></section>')
        body = f"""
<article class="wrap answer">
 <p class="crumbs"><a href="{self.u('questions/')}">Questions</a> › <a href="{self.u('questions/' + tsl + '/')}">{h(r['tp'])}</a></p>
 {head_html}
 {qbox}
 <section class="said"><h2>{alab}</h2><div class="pq-a">{self.post_html(r['a'])}</div>{media}
  <p class="pq-m">{h(self.cfg['teacher'])} · <time datetime="{r['d']}">{date}</time> · <a href="{xurl}" rel="noopener">See it on X</a></p></section>
 {support}
 {related}
</article>"""
        title = r["t"] if len(r["t"]) <= 70 else r["t"][:68].rsplit(" ", 1)[0] + "…"
        desc = " ".join(r["a"].split())
        desc = desc if len(desc) <= 155 else desc[:152].rsplit(" ", 1)[0] + "…"
        self.write(f"answers/{r['s']}/index.html", body, title=title, nav="questions", cls="answer-page",
                   head=self.crumbs_ld([("Questions", "questions/"), (r["tp"], f"questions/{tsl}/"),
                                        (title, f"answers/{r['s']}/")]),
                   desc=desc)
        self.lastmod[f"answers/{r['s']}/index.html"] = r["d"]

    def answers(self):
        tree = self.qtree()
        for r in self.posts:
            if r["pg"]:
                self.answer_page(r, tree)

    # ---------------------------------------------------------------- archive
    def archive(self):
        self._root = "../"
        sci = "".join(f'<button type="button" data-f="s" data-v="{k}">{h(v["name"])}</button>'
                      for k, v in self.cat.sciences.items())
        fmt = "".join(f'<button type="button" data-f="f" data-v="{k}"{" aria-pressed=true" if k != "short" else ""}>{h(v)}</button>'
                      for k, v in FORMAT_NAMES.items() if k != "other")
        lens = ("<button type=button data-f=l data-v=s>Under 5 min</button>"
                "<button type=button data-f=l data-v=m>5 to 30 min</button>"
                "<button type=button data-f=l data-v=l>Over 30 min</button>")
        body = f"""
<section class="wrap page-h">
 <h1>Search the library</h1>
 <form class="bigsearch" role="search" data-archive-form>
  <label class="sr" for="aq">Search</label>
  <input id="aq" name="q" type="search" autocomplete="off" placeholder="Book, topic or question, in English or Arabic">
 </form>
 <div class="facets">
  <div class="chips" role="group" aria-label="Format">{fmt}</div>
  <div class="chips" role="group" aria-label="Science">{sci}</div>
  <div class="chips" role="group" aria-label="Length">{lens}</div>
 </div>
 <p class="count" data-count aria-live="polite"></p>
</section>
<div class="wrap" data-results><noscript><p>Search needs JavaScript. You can still browse the <a href="{self.u('books/')}">books</a> and <a href="{self.u('questions/')}">questions</a>.</p></noscript></div>"""
        self.write("lessons/index.html", body, title="Search", nav="search",
                   head=f'<script src="{self._root}assets/js/minisearch.js" defer></script>',
                   desc="Search every lesson, Dawrah session, short answer and written answer, with filters.")

    # ------------------------------------------------------------ other pages
    def start(self):
        self._root = "../"
        steps = "".join(self.start_step(i, s) for i, s in enumerate(self.cfg["start_path"], 1))
        body = f"""
<section class="wrap page-h">
 <h1>Start here</h1>
 <p class="lede">New to studying? Begin as the scholars of the Salaf advised: with tawheed first, and short texts before long ones. These four take you from the first questions of belief to a full course.</p>
</section>
<div class="wrap"><ol class="steps long">{steps}</ol>
<p class="note">After that, the <a href="{self.u('courses/')}">study programme</a> takes you through every book in order, and the <a href="{self.u('books/')}">shelf</a> is arranged by science and level, and the <a href="{self.u('questions/')}">Questions</a> page answers the small things along the way.</p></div>"""
        self.write("start/index.html", body, title="Start here", desc="A first path through the lessons.")

    def course_row(self, i, b, de=False) -> str:
        if de:
            secs = [s for s in b["sections"] if s["lang"] == "de"]
            n = max([max(len(s["ids"]), s["expected"]) for s in secs] or [0])
            ids = "|".join(" ".join(s["ids"]) for s in secs if s["ids"])
            labels = "|".join(s["label"] for s in secs if s["ids"])
        else:
            n = self.lesson_count(b)
            ids, labels = self.tracks(b)
        link = "books/" + b["slug"] + "/" + ("#deutsch" if de else "")
        author = f'<span class="cr-a">{self.hh(b["author"])}</span>' if b.get("author") else ""
        return (f'<li class="crow" data-progress="{h(ids)}" data-labels="{h(labels)}" style="--tint:{h(b.get("tint", "#2a2a2a"))}">'
                f'<a href="{self.u(link)}"><span class="cr-n">{i}</span>'
                f'<span class="cr-sw" aria-hidden="true"><span lang="ar">{h(b.get("ar", ""))}</span></span>'
                f'<span class="cr-b"><span class="cr-t">{h(b["title"])}</span>{author}'
                f'<span class="cr-m">{n} {("Lektion" if n == 1 else "Lektionen") if de else ("lesson" if n == 1 else "lessons")}'
                f'<span class="cr-up">Up next</span></span>'
                f'<span class="bar"><i></i></span><small class="cr-p" data-pct></small></span></a></li>')

    def courses(self):
        self._root = "../"
        data = C.load_yaml("courses.yml") or {}
        by_slug = {b["slug"]: b for b in self.cat.books}
        levels, jumps = [], []
        for k, lv in enumerate(data.get("levels", []), 1):
            # A book with no English lessons yet (only the German corner) waits off the list.
            books = [by_slug[s] for s in lv.get("books", []) if s in by_slug and self.lesson_count(by_slug[s])]
            if not books:
                continue
            rows = "".join(self.course_row(i, b) for i, b in enumerate(books, 1))
            lessons = sum(self.lesson_count(b) for b in books)
            jumps.append(f'<a class="pill" href="#level-{k}">Level {k}</a>')
            levels.append(f"""<section class="lvl" id="level-{k}" data-lvl>
 <header class="lvl-h"><span class="lvl-k">Level {k}</span><h2>{h(lv['name'])}</h2>
  <p>{self.hh(lv.get('note', ''))}</p>
  <p class="lvl-c"><span data-lvl-count>{len(books)} books</span> · {lessons} lessons</p>
  <span class="lvl-bar" aria-hidden="true"><i></i></span></header>
 <ol class="crows">{rows}</ol></section>""")
        cc = self.cat.coll_by_slug.get("crystal-clear")
        dw = [c for c in self.cat.collections if c.get("type") == "dawrah" and not c.get("hidden")]
        cards = [("start/", "Start here", f"{len(self.cfg['start_path'])} steps",
                  "The first path for newcomers: three short texts, then the Foundational Dawrah.")]
        sr = [c for c in self.cat.collections if c.get("type") == "series" and not c.get("hidden")]
        cards.append(("dawrah/", "Dawrahs and series", f"{len(dw)} Dawrahs · {len(sr)} series",
                      "Courses taught over days, then series of answers, lectures, khutbahs, live Q&A and more."))
        if cc and not cc.get("hidden"):
            cards.append(("crystal-clear/", cc["title"], f"{len(cc['ids'])} lessons", cc.get("intro", "").split(". ")[0].rstrip(".") + "."))
        cards_html = "".join(f'<li><a class="ccard" href="{self.u(p)}"><span class="ccard-m">{h(m)}</span>'
                             f'<b>{h(t)}</b><span>{h(d)}</span><span class="ccard-go">Open</span></a></li>' for p, t, m, d in cards)
        # German lessons: every book with a German series, in the programme's order.
        order = [s for lv in data.get("levels", []) for s in lv.get("books", [])]
        de_books = sorted((b for b in self.cat.books if any(s["lang"] == "de" and (s["ids"] or s["expected"]) for s in b["sections"])),
                          key=lambda b: order.index(b["slug"]) if b["slug"] in order else len(order))
        if de_books:
            jumps.append('<a class="pill" href="#deutsch" lang="de">Auf Deutsch</a>')
            de_rows = "".join(self.course_row(i, b, de=True) for i, b in enumerate(de_books, 1))
            levels.append(f"""<section class="lvl lvl-de" id="deutsch" lang="de">
 <header class="lvl-h"><span class="lvl-k">Auf Deutsch</span><h2>Unterricht auf Deutsch</h2>
  <p lang="en">Lessons in German: {len(de_books)} books the Ustadh teaches in German. Each one opens at its German lessons.</p></header>
 <ol class="crows">{de_rows}</ol></section>""")
        jumps.append(f'<a class="pill" href="#taught">Dawrahs and series</a>')
        body = f"""
<section class="wrap page-h">
 <h1>Courses</h1>
 <p class="lede">{h(data.get('intro', ''))}</p>
 <nav class="jumps" aria-label="Levels">{''.join(jumps)}</nav>
</section>
<div class="wrap levels">{''.join(levels)}</div>
<section class="wrap band" id="taught"><div class="band-h"><h2>Taught as courses</h2></div>
 <ul class="ccards">{cards_html}</ul></section>"""
        self.write("courses/index.html", body, title="Courses", nav="courses", cls="courses-page",
                   desc="A study programme through every book on the channel, level by level, with the Dawrahs and series.")

    @staticmethod
    def strip_tags(s: str) -> str:
        return re.sub(r"<[^>]+>", "", s)

    def about(self):
        self._root = "../"
        cfg = self.cfg
        body = f"""
<section class="wrap page-h narrow">
 <h1>About</h1>
 <div class="prose">
  <p>Garden of Ilm (<span lang="ar">{h(cfg['ar'])}</span>) holds the lessons of {self.hh(cfg['teacher'])} in Aqidah, Fiqh, Hadith and Tafsir, taught in English upon the way of the Salaf.</p>
  <p>On YouTube the lessons sit in dozens of playlists, podcasts and shorts. This site puts them back in the order of the books, so a lesson can be found in seconds and a text can be followed from its first line to its last.</p>
  <h2>How the site works</h2>
  <p>Your progress, the lessons you finish and where you stopped, stays in this browser. Nothing is sent anywhere and there is no account. On <a href="{self.u('mine/')}">My study</a> you can copy a code to move it to another phone.</p>
  {f"<h2>Studying further</h2><p>{h(cfg['sok']['pitch'])} {self.sok_link('Visit ' + cfg['sok']['name'] + ' ↗')}</p>" if cfg.get('sok') else ''}
  <p>New uploads are added every day. If a lesson is in the wrong place or a title is wrong, tell the channel through the <a href="{h(cfg['channel'])}" rel="noopener">YouTube channel</a>.</p>
 </div>
</section>"""
        self.write("about/index.html", body, title="About")

    def mine(self):
        self._root = "../"
        body = """
<section class="wrap page-h">
 <h1>My study</h1>
 <p class="lede">The books and courses you have started, and where you stopped. Kept in this browser only.</p>
</section>
<div class="wrap" data-mine><p class="empty">Nothing yet. Open any lesson and press play; it will show up here.</p></div>
<section class="wrap band">
 <div class="band-h"><h2>Move to another device</h2></div>
 <p class="note">Copy this code, then paste it into My study on the other phone or computer.</p>
 <div class="sync"><textarea id="synccode" rows="3" aria-label="Progress code" readonly></textarea>
 <div class="sync-b"><button class="btn ghost" type="button" data-copy>Copy code</button>
 <label class="sr" for="syncin">Paste a code</label><input id="syncin" type="text" placeholder="Paste a code from another device">
 <button class="btn ghost" type="button" data-import>Load code</button></div><p class="note" data-syncmsg aria-live="polite"></p></div>
</section>"""
        self.write("mine/index.html", body, title="My study", nav="mine")

    def not_found(self):
        self._root = "/"
        body = """<section class="wrap page-h narrow"><h1>That page is not here</h1>
<p class="lede">The link may be old. Try the search, or go back to the <a href="/">home page</a>.</p>
<form class="bigsearch" action="/lessons/" role="search"><label class="sr" for="nq">Search</label><input id="nq" name="q" type="search" placeholder="Search the lessons"></form></section>"""
        self.write("404.html", body, title="Not found")

    # ---------------------------------------------------------------- watch
    def watch(self, vid):
        self._root = "../../"
        cat = self.cat
        it = cat.items[vid]
        ctxs = []
        if it.book and it.edition is not None:
            b = self.book(it.book)
            s = b["sections"][it.edition]
            if vid in s["ids"]:
                ctxs.append(("book", b["title"], "books/" + b["slug"] + "/", s["label"], s["ids"], ""))
        elif it.book:
            b = self.book(it.book)
            for s in b["sections"]:
                if vid in s["ids"]:
                    ctxs.append(("book", b["title"], "books/" + b["slug"] + "/", s["label"], s["ids"], ""))
                    break
        for cs in it.collections:
            c = cat.coll_by_slug[cs]
            if c.get("hidden"):
                continue
            seq = c["ids"] if vid in c["ids"] else c["clip_ids"]
            link = ("crystal-clear/" if cs == "crystal-clear" else
                    ("dawrah/" if c.get("type") in ("dawrah",) else "series/") + cs + "/")
            label = c.get("short", c["title"])
            if vid in c["clip_ids"]:
                label = "Benefits from " + label
            ctxs.append(("coll", label, link, c.get("year", ""), seq, f"?c={cs}"))
        if it.kind == "short" and it.topic:
            subs = self.topic_tree().get(it.topic, (0, {}))[1]
            seq = subs.get(it.subtopic or it.topic, [])
            ctxs.append(("topic", it.topic, "questions/" + self.slug(it.topic) + "/", it.subtopic if it.subtopic != it.topic else "", seq, ""))

        bars = []
        for kind, name, link, sub, seq, q in ctxs:
            if vid not in seq:
                continue
            i = seq.index(vid)
            prev_ = seq[i - 1] if i > 0 else None
            next_ = seq[i + 1] if i + 1 < len(seq) else None
            noun = "answer" if kind == "topic" else ("session" if "dawrah" in link else ("part" if "crystal" in link else "lesson"))
            pos = f"{noun.capitalize()} {i + 1} of {len(seq)}"
            pl = (f'<a class="pn" rel="prev" href="{self.wlink(prev_, q)}"><span>Previous</span>{h(self.title(prev_))}</a>'
                  if prev_ else '<span class="pn off"></span>')
            nl = (f'<a class="pn nx" rel="next" data-next href="{self.wlink(next_, q)}"><span>Next {noun}</span>{h(self.title(next_))}</a>'
                  if next_ else '<span class="pn off"></span>')
            bars.append(f"""<nav class="ctx" data-ctx="{h(q)}" aria-label="{h(name)}">
 <p class="ctx-h"><a href="{self.u(link)}">{h(name)}</a>{f' <span>· {h(sub)}</span>' if sub else ''} <b>{pos}</b></p>
 <div class="ctx-pn">{pl}{nl}</div></nav>""")

        b = self.book(it.book) if it.book else None
        label = self.title(vid)
        crumbs = []
        if b:
            crumbs.append(f'<a href="{self.u("books/" + b["slug"] + "/")}">{h(b["title"])}</a>')
        elif ctxs:
            crumbs.append(f'<a href="{self.u(ctxs[0][2])}">{h(ctxs[0][1])}</a>')
        num = ""
        if b and it.number and it.kind != "short":
            num = f'<span class="wnum">Lesson {it.number}</span>'
        day = self.dayline(vid)
        is_short = it.kind == "short"
        support = ""
        if it.sensitive:
            support = ('<aside class="support"><p><b>If you are struggling right now,</b> please talk to someone you trust, '
                       'a parent, an imam or a doctor, today. If you are in danger, call your local emergency number. '
                       'You are not alone, and reaching out is not a weakness.</p></aside>')
        chapters = ""
        chs = it.chapters or self.parse_chapters(it.description)
        if chs:
            chapters = ('<section class="chapters"><h2>Chapters</h2><ol>' + "".join(
                f'<li><button type="button" data-seek="{C.parse_clock(t)}"><span>{h(t)}</span>{h(lbl)}</button></li>'
                for t, lbl in chs) + "</ol></section>")
        takeaways = ""
        if it.takeaways:
            takeaways = '<section class="take"><h2>Takeaways</h2><ul>' + "".join(f"<li>{h(t)}</li>" for t in it.takeaways) + "</ul></section>"
        source = ""
        if it.source_lesson and it.source_lesson in cat.items:
            sl = cat.items[it.source_lesson]
            source = f'<a class="from" href="{self.wlink(sl.id)}"><span>From the lesson</span>{h(sl.label)}</a>'
        tags = []
        if b:
            tags.append(f'<a href="{self.u("books/")}#{b["science"]}">{h(cat.sciences.get(b["science"], {}).get("name", ""))}</a>')
        if it.topic:
            tags.append(f'<a href="{self.u("questions/" + self.slug(it.topic) + "/")}">{h(it.topic)}</a>')
        for a in it.also_in:
            tags.append(f'<a href="{self.u("questions/")}#{self.slug(a)}">{h(a)}</a>')
        icon = ('<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="23" fill="none" stroke="currentColor" '
                'stroke-width="1.2"/><path d="M19 15l14 9-14 9z" fill="currentColor"/></svg>')
        play = (f'<a class="play" href="https://www.youtube.com/watch?v={h(vid)}" rel="noopener" aria-label="Play {h(label)} on YouTube">{icon}</a>'
                if self.preview else f'<button type="button" class="play" aria-label="Play {h(label)}">{icon}</button>')
        body = f"""
<div class="watch{' is-short' if is_short else ''}" data-vid="{h(vid)}" data-seconds="{it.seconds}">
 <div class="wrap watch-in">
  <div class="player-col">
   <div class="player" data-player="{h(vid)}" style="--tint:{h(b.get('tint', '#1a1815') if b else '#1a1815')}">
    {self.thumb(vid, "", "hqdefault" if not is_short else "hq720")}
    {play}
    <span class="player-cap">{h(label)}</span>
   </div>
   <div class="watch-act">
    <button type="button" class="done-btn" data-done aria-pressed="false"><span class="tick" aria-hidden="true"></span><span data-done-l>Mark as done</span></button>
    <a class="yt" href="https://www.youtube.com/watch?v={h(vid)}" rel="noopener">Watch on YouTube ↗</a>
   </div>
  </div>
  <div class="info-col">
   <p class="crumbs">{' / '.join(crumbs)}</p>
   {num}
   <h1>{h(label)}</h1>
   <p class="wmeta">{h(C.fmt_duration(it.seconds))}{' · ' + h(day) if day else ''}{' · ' + h(it.published) if it.published else ''}</p>
   {source}
   {support}
   {''.join(bars)}
   {takeaways}{chapters}
   {f'<p class="tags">{"".join(tags)}</p>' if tags else ''}
  </div>
 </div>
</div>"""
        title = label if not b or b["title"] in label else f"{label} · {b['title']}"
        vo = {"@context": "https://schema.org", "@type": "VideoObject", "name": title,
              "description": (it.description or "").strip()[:500] or f"{label}. Taught in English by {self.cfg['teacher']}.",
              "thumbnailUrl": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
              "embedUrl": f"https://www.youtube-nocookie.com/embed/{vid}", "inLanguage": it.lang or "en"}
        if it.published:
            vo["uploadDate"] = it.published
            self.lastmod[f"watch/{vid}/index.html"] = it.published[:10]
        if it.seconds:
            hh_, rr_ = divmod(int(it.seconds), 3600)
            vo["duration"] = f"PT{hh_}H{rr_ // 60}M{rr_ % 60}S" if hh_ else f"PT{rr_ // 60}M{rr_ % 60}S"
        self.write(f"watch/{vid}/index.html", body, title=title, cls="watch-page",
                   head=f'<meta property="og:image" content="https://i.ytimg.com/vi/{h(vid)}/hqdefault.jpg">' + self.ld(vo),
                   desc=(f"{label}: " + (f"{b['title']}, lesson {it.number}. " if b and it.number else "")
                         + f"Taught in English by {self.cfg['teacher']}."))

    @staticmethod
    def parse_chapters(desc: str):
        out = []
        for line in (desc or "").splitlines():
            m = re.match(r"^\s*\(?(\d{1,2}:\d{2}(?::\d{2})?)\)?\s*[-–:]?\s*(.+)$", line)
            if m:
                out.append((m.group(1), m.group(2).strip()))
        return out if len(out) >= 3 and out[0][0] in ("0:00", "00:00", "0:00:00") else []

    # ------------------------------------------------------------ data files
    def data_files(self):
        cat = self.cat
        docs = []
        for b in cat.books:
            if not any(s["lang"] == "en" for s in b["sections"]):
                continue
            docs.append({"i": "b:" + b["slug"], "k": "book", "t": b["title"], "en": b.get("en", ""),
                         "ar": b.get("ar", ""), "al": " ".join(b.get("aliases", [])), "a": b.get("author", ""),
                         "s": b["science"], "n": self.lesson_count(b)})
        for c in cat.collections:
            if c.get("hidden") or c.get("type") == "series":
                continue
            docs.append({"i": "c:" + c["slug"], "k": "coll", "t": c["title"], "ar": c.get("ar", ""),
                         "al": c.get("short", ""), "n": len(c["ids"]) or c["expected"],
                         "u": "crystal-clear/" if c["slug"] == "crystal-clear" else "dawrah/" + c["slug"] + "/"})
        for it in self.visible.values():
            b = self.book(it.book) if it.book else None
            d = {"i": it.id, "t": self.title(it.id), "f": it.format, "d": it.seconds}
            if b:
                d.update(b=b["slug"], bt=b["title"], s=b["science"], al=" ".join(b.get("aliases", [])))
                if it.number:
                    d["n"] = it.number
            if it.collections:
                c = cat.coll_by_slug[it.collections[0]]
                d["c"] = c.get("short", c["title"])
            if it.topic:
                d["tp"] = it.topic + (" · " + it.subtopic if it.subtopic and it.subtopic != it.topic else "")
            if it.lang != "en":
                d["lg"] = it.lang
            if it.published:
                d["p"] = it.published
            docs.append(d)
        posts = [{"i": "p:" + r["i"], "f": "post", "t": r["t"], "x": " ".join(r["a"].split())[:160],
                  "tp": r["tp"] + (" · " + r["st"] if r["st"] and r["st"] != r["tp"] else ""), "u": self.post_url(r)}
                 for r in self.posts]
        # The written answers sit in their own file, so the lessons show first and the posts join a moment later.
        (OUT / "posts-index.json").write_text(json.dumps(posts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        (OUT / "search-index.json").write_text(json.dumps(docs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        books = {b["slug"]: {"t": b["title"], "ar": b.get("ar", ""), "tint": b.get("tint"),
                             "g": [s["ids"] for s in b["sections"] if s["lang"] == "en" and s["ids"]],
                             "gl": [s["label"] for s in b["sections"] if s["lang"] == "en" and s["ids"]],
                             "n": self.lesson_count(b)} for b in cat.books}
        colls = {c["slug"]: {"t": c["title"], "ids": c["ids"],
                             "u": "crystal-clear/" if c["slug"] == "crystal-clear" else "dawrah/" + c["slug"] + "/"}
                 for c in cat.collections if c.get("type") in ("flagship", "dawrah") and c["ids"]}
        titles = {v: [self.title(v), it.book or ""] for v, it in self.visible.items() if it.kind != "short"}
        (OUT / "library.json").write_text(json.dumps({"books": books, "colls": colls, "titles": titles},
                                                     ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

        base = self.cfg["base_url"].rstrip("/")
        groups = {"lessons": [], "answers": [], "pages": []}
        for p in self.pages:
            if p == "404.html":
                continue
            g = "lessons" if p.startswith("watch/") else "answers" if p.startswith("answers/") else "pages"
            lm = self.lastmod.get(p)
            groups[g].append(f"<url><loc>{h(base + '/' + p.replace('index.html', ''))}</loc>"
                             + (f"<lastmod>{lm}</lastmod>" if lm else "") + "</url>")
        head_sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        for g, urls in groups.items():
            (OUT / f"sitemap-{g}.xml").write_text(head_sm + "".join(urls) + "</urlset>\n", encoding="utf-8")
        (OUT / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            + "".join(f"<sitemap><loc>{h(base)}/sitemap-{g}.xml</loc><lastmod>{self.today}</lastmod></sitemap>" for g in groups)
            + "</sitemapindex>\n", encoding="utf-8")
        robots = "User-agent: *\nDisallow: /\n" if self.cfg.get("noindex") else f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n"
        (OUT / "robots.txt").write_text(robots, encoding="utf-8")

        recent = sorted((i for i in self.visible.values() if i.kind != "short"),
                        key=lambda i: (i.published or "", i.id), reverse=True)[:40]
        items = "".join(
            f"<item><title>{h(i.label)}</title><link>{base}/watch/{i.id}/</link><guid>{base}/watch/{i.id}/</guid>"
            + (f"<pubDate>{dt.datetime.fromisoformat(i.published).strftime('%a, %d %b %Y 00:00:00 +0000')}</pubDate>" if i.published else "")
            + "</item>" for i in recent)
        (OUT / "feed.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Garden of Ilm: new lessons</title>'
            f"<link>{base}/</link><description>{h(self.cfg['tagline'])}</description>{items}</channel></rss>\n", encoding="utf-8")
        (OUT / "_headers").write_text(
            "/assets/*\n  Cache-Control: public, max-age=604800\n"
            "/*\n  X-Content-Type-Options: nosniff\n  Referrer-Policy: strict-origin-when-cross-origin\n"
            + ("  X-Robots-Tag: noindex\n" if self.cfg.get("noindex") else ""), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    Site(args.preview).build()


if __name__ == "__main__":
    main()
