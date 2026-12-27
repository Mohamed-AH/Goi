"""Bring the Ustadh's posts on X into the library.

    python scripts/posts.py path/to/export1.json [export2.json ...]
    python scripts/posts.py            # re-sort what is already in data/posts/posts.json

The exports are kept out of the repository (data/posts/raw/ is ignored by git): they hold other
people's names and handles. Only the Ustadh's own words, and each question with the asker's
name, handle and links taken out, go into data/posts/posts.json.

Files:
  data/posts/posts.json     script   every kept post: question, answer as he wrote it, topic, flags
  data/posts/slugs.tsv      script   the address of each post's page, written once and never changed
  data/posts/overrides.tsv  people   per-post fixes: topic, subtopic, hide, show. They always win.
  data/posts/review.tsv     script   posts a person should look at, and why
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import topics as T  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "data" / "posts"
ACCOUNT = "alhaqqan90"

# A post goes on its own page only when there is enough on it to stand alone.
PAGE_ANSWER = 60      # characters in his answer, for a question and answer
PAGE_BENEFIT = 150    # characters in a standalone post
BENEFIT_MIN = 60      # shorter standalone posts have no question beside them and make no sense alone

# Held back until a person has looked (they show once overrides.tsv says "show").
HOLD = {
    "politics": r"\b(boycott|gaza|palestin|israel|zionis|protest|demonstrat|election|voting|vote for|ukrain|russia|"
                r"president|prime minister|trump|biden|coca.?cola|parliament|war in)\w*",
    "names or refutes people": r"\b(refut|lies (against|about)|fakers?\b|claiming to be salaf|beware of|tabdee|tabdi|devian|sururi|qutbi|madkhali|ikhwan|beware of (him|them|this|these|the people)|(been|was|were|is) exposed|misguid|innovator|mubtadi|liars?\b|lying about|"
                               r"warn(ed|ing)? (against|from|about) (him|her|them|this man|this person)|hizbi|ikhwani|"
                               r"takfiri|kharijite|khabeeth|charlatan|fraud)",
}
GREETING = re.compile(
    r"^\s*((a|as|assa|asa)[-' ]?s?sa?l[aā]+mu?[ -]?['ʿ]?[aā]?l[ae]?[iy]?k[ui]m(\s*wa?\s*-?\s*rahmatu?l+ah?i?(\s*wa?\s*-?\s*barakatu?h?u?)?)?"
    r"|salam(s)?\b|السلام عليكم(\s*ورحمة الله(\s*وبركاته)?)?|أحسن الله إليكم|احسن الله اليكم|بارك الله فيكم|حفظكم الله|حفظك الله"
    r"|a[hḥ]san[aā]?\s*ll[aā]hu\s*(i|e)lay(kum|k)|barak\s*allahu\s*feek(um)?|jazak\s*allahu?\s*khair(an)?"
    r"|a (brother|sister) (asks|is asking|wants to (ask|know))\b[:,]?|شيخنا(\s*الفاضل)?|(dear\s+)?(ustadh(una)?|ustaz|ustad|ustaadh|shaykh(una)?|sheikh(una)?|akhi|ya akhi|brother|our sheikh|respected)\b)[\s,.!:;\-]*", re.I)
COURTESY = re.compile(r"((wa\s*)?(iyyak(um)?|feek(um)?|fik)|(and\s+)?(you|u)( too)?|ameen|ameem|amin|aameen|jazak\w*( allah\w*)?( khair\w*)?|barak\w*( allah\w*)?( fee\w*| fi\w*)?|"
                       r"wafeeka baraka allah|thank(s| you)|may allah reward you( too)?|"
                       r"[\u0600-\u06FF\s]{1,40})([\s,.!]+(and\s+)?(you|u|ameen|amin|too|all))*", re.I)
ASKY = re.compile(r"[?؟]|\b(is it|can (i|we|you|one|a)|should|what|how|why|when|where|which|who|does|do (i|we)|"
                  r"am i|are we|allowed|permissible|halal|haram|ruling|question)\b", re.I)


def clean_question(text: str) -> str:
    s = re.sub(r"https?://t\.co/\S+", "", text or "")
    s = re.sub(r"(^|\s)@\w+", " ", s)
    return " ".join(s.split())


def answer_text(x: dict) -> str:
    """His words exactly, with Twitter's short links swapped for where they go and picture links dropped."""
    s = x.get("fullText") or x.get("text") or ""
    for u in (x.get("entities") or {}).get("urls") or []:
        if u.get("url"):
            s = s.replace(u["url"], u.get("expanded_url") or "")
    s = re.sub(r"https?://t\.co/\S+", "", s)
    s = re.sub(r"^(@\w+\s+)+", "", s)
    return re.sub(r"[ \t]+\n", "\n", s).strip()


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return s.lower()


def make_slug(text: str, taken: set) -> str:
    words = re.findall(r"[a-z0-9]+", fold(text).replace("'", ""))
    base = "-".join(words[:9])[:64].strip("-") or "post"
    s, n = base, 2
    while s in taken:
        s, n = f"{base}-{n}", n + 1
    taken.add(s)
    return s


