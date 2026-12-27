"""First-pass topic sorter for Garden of Ilm shorts. Usage: python3 -I classify.py raw.tsv outdir"""
import csv, re, sys, collections
src, outdir = sys.argv[1], sys.argv[2]
import os as _os
sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "..", "scripts"))
from topics import TOPICS, PRIORITY, R, COMP, KSUB, SUPPORT  # noqa: E402  (the rules live in scripts/topics.py)
import os
OV={}
ovp=os.path.join(outdir,"overrides.tsv")
if os.path.exists(ovp):
    for l in open(ovp,encoding="utf-8"):
        if l.startswith("#") or not l.strip(): continue
        i,t,sb=l.rstrip("\n").split("\t"); OV[i]=(t,sb)
rows=[]; seen=set()
for line in open(src, encoding="utf-8"):
    p=line.rstrip("\n").split("\t")
    if len(p)<4 or p[1] in seen: continue
    idx,vid,dur,title=p[:4]; seen.add(vid)
    t=title.replace("’","'").replace("‘","'")
    hits=[(tp,sub) for tp,sub,rx in COMP if rx.search(t)]
    if hits:
        primary=min((h[0] for h in hits), key=PRIORITY.index)
        sub=[h[1] for h in hits if h[0]==primary][0]
        names={TOPICS[h[0]] for h in hits}
        others=sorted(names-{TOPICS[primary]})
        conf="high" if len(names)==1 else "medium"
        topic=TOPICS[primary]
    else:
        topic,sub,others,conf="Unsorted","Needs a person to sort",[],"low"
    status="auto"
    if vid in OV:
        topic,sub=OV[vid]; status="reviewed"; conf="high"
        others=sorted({TOPICS[h[0]] for h in hits}-{topic}) if hits else []
    if topic=="Seeking knowledge":
        for nm,rx in KSUB:
            if re.search(rx,t,re.I): sub=nm; break
        else: sub="How to seek knowledge"
    mm,ss=dur.split(":")
    rows.append({"playlist_index":int(idx),"id":vid,"title":title,"duration_s":int(mm)*60+int(ss),
        "topic":topic,"subtopic":sub,"also_in":"; ".join(others),"confidence":conf,
        "sensitive":"yes" if sub==SUPPORT else "","status":status,
        "url":f"https://www.youtube.com/shorts/{vid}"})
with open(f"{outdir}/shorts-topics.csv","w",newline="",encoding="utf-8") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
ct=collections.Counter(r["topic"] for r in rows); cs=collections.Counter((r["topic"],r["subtopic"]) for r in rows)
print("total",len(rows), dict(collections.Counter(r["confidence"] for r in rows)))
for t,n in ct.most_common():
    print(f"{n:4d} {t}: "+"; ".join(f"{s} {k}" for (tt,s),k in sorted(cs.items(),key=lambda x:-x[1]) if tt==t))

import json
tree={}
for r in rows:
    tree.setdefault(r["topic"],{}).setdefault(r["subtopic"],[]).append({"id":r["id"],"title":r["title"],"duration_s":r["duration_s"],"also_in":[x for x in r["also_in"].split("; ") if x],"sensitive":bool(r["sensitive"]),"status":r["status"]})
order=sorted(tree,key=lambda t:(t=="Unsorted",-sum(len(v) for v in tree[t].values())))
out={"source":"YouTube playlist Shorts | Ustadh AbdulAziz al-Haqqan (PLv6TZluNhDk5cG_1NYb2xx2O-El9HQcLx)","read_on":"2026-12-20","count":len(rows),
     "topics":[{"topic":t,"count":sum(len(v) for v in tree[t].values()),"subtopics":[{"subtopic":s,"count":len(v),"shorts":v} for s,v in sorted(tree[t].items(),key=lambda x:-len(x[1]))]} for t in order]}
json.dump(out,open(f"{outdir}/shorts-topics.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
print("statuses",dict(collections.Counter(r["status"] for r in rows)),"sensitive",sum(1 for r in rows if r["sensitive"]))
