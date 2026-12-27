# Garden of Ilm

A searchable library for the YouTube channel [Garden of Ilm](https://www.youtube.com/@gardenofilm):
the lessons of Ustadh Abdulaziz Al-Haqqan, arranged by the classical texts they teach rather than by
YouTube playlist.

- **Books**: about 40 texts, one page each, with every explanation of that text on the channel.
- **Crystal Clear Reply** and **the Foundational Dawrah**: flagship hubs with lessons in order and saved progress.
- **Questions**: the ~800 shorts and ~3,200 of the Ustadh's written answers from X, sorted into 16 topics,
  one page per topic, and a page of its own for each fuller written answer.
- **Search**: instant search across everything, forgiving of spelling (tawhid, tauheed, usool, sa'di), with filters.
- **Lesson pages**: the video, previous and next in the book and in the Dawrah, and *mark as done*.

Static HTML, no framework, no server, no accounts. progress stays in the visitor's browser.

## How it fits together

```
data/books.yml         people   the texts: titles, Arabic, author, science, level, which playlists feed each
data/collections.yml   people   Dawrahs, Crystal Clear, other series
data/overrides.yml     people   per-video fixes: place a video in a book, better title, takeaways, chapters
data/site.yml          people   site name, address, tagline, the "Start here" path, noindex while in preview
data/shorts/           people + script   topic for every short (classify.py rules + overrides.tsv by hand)
data/videos.json       script   every video and playlist on the channel (written by scripts/ingest.py)
data/inbox.yml         script   videos the rules could not place, waiting for a tag
data/posts/            people + script   the Ustadh's posts on X (see below)
scripts/ingest.py      reads the channel (YouTube Data API, or yt-dlp without a key)
scripts/build.py       writes the site into dist/
scripts/check.py       fails a pull request when the data does not hang together
scripts/topics.py      the topic rules, shared by the shorts and the posts
scripts/posts.py       reads exports of the Ustadh's posts on X into data/posts/posts.json
src/                   CSS, JavaScript, fonts (Archivo, Amiri), the channel emblem and MiniSearch
```

The scripts never write to the files people own, so a human decision is never overwritten.

## Run it locally

```bash
pip install -r requirements.txt
python scripts/build.py
python -m http.server -d dist 8000   # then open http://localhost:8000
```

## Publish on Cloudflare Pages (free)

1. In the Cloudflare dashboard: **Workers & Pages → Create → Pages → Import an existing Git repository**.
2. Connect GitHub and pick **Mohamed-AH/Goi**.
3. Project name: `gardenofilm` (the address becomes `gardenofilm.pages.dev` if the name is free).
4. Production branch: `main`. Framework preset: **None**.
5. Build command: `pip install -r requirements.txt && python scripts/build.py`
6. Build output directory: `dist`
7. Environment variable: `PYTHON_VERSION` = `3.12`
8. **Save and Deploy.** Every merge to `main` redeploys; every pull request gets its own preview address.

**If Cloudflare shows the newer *Workers* setup screen instead** ("Set up your application" with a
Deploy command): use project name `gardenofilm` (it must match `name` in `wrangler.jsonc`), build command
`pip install -r requirements.txt && python scripts/build.py`, and leave the deploy command as
`npx wrangler deploy`. The address is then `gardenofilm.<your-subdomain>.workers.dev`.

If the address is not `gardenofilm.pages.dev`, put the real one in `base_url` in `data/site.yml`.

While the Ustadh reviews the preview, `noindex: true` in `data/site.yml` keeps search engines away.
After approval: set it to `false`, then add `gardenofilm.com` under the Pages project's **Custom domains**.

## Keeping it up to date

`.github/workflows/sync-youtube.yml` runs every morning at 06:00 Riyadh time (and on demand from the
**Actions** tab → *Sync from YouTube* → *Run workflow*). It reads the channel, adds new uploads, sorts
new shorts into topics, and opens one pull request titled like *"7 new videos, 2 need tags"*.
Merge it and Cloudflare publishes.

One-time setup in GitHub:

- **Settings → Actions → General → Workflow permissions**: choose *Read and write permissions* and tick
  *Allow GitHub Actions to create and approve pull requests*.
- Optional but recommended, **a YouTube Data API key**: it gives exact upload dates and descriptions
  (chapters are read from description timestamps). Create a key in a Google Cloud project you control
  (APIs & Services → enable *YouTube Data API v3* → Credentials → *Create credentials → API key*,
  restricted to that API), then add it in GitHub under **Settings → Secrets and variables → Actions →
  New repository secret** named `YT_API_KEY`. A full run uses a few hundred of the free 10,000 daily units.
  Without the key the job still works, reading the public channel pages with yt-dlp.

### Tagging what the rules could not place

- A new upload in a playlist that a book already lists is placed automatically.
- A new series: add one entry to `data/books.yml` (or `collections.yml`) with its playlist ID.
- A single video: copy it from `data/inbox.yml` into `data/overrides.yml` with `book: <slug>`.
- A short in the wrong topic: add a line to `data/shorts/overrides.tsv` (id, topic, subtopic).

All of this can be done in the GitHub web editor.

## Still to confirm with the Ustadh's team

- Book names, Arabic titles, levels and the "Start here" order (`data/books.yml`, `data/site.yml`).
- The logo: the header uses a drawn open-book mark in the channel's gold. Replace `MARK` in
  `scripts/build.py` and `src/img/favicon.svg` with the channel's own emblem file when available.
- Whether to link SOK Academy, and whether the German lessons stay in their own corner.

## The Ustadh's posts on X

`scripts/posts.py` turns exports of the Ustadh's posts (@Alhaqqan90) into the written answers on the site.

```bash
python scripts/posts.py data/posts/raw/*.json   # read new exports, keep what was there before
python scripts/build.py
```

- **Exports never go into the repository.** They hold other people's names and handles. Put them in
  `data/posts/raw/` (ignored by git). Only the Ustadh's words, and each question without the asker's name,
  handle or links, go into `data/posts/posts.json`.
- **Kept:** his answers to questions people tagged him in (the question comes from the post he quoted), and his
  own posts long enough to stand alone. **Left out:** reposts, replies inside conversations, and short posts
  with no question beside them.
- **His words stay exactly as he wrote them.** The site only turns links into links.
- **Held back until a person looks** (listed in `data/posts/review.tsv` with the reason): politics and current
  events, posts that name or refute people, self-harm, and questions that are only a picture. Other flags in the
  same file (no topic yet, Arabic only, a video or photo in the post) stay on the site.
- **`data/posts/overrides.tsv`** is yours: `id<TAB>topic<TAB>subtopic<TAB>status`, where status is `show`
  (put a held post on the site), `hide`, or empty. It always wins over the rules.
- **`data/posts/slugs.tsv`** gives each post its page address once and never changes it, so links keep working.