def media_kind(x: dict) -> str:
    kinds = {m.get("type") for m in (x.get("extendedEntities") or {}).get("media") or []}
    return "video" if kinds & {"video", "animated_gif"} else ("photo" if "photo" in kinds else "")


def read_exports(paths):
    """His posts, and every post in the files by id (so a reply can find the post it answers).

    When the same post is in several files, the copy that carries the quoted post wins:
    conversation searches return posts without it."""
    own, every = {}, {}
    for p in paths:
        for x in json.loads(Path(p).read_text(encoding="utf-8")):
            if not x.get("id"):
                continue
            if x["id"] not in every or (x.get("quote") and not every[x["id"]].get("quote")):
                every[x["id"]] = x
    for i, x in every.items():
        if (x.get("author") or {}).get("userName", "").lower() == ACCOUNT:
            own[i] = x
    return own, every


def shape(x: dict, why: collections.Counter, every: dict | None = None):
    """One export post -> a library record, or None (and the reason it was left out)."""
    if x.get("isRetweet"):
        why["repost of another account"] += 1
        return None
    q = x.get("quote") or {}
    via = "quote"
    if x.get("isReply"):
        parent = (every or {}).get(x.get("inReplyToId") or "")
        if not parent:
            why["reply inside a conversation (the post it answers is not in the files)"] += 1
            return None
        if (parent.get("author") or {}).get("userName", "").lower() == ACCOUNT:
            why["reply to his own post (part of a thread)"] += 1
            return None
        q, via = parent, "reply"
    elif x.get("isQuote") and not q:
        why["quote post whose quoted post is not in the files"] += 1
        return None
    a = answer_text(x)
    qa = ((q.get("author") or {}).get("userName") or "").lower()
    date = dt.datetime.strptime(x["createdAt"], "%a %b %d %H:%M:%S %z %Y").date().isoformat()
    rec = {"i": x["id"], "d": date, "a": a, "lk": x.get("likeCount", 0), "m": media_kind(x)}
    if q and qa != ACCOUNT:
        qt = clean_question(q.get("text") or "")
        if not a:
            why["answer is only a link or picture"] += 1
            return None
        rec.update(k="qa", q=qt, qk="ask" if ASKY.search(qt) or ACCOUNT in (q.get("text") or "").lower() else "reply",
                   qm=media_kind(q))
        rec["pg"] = len(a) >= PAGE_ANSWER
        if via == "reply":
            # A reply in a conversation is kept only when it answers a question, not a thank-you or a remark.
            if rec["qk"] != "ask":
                why["reply to a remark, not a question"] += 1
                return None
            if COURTESY.fullmatch(a.strip(" .!")):
                why["reply that only returns thanks or a du'a"] += 1
                return None
            rec["via"] = "reply"
    else:
        if len(a) < BENEFIT_MIN:
            why["short post with no question beside it in the files"] += 1
            return None
        rec.update(k="note", pg=len(a) >= PAGE_BENEFIT)
    return rec


def title_of(r: dict) -> str:
    if r["k"] == "qa":
        t, prev = r["q"], None
        while t != prev:
            prev, t = t, GREETING.sub("", t).strip(" ,.-")
        t = t[:1].upper() + t[1:]
        return t or r["q"]
    first = re.split(r"(?<=[.!?])\s|\n", r["a"].strip())[0]
    return first if len(first) <= 140 else first[:137].rsplit(" ", 1)[0] + "…"


def load_overrides() -> dict:
    p = DIR / "overrides.tsv"
    ov = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            parts = (line.split("\t") + ["", "", ""])[:4]
            ov[parts[0].strip()] = {"topic": parts[1].strip(), "sub": parts[2].strip(), "status": parts[3].strip()}
    return ov


