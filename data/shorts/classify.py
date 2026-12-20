"""First-pass topic sorter for Garden of Ilm shorts. Usage: python3 -I classify.py raw.tsv outdir"""
import csv, re, sys, collections
src, outdir = sys.argv[1], sys.argv[2]
TOPICS = {
 "belief": "Belief and Tawheed", "unseen": "Belief and Tawheed", "manhaj": "Sects and the right path",
 "prayer": "Prayer", "purity": "Purity and wudu", "pillars": "Fasting, zakat and Hajj",
 "quran": "Quran, dua and dhikr", "family": "Marriage, family and boundaries", "dress": "Dress and appearance",
 "media": "Games, media and fun", "money": "Money and work", "food": "Food, health and animals",
 "heart": "Heart and mind", "heartlow": "Heart and mind", "character": "Manners and daily life",
 "abroad": "Manners and daily life", "knowledge": "Seeking knowledge", "knowhi": "Seeking knowledge",
 "dawah": "Reverts, dawah and other beliefs", "channel": "About the channel",
}
# Most specific practical topic wins when several match; every other match is kept in also_in.
PRIORITY = ["heart","unseen","abroad","knowhi","purity","pillars","prayer","media","money","food","dress",
            "family","manhaj","belief","dawah","knowledge","quran","heartlow","character","channel"]
