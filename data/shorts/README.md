# Garden of Ilm shorts, sorted by topic (first pass, 20 Dec 2026)

Source: the channel's "Shorts | Ustadh AbdulAziz al-Haqqan" playlist, read in a browser on 20 Dec 2026.
814 videos were listed; 808 are unique (a few appear twice).

- raw.tsv: playlist index, video id, length, cleaned title (channel suffix and hashtags removed).
- classify.py: keyword rules that give each short one topic and subtopic, plus "also_in" for other matches.
  Run: python3 -I classify.py raw.tsv .
- overrides.tsv: hand corrections (61 so far). They win over the rules and mark the short "reviewed".
- shorts-topics.csv: one row per short (topic, subtopic, also_in, confidence, sensitive, status, url).
- shorts-topics.json: the same, grouped topic > subtopic > shorts, ready to seed the site's data.

Confidence: high = only one topic matched or a person checked it; medium = several topics matched,
so a person should glance at it; low = nothing matched. "sensitive" marks shorts about self-harm,
suicide and depression; the site should show a gentle support note on those.
Nothing here links shorts to their full lessons yet; that needs the video descriptions (YouTube API).