def main(argv):
    DIR.mkdir(parents=True, exist_ok=True)
    pj = DIR / "posts.json"
    old = {r["i"]: r for r in json.loads(pj.read_text(encoding="utf-8"))["posts"]} if pj.exists() else {}
    why = collections.Counter()
    recs = dict(old)
    if argv:
        raw, every = read_exports(argv)
        new = 0
        for x in raw.values():
            r = shape(x, why, every)
            # Never let a poorer copy of a post replace a paired question and answer already kept.
            if x["id"] in old and old[x["id"]].get("k") == "qa" and not old[x["id"]].get("via") and (not r or r.get("k") != "qa"):
                continue
            if r:
                new += r["i"] not in old
                recs[r["i"]] = r
            else:
                recs.pop(x["id"], None)   # the rules now leave it out
        print(f"Read {len(raw)} posts; {sum(why.values())} left out; {new} new kept.")
        for k, n in why.most_common():
            print(f"  left out: {n:5d} {k}")

    slugs_p = DIR / "slugs.tsv"
    slugs = {}
    if slugs_p.exists():
        for line in slugs_p.read_text(encoding="utf-8").splitlines():
            if "\t" in line and not line.startswith("#"):
                i, s = line.split("\t", 1)
                slugs[i] = s
    taken = set(slugs.values())
    ov = load_overrides()
    review = []
    for r in sorted(recs.values(), key=lambda r: (r["d"], r["i"])):
        r["t"] = title_of(r)
        text = (r.get("q", "") + " " + r["a"])
        topic, sub, also, conf = T.classify(text)
        o = ov.get(r["i"], {})
        if o.get("topic"):
            topic, sub = o["topic"], o.get("sub") or o["topic"]
        r.update(tp=topic, st=sub)
        flags, hold = [], []
        for name, rx in HOLD.items():
            if re.search(rx, text, re.I):
                hold.append(name)
        if sub == T.SUPPORT:
            hold.append("self-harm or despair")
        # His own words naming an account, or about a dispute, wait for a person even when the rules above miss them.
        if re.search(r"(^|\s)@\w+", r["a"]) or re.search(
                r"slander|stop mentioning|my name|lying (to|about)|lied about|accus(e|es|ed|ing) (me|him|them)", r["a"], re.I):
            if "names or refutes people" not in hold:
                hold.append("names or refutes people")
        if r.get("via") == "reply" and r.get("qm"):
            hold.append("question is in a picture or video")
        # Replies inside a conversation go on the site only when the post above is plainly a question
        # and his reply is a real answer; the rest are back-and-forth that needs a person's eye.
        if r.get("via") == "reply" and not hold and (
                not re.search(r"[?؟]", r["q"]) or len(r["a"]) < 25
                or re.search(r"pathetic|filth|kill you|don.t tag me|spam|stupid|liar|shame on", r["q"] + " " + r["a"], re.I)):
            hold.append("conversation reply, not a clear question and answer")
        if r["k"] == "qa" and len(r["t"]) < 25:
            (hold if r.get("qm") else flags).append("question is in a picture" if r.get("qm") else "question is very short")
        if r.get("m"):
            flags.append(f"his post has a {r['m']}")
        if not re.search(r"[A-Za-z]{3}", r["a"]):
            flags.append("Arabic only")
        if topic == "Unsorted":
            flags.append("no topic yet")
        if r.get("via") == "reply":
            flags.append("question found in the conversation search, new")
        if re.search(r"t\.me/|wa\.me/|chat\.whatsapp", r["a"]):
            flags.append("links to a Telegram or WhatsApp group")
        r["fl"] = flags
        r["hold"] = hold
        if o.get("status") == "hide":
            r["hide"] = True
        elif o.get("status") == "show":
            r["hold"] = []
        else:
            r.pop("hide", None)
        if r["i"] not in slugs:
            slugs[r["i"]] = make_slug(r["t"], taken)
        r["s"] = slugs[r["i"]]
        if (hold or flags) and not r.get("hide") and o.get("status") != "show":
            review.append(r)

    posts = sorted(recs.values(), key=lambda r: (r["d"], r["i"]), reverse=True)
    # One post per line, so a pull request shows exactly which posts changed.
    pj.write_text('{"account": "@Alhaqqan90", "updated": "%s", "count": %d, "posts": [\n' % (dt.date.today().isoformat(), len(posts))
                  + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in posts) + "\n]}\n",
                  encoding="utf-8")
    slugs_p.write_text("# Written once per post, never changed, so links keep working.\n"
                       + "".join(f"{i}\t{s}\n" for i, s in sorted(slugs.items())), encoding="utf-8")
    rows = ["id\tlink\theld back\tflags\ttopic\tsubtopic\tquestion or first line\tanswer"]
    for r in sorted(review, key=lambda r: (not r["hold"], r["tp"], r["d"])):
        cut = lambda s: " ".join(s.split())[:300]
        rows.append("\t".join([r["i"], f"https://x.com/Alhaqqan90/status/{r['i']}", "; ".join(r["hold"]),
                               "; ".join(r["fl"]), r["tp"], r["st"], cut(r["t"]), cut(r["a"])]))
    (DIR / "review.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    live = [r for r in posts if not r.get("hide") and not r["hold"]]
    c = collections.Counter(r["k"] for r in live)
    print(f"Kept {len(posts)}: on the site {len(live)} ({c['qa']} answers, {c['note']} benefits), "
          f"{sum(1 for r in live if r['pg'])} with a page of their own; held for review {sum(1 for r in posts if r['hold'])}; "
          f"hidden {sum(1 for r in posts if r.get('hide'))}.")
    for k, n in collections.Counter(x for r in posts for x in r["hold"]).most_common():
        print(f"  held: {n:4d} {k}")
    for k, n in collections.Counter(x for r in posts for x in r["fl"]).most_common():
        print(f"  flag: {n:4d} {k}")
    print("Topics:", ", ".join(f"{t} {n}" for t, n in collections.Counter(r["tp"] for r in live).most_common()))


if __name__ == "__main__":
    main(sys.argv[1:])