R = [
 ("heart","Hard feelings and hard questions", r"\b(suicid|end (his|her|my|their|your) life|own life|kill (my|him|her|your)self|self.?harm|hit and punish myself|hate myself|depress|taking of souls)"),
 ("heart","Lust and the secret habit", r"\b(lust|secret habit|masturbat|fantasi|porn)"),
 ("heart","Stress, sadness and anger", r"\b(stress|mentally|sad(ness)?\b|rage\b|ugly|hardship|grief|anxi|lonely|crying)"),
 ("heart","Waswas and doubts", r"\b(waswas|wasw|whisper|ocd\b|doubts? (about|in) (my )?(islam|faith|iman|allah|religion))"),
 ("unseen","Jinn, magic and the evil eye", r"\b(jinn|jin\b|sihr|magic|evil eye|ruqya|amulet|taweez|ta'?weez|shaytan|shaitan|satan|devil|whistl|horoscope|zodiac|astrolog|fortune|tarot|omen|superstit)"),
 ("abroad","Living in a non-Muslim country", r"\b(hijrah|hijra\b|move to|reside|abroad|in the west|non-?muslim (country|countries|land)|muslim country|visa\b|citizenship|claim to live|illegally)"),
 ("knowhi","Seeking knowledge", r"\b(universit|islamic studies|study islam|learn islam|students? of knowledge|seek(ing)? (the )?(ilm|knowledge)|sok\b|sok academy)"),
 ("purity","Periods and post-natal bleeding", r"\b(period|menstru|mens(es)?\b|haid|hayd|nifas|discharge|bleed)"),
 ("purity","Ghusl", r"\b(ghusl|janab|wet dream)"),
 ("purity","Wudu", r"\b(wudu|wudhu|ablution|tayammum|socks|khuff|khufs)"),
 ("purity","Cleanliness and najasah", r"\b(najas|najis|impur|urin|pee\b|toilet|bathroom|istinja|excret|taharah|saliva|dog)"),
 ("pillars","Fasting and Ramadan", r"\b(fast(ing|s)?\b(?! food)|ramadan|ramadhan|suhoor|suhur|iftar|sawm|siyam|arafah|ashura|muharram|shawwal|laylat|i.tikaf)"),
 ("pillars","Zakat and charity", r"\b(zakat|zakah|sadaq|charity|feed the poor)"),
 ("pillars","Hajj and umrah", r"\b(hajj|umrah|ihram|tawaf|makkah|mecca|qurban|udhiy|sacrific)"),
 ("prayer","Jumu'ah and Eid", r"\b(jumu|jummah|jumah|friday|khutb|eid\b)"),
 ("prayer","Travel and combining", r"\b(travel|shorten(ing)? (the )?(salah|prayer)|qasr|combin)"),
 ("prayer","Congregation and the imam", r"\b(congregation|behind (an |the )?imam|imam (missed|forgot|who|is|in ruku)|follow (the )?imam|still follow him|jama.?a|lead (the )?(salah|prayer)|masbuq)"),
 ("prayer","Missed and late prayers", r"\b(missed|miss (a|the|my|fajr)|qada\b|make up|late for|how late|latest time|not pray|doesn'?t pray|don'?t pray|abandon|punishment for not praying|forget whether)"),
 ("prayer","Night and extra prayers", r"\b(witr|tahajj|qiyam al|taraw|sunnah prayers?|rawatib|duha|istikhar|nafl|night prayer|qunoot)"),
 ("prayer","Adhan and prayer times", r"\b(adhan|azan|athan|iqama)"),
 ("prayer","How to pray", r"\b(fajr|isha\b|tasleem|taslim|masaajid|salah|salat|prayer|pray(ing|s|ed)?\b|sujood|sujud|sajd|ruku|tashahhud|takbir|rak.?ah|rakat|qibla|sutrah|masjid|mosque)"),
 ("media","Video games", r"\b(game|gaming|fortnite|minecraft|roblox|pokemon|pokémon|gta\b|call of duty|god of war|valorant|fifa|playstation|xbox|nintendo|mods?\b|emulator|console|pira(cy|ted|te)|card tricks|card games|poker|dice|ludo|carrom|uno\b|billiard|chess|among us)"),
 ("media","Music and nasheeds", r"\b(music|song|nasheed|singing|singer|instrument|violin|daf\b|drum|piano|guitar)"),
 ("media","Images, drawing and photos", r"\b(drawing|draw(?! closer)|picture|photo|image|tasweer|statue|doll|human figures|3d characters|portrait|paint|sculpt|emoji|teddy)"),
 ("media","Shows, anime and books", r"\b(actor|acting|movie|film|anime|manga|netflix|cartoon|tv\b|novel|fiction|stories|story\b|harry potter|marvel|superhero|reels?\b|haram content)"),
 ("media","Phones, social media and AI", r"\b(social media|instagram|tiktok|snapchat|youtube|twitter|discord|ai\b|chatgpt|influencer|vpn|repost)"),
 ("media","Sports and fitness", r"\b(formula 1|barcelona|real madrid|scuba|box(ing)?\b|mma|martial|gym|football|soccer|sport|wrestl|karate|swim)"),
 ("money","Interest, banks and loans", r"\b(riba|interest|bank|loan|mortgage|debt|credit card|student finance)"),
 ("money","Trading, stocks and crypto", r"\b(trading|trade\b|stocks?\b|crypto|bitcoin|forex|invest|nft|bet(ting)?\b|gambl|lottery|casino)"),
 ("money","Insurance and warranties", r"\b(insur|warranty)"),
 ("money","Jobs and earning", r"\b(temu|shein|shop(ping)?\b|cv\b|job|work(ing)? (as|at|in|for)|salary|income|earn|business|sell(ing)?\b|buy(ing)?\b|money|career|wage|dropship|commission|tax\b|accountant|retail|store|smuggled|forge)"),
 ("food","Alcohol, smoking and vaping", r"\b(alcohol|wine|beer|drunk|intoxic|smok|vape|vaping|shisha|hookah|cigar|weed|cannabis|drugs?\b|nicotine)"),
 ("food","Halal food and meat", r"\b(eat(ing)?\b|food|meat|chicken|pork|pig\b|gelatin|slaughter|zabih|dhabih|frogs?\b|crab|shrimp|prawn|lobster|seafood|restaurant|drink(ing)?\b)"),
 ("food","Health and medicine", r"\b(steroid|talbina|medic|doctor|hijam|cupping|vaccin|surgery|pill\b|contracept|birth control|ivf|organ\b|organ donation|blood|tooth|teeth|braces|illness|disease)"),
 ("food","Animals and pets", r"\b(cockroach|cats?\b|pets?\b|animal|bird|insect|lizard|spider)"),
 ("dress","Hijab, niqab and awrah", r"\b(hijab|hijabi|niqab|abaya|jilbab|khimar|awrah|tabarruj|face veil|covering the face|woman.s voice|modest)"),
 ("dress","Hair, beard and body", r"\b(unibrow|botox|wrinkle|beard|shav|eyebrow|pluck|hair|laser|wax\b|tattoo|pierc|nail polish|nails?\b|henna|dye|wig\b|moustache|mustache|sideburn|circumcis)"),
 ("dress","Jewellery, clothes and makeup", r"\b(diamond|makeup|make-up|lipstick|perfume|fragrance|jewel|rings?\b|chain|necklace|gold\b|silver|silk|anklet|bracelet|earring|clothes|clothing|wear(ing)?\b|trousers|pants|isbal|thobe|skirt|hoodie|jeans|shoes|barefoot|sleeveless)"),
 ("family","Mixing and boundaries", r"\b(mahram|non.?mahram|mix(ing|ed)?\b|hug\b|shak(e|ing) hands?|handshake|affection|opposite gender|alone with|khalwa|gaze|go(ing)? outside|talk to (a )?non)"),
 ("family","Talking, crushes and finding a spouse", r"\b(crush|talk(ing)? (to|with) (a|the|my) (girl|boy|guy|woman|man|sister|brother)|dating|date to marry|girlfriend|boyfriend|future (wife|husband|spouse)|marry a specific|want to marry|let a girl know|in love|haram relationship|text(ing)? a (sister|girl|brother)|texts are halal|find a (spouse|practicing))"),
 ("family","Marriage and spouses", r"\b(marri|marry|wife|wives|husband|spouse|nikah|wali\b|mahr\b|dowry|wedding|walimah|divorce|talaq|polygyn|engag|mother-in-law)"),
 ("family","Parents and family", r"\b(parent|mother|mom\b|mum\b|father|dad\b|brother|sister|sibling|famil|child|kids?\b|son\b|daughter|cousin|uncle|aunt|relative|grand|wedlock|newborn)"),
 ("manhaj","Khawarij, rulers and revolt", r"\b(khawa|khawarij|kharij|khurooj|khuruj|rulers?\b|ruling by|revolt|rebel|protest|takfiri|isis|terror|government|president|politic|democra|voting|elections?|warning to the youth|not a fight|he.s a muslim|conditions come|mu.tazil|fighting the muslim)"),
 ("manhaj","Innovations and celebrations", r"\b(bid.?ah|bidah|innovat|celebrat|birthday|christmas|halloween|new year|valentine|mawlid|milad|graduation|not from islam)"),
 ("manhaj","Groups and sects", r"\b(followers|faris hammadi|assim|different opinions|sufi|ash.?ari|athari|maturidi|shia|shi.?a\b|rafid|ahmadi|quranist|madkhal|murji|salafis?\b|ikhwan|tabligh|deobandi|barelvi|sects?\b|firqa|manhaj|methodolog|abu hanifa)"),
 ("belief","Tawheed and shirk", r"\b(jariyah|fawq|udhr|jahl|istihlal|abd an-?nabi|create us|fundamental principles|this is the deen|land .?lord|tawh|tawhid|towheed|uloohiy|rububiy|asma|sifaat|attributes|shirk|idol|worship|ilaaha|ilaha|kalimah|shahada|stingy|qadr|destiny|decree|written|kufr|kafir|disbeli|belief and|takfir|apostat|murtad|munafiq|aqee|aqid|aqeed|tawakkul|creed)"),
 ("belief","Death, the grave and the hereafter", r"\b(death|die(d|s)?\b|dead\b|deceased|not alive|passed away|late mother|graves?\b|funeral|janazah|hereafter|akhirah|jannah|paradise|heaven|hell\b|jahannam|day of judg|resurrect|barzakh|dajjal|mahdi)"),
 ("belief","The Prophet ﷺ and the Sunnah", r"\b(prophets?\b|messenger|ﷺ|sunnah|seerah|sahab|companions?|khidr|hadith rejecter|no islam without)"),
 ("dawah","Reverts, dawah and other beliefs", r"\b(revert|convert|new muslim|become a muslim|make me a muslim|accept(ing)? islam|non-?muslim|hindu|christian|jewish|buddhist|atheis|evolution|creation can|out of nothing|fastest growing|other religion|da.?wah|what is islam|hates women|baarik)"),
 ("knowledge","Seeking knowledge", r"\b(usool|usul|ajurrum|i.rab|fi.l madi|bulugh|commentary|translator|malik and|mulk|philosophy|maulana|knowledge|ilm\b|scholars?|shaykh|sheikh|mashay|ibn (baz|taymiyy|al-?qayyim|uthaym)|al-?albani|books?\b|study|studying|learn|fatwa|madhhab|madhab|mufti|teacher|course|academy|arabic|matn|hadith|mustalah|sahih|hasan|hanbali|revise|lesson|notes|hamawiyyah|wasitiyyah)"),
 ("quran","Quran and tafsir", r"\b(quran|qur.?an|mushaf|surah|surat|ayah|ayat|verse|tafsir|tafseer|recit|hifz|memori|tajweed|fatiha|fatihah|bismillah|aalameen|maqamat)"),
 ("quran","Dua and dhikr", r"\b(dua|du.a|duaa|supplicat|dhikr|zikr|adhkar|subhan|istighfar|astaghfir|salawat|thank allah|wiping the face)"),
 ("heartlow","Iman, sins and repentance", r"\b(sweetness of iman|increase iman|iman|repent|tawbah|sins?\b|sinful|sinning|forgiv|hypocri|riya|showing off|sincer|close(r)? to allah|give up something|arrogan|patien|sabr|pride|envy|jealous|humble|discipline|consistent|wasting time|decision|advise me|victory)"),
 ("character","Manners, speech and daily life", r"\b(racism|arguing|harsh|standing up|yawn|suspicious|salam|salaam|hello|greet|lying|lie\b|backbit|gossip|swear|wallahi|oath|curs|n.?word|insult|mock|joke|prank|promise|honest|cheat|steal|exam|school|homework|neighbo|friends?\b|manners|adab|akhlaq|kind|respect|anger|sleep|dream|names?\b|naming|bully|cut ties|raise their voice)"),
 ("channel","About the channel and events", r"\b(ask you a question|deutsch|already posted|conference|highlight|library tour|where are you from|channel|series|dawra|dawrah|podcast|i love you|emphasize|website update)"),
]
COMP = [(t,s,re.compile(p, re.I)) for t,s,p in R]
KSUB=[("Arabic and grammar", r"\b(arabic|ajurrum|i.rab|fi.l madi|nahw|malik and|mulk)"),
 ("SOK Academy and courses", r"\b(sok\b|academy|course|lesson|revise|notes|structured)"),
 ("Scholars and who to learn from", r"\b(scholars?|shaykh|sheikh|albani|ibn baz|ibn al-?qayyim|follow you|maulana|reliable|your student|mashay|where did you study|study sharia|ustadh abdulaziz|imam al bukhari|hisham|omaisan)"),
 ("Books and what to study", r"\b(books?\b|commentary|matn|hadith|mustalah|bulugh|usool|madhh?ab|fiqh|philosophy|universit|translator|aqeedah or|first\?)")]
SUPPORT = "Hard feelings and hard questions"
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
