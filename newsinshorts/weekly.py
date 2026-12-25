"""The weekly video "Real or Fake?".

prepare   finds this week's checked deepfakes, writes a script in which every fact has its source line, photographs the
          sources and saves it all as a pack (branch `weekly`). The recording page (record.html) shows that script.
build     takes the presenter's recording, cuts the 16:9 video around it and writes the title, chapters and thumbnail.
upload    sends it to YouTube with a public time on the next free evening.

The voice is always the presenter's own. Without a recording there is no video."""
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
from . import broll, db, pipeline, script, sources, voice as V

IST = timezone(timedelta(hours=5, minutes=30))
FAKE = re.compile(r"\bAI\b.{0,30}\b(?:generated|made|created|fake|video|image|clip|voice|audio)|deep ?fake|made (?:by|with|using) AI|synthetic (?:video|image|audio|voice)|voice clon|(?:digitally|is|was|are) (?:altered|manipulated|edited)|manipulated|doctored", re.I)
DOUBT = re.compile(r"\b(?:no evidence|unproven|unverified|top debunks|year ender|explained|analysis|what we know|is real|not ai|did not|terms of service|quiz|weekly|round-?up)\b", re.I)
# Subjects this show leaves alone: sexual content, children, victims, deaths and religious hatred.
AVOID = re.compile(r"\b(?:nud(?:e|es|ity)|naked|sex\w*|porn\w*|explicit|intimate|rape\w*|molest\w*|child(?:ren)?|minors?|girls?|teen\w*|baby|suicid\w*|self-harm|murder\w*|kill\w*|dead|dies|died|death|obituary|"
                   r"corpse|execution|behead\w*|massacre|genocide|terror\w*|bomb\w*|shoot(?:ing|er)|epstein|trafficking|muslims?|hindus?|christians?|jews?|jewish|sikhs?|islam\w*|temples?|mosques?|quran|communal|riots?|lynch\w*|caste)\b", re.I)
WORDS_A_MINUTE = 125
ASK_SECONDS = 40


def say(text):
    return dict(say=" ".join(text.split()))


def verdict(title):
    return "DEEPFAKE" if re.search(r"deep ?fake", title, re.I) else "AI-GENERATED" if re.search(r"\bAI\b|synthetic|voice clon", title, re.I) else "MANIPULATED"


def medium(title, text):
    """What kind of fake it is, from the headline first and the article after that."""
    for part in (title, text[:1500]):
        for name, pat in (("audio", r"\b(?:audio|voice|call recording)\b"), ("video", r"\b(?:videos?|clips?|footage)\b"), ("image", r"\b(?:images?|photos?|pictures?|photographs?)\b")):
            if re.search(pat, part, re.I):
                return name
    return "video"


def candidates(entries, now, days=8):
    """Fact checks about made or altered media, newest first, one subject once and no publisher twice in a row."""
    keep, seen = [], []
    good = [e for e in entries if 0 <= now - e["published"] <= days * 86400 and FAKE.search(e["title"]) and not DOUBT.search(e["title"]) and not AVOID.search(e["title"] + " " + e.get("summary", ""))]
    names = lambda t: {w for w in re.findall(r"\b[A-Z][a-z]{3,}\b", t)} - {"Fact", "Check", "Video", "Image", "Viral", "Clip", "Claim", "Shows", "Showing", "Shared", "Deepfake", "Fake", "Manipulated", "Generated", "Real", "Photo", "Images", "Videos"}
    for e in sorted(good, key=lambda e: -e["published"]):
        who = names(e["title"])
        if any(who & s for s in seen):
            continue
        seen.append(who)
        keep.append(e)
    out = []
    while keep:                                  # spread the publishers, so the show does not lean on one of them
        used = [x["publisher"] for x in out]
        out.append(keep.pop(min(range(len(keep)), key=lambda i: (used.count(keep[i]["publisher"]), i))))
    return out


def gather(log=print):
    import calendar
    import feedparser
    out = []
    for s in sources.weekly()["checks"]:
        try:
            _, body = sources.fetch(s["feed"])
            rows = feedparser.parse(body).entries
            for e in rows:
                ts = e.get("published_parsed") or e.get("updated_parsed")
                if ts and e.get("link", "").startswith("https://") and s["name"] in {o["name"] for o in sources.owners(e["link"])}:
                    out.append(dict(publisher=s["name"], title=sources.clean(e.get("title")), url=e["link"].split("#")[0], summary=sources.clean(e.get("summary"))[:500], published=calendar.timegm(ts)))
            log(f"{s['name']}: {len(rows)} checks")
        except Exception as exc:
            log(f"{s['name']}: not read, {type(exc).__name__} {str(exc)[:80]}")
    return out


def read(item):
    import trafilatura
    url, body = sources.fetch_again(item["url"])
    text = trafilatura.extract(body, include_comments=False, include_tables=False) or ""
    if len(text.split()) < 90:
        raise ValueError("too little text")
    if AVOID.search(text[:700]):
        raise ValueError("a subject this show leaves alone")
    t = datetime.fromtimestamp(item["published"], IST)
    return dict(publisher=item["publisher"], title=re.sub(r"^fact.?check:?\s*", "", item["title"], flags=re.I), url=url, date=f"{t.day} {t:%b %Y}", text=text)


def case(item, week, n, ask):
    """One checked fake as a section: what was shared, who checked it, how they found out."""
    art = read(item)
    st = script.write([art], "en", ask, "check")
    sid = f"weekly-{week}-case-{n}".lower()
    pipeline.folder(sid).mkdir(parents=True, exist_ok=True)
    story = dict(id=sid, domain="AI", title=art["title"], lang="en", hook=st["hook"], beats=[dict(b) for b in st["beats"]], template="check",
                 sources=[{k: art[k] for k in ("publisher", "title", "url", "date")}])
    broll.scenes(story, ask)
    return dict(story, kind="case", verdict=verdict(item["title"]), medium=medium(item["title"], art["text"]))


def headlines(feed, now, n=3):
    """The week's AI stories that were already published and checked as Shorts."""
    out = []
    for s in sorted(feed.get("shorts", []), key=lambda s: (bool(s.get("preprint")), -s.get("added", 0))):      # papers only when labs and the press had less
        if s["lang"] == "en" and s["domain"] == "AI" and 0 < now - s.get("added", 0) < 7 * 86400 and not {"learn", "ranking"} & set(s.get("topics") or []) \
                and sum(s["sources"][0]["publisher"] == x["sources"][0]["publisher"] for x in out) < 1 + (n > 3) and s["sources"][0]["url"] not in {x["sources"][0]["url"] for x in out}:
            out.append(s)
    return out[:n]


def assemble(week, number, cases, lesson, news, cfg):
    """The running order, as cards. A `say` card is read aloud; an `ask` card is answered in the presenter's own words."""
    who, many = cfg["presenter"], {1: "One viral post", 2: "Two viral posts", 3: "Three viral posts", 4: "Four viral posts"}[len(cases)]
    secs = [dict(id="open", chip="THIS WEEK", title=cfg["show"], list=[c["hook"].rstrip(".") for c in cases], cards=[
        say(f"{many}. Millions of phones. Were they real, or fake?"), say(f"{who['hello']} This is {cfg['show'].rstrip('?')}, on News In Shorts."),
        say("We look at what was shared, how it was checked, and what you can do yourself."), say(f"And stay to the end for one check you can use today: {lesson['title'][0].lower() + lesson['title'][1:]}.")])]
    for n, c in enumerate(cases):
        qs = cfg["questions"][c["medium"]]
        picks = [qs[(number + 2 * n) % len(qs)], qs[(number + 2 * n + 1) % len(qs)]]
        secs.append(dict(id=f"case-{n + 1}", chip=f"CASE {n + 1}", title=c["hook"], verdict=c["verdict"], source=c["sources"][0], story=c["id"], cards=
                         [say(f"Case {('one', 'two', 'three', 'four')[n]}. {script.sentence(c['hook'])}")] + [dict(say=b["text"], beat=i, quote=b["evidence"]["quote"]) for i, b in enumerate(c["beats"])]
                         + [dict(ask=q, hint=h) for q, h in picks]))
    secs.append(dict(id="lesson", chip="TRY THIS", title=lesson["title"], points=lesson["points"], story=f"weekly-{week}-lesson".lower(),
                     cards=[say(x) for x in lesson["say"]] + [dict(ask=lesson["ask"][0], hint=lesson["ask"][1])]))
    if news:
        secs.append(dict(id="news", chip="AI THIS WEEK", title="AI news in one minute", story=f"weekly-{week}-news".lower(), cards=[
            dict(say=f"{('First', 'Next', 'And')[min(i, 2)]}, {s['sources'][0]['publisher']} reports: {script.sentence(s['hook'])} {' '.join(V.sentences(s['text'])[:2])}", item=i, line=s["hook"], source=dict(s["sources"][0])) for i, s in enumerate(news)]))
    secs.append(dict(id="close", chip="YOUR TURN", title="Seen something suspicious?", cards=[
        say("Seen a video this week that you are not sure about? Write it in the comments, and I may check it next time."), say("Subscribe for a new check every week. And before you share: stop, look, and search.")]))
    return secs


def minutes(secs):
    cards = [c for s in secs for c in s["cards"]]
    return sum(len(c.get("say", "").split()) for c in cards) / WORDS_A_MINUTE + sum("ask" in c for c in cards) * ASK_SECONDS / 60


def photograph(st, folder, log=print):
    """The headline of the source page and the sentence behind each line. One that cannot be found is left out."""
    from .capture import Camera
    (folder / "shots").mkdir(parents=True, exist_ok=True)
    src = st["sources"][0]
    with Camera(folder / "shots") as cam:
        cam.open(src["url"])
        for strict in (True, False):                 # the article's own title first, otherwise the page's main heading
            try:
                shot = cam.headline("head_0", src["title"], strict)
                if cam.found:
                    st["posts"] = [dict(source=0, file=f"shots/{shot}")]
                    break
            except Exception as exc:
                log(f"Headline: {type(exc).__name__} {str(exc)[:90]}")
        for i, b in enumerate(st["beats"]):
            try:
                q = cam.quote(f"quote_{i}", b["evidence"]["quote"])
                if q:
                    b["shot"] = dict(file=f"shots/{q[0]}", highlights=q[1])
            except Exception as exc:
                log(f"Sentence {i}: {type(exc).__name__} {str(exc)[:90]}")
    log(f"{src['publisher']}: {'headline, ' if st.get('posts') else ''}{sum('shot' in b for b in st['beats'])} of {len(st['beats'])} sentences photographed")


def prepare(out, feed, ask=None, now=None, log=print):
    from .capture import Camera
    cfg, now = sources.weekly(), now or time.time()
    ask, out = ask or script.llm, Path(out)
    week = "{0}-W{1:02}".format(*datetime.fromtimestamp(now, IST).isocalendar()[:2])
    number = int(last(out).get("number", 0)) + 1
    found, cases, tried = candidates(gather(log), now, cfg["days"]), [], []
    log(f"{len(found)} checked fakes this week")
    for item in found[:10]:
        if len(cases) == cfg["cases"]:
            break
        try:
            cases.append(case(item, week, len(cases) + 1, ask))
            log(f"Case {len(cases)}: {item['publisher']}: {item['title']}")
        except Exception as exc:
            tried.append(f"{item['title'][:70]}: {type(exc).__name__} {str(exc)[:160]}")
            log("Passed over: " + tried[-1])
    if len(cases) < 2:
        raise RuntimeError("Fewer than two checked fakes could be told with sources this week. " + " | ".join(tried))
    lesson = cfg["lessons"][(number - 1) % len(cfg["lessons"])]
    news = headlines(feed, now, cfg["news"])
    script.rest()
    secs = assemble(week, number, cases, lesson, news, cfg)
    extra = dict(id=f"weekly-{week}-lesson".lower(), domain="AI", title=lesson["title"], hook=lesson["title"], beats=[dict(text=x, scenes=[lesson["scenes"][i % len(lesson["scenes"])]]) for i, x in enumerate(lesson["say"])])
    wire = dict(id=f"weekly-{week}-news".lower(), domain="AI", title="AI news", hook="AI news", beats=[dict(text=s["hook"] + " " + s["text"]) for s in news])
    if news:
        broll.scenes(wire)
    for f in out.glob("*"):
        if f.name != "last.json":
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    for st in cases + [extra] + ([wire] if news else []):
        d = pipeline.folder(st["id"])
        d.mkdir(parents=True, exist_ok=True)
        if st.get("kind") == "case":
            try:
                photograph(st, d, log)
            except Exception as exc:
                log(f"Source page not photographed for {st['id']}: {type(exc).__name__} {str(exc)[:100]}")
        elif st is wire:
            (d / "shots").mkdir(exist_ok=True)
            with Camera(d / "shots") as cam:
                st["cards"] = {}
                for i, s in enumerate(news):
                    try:
                        cam.open(s["sources"][0]["url"])
                        shot = cam.headline(f"head_{i}", s["sources"][0].get("title", ""), True)
                        if cam.found:
                            st["cards"][str(i)] = f"shots/{shot}"
                    except Exception as exc:
                        log(f"Headline not photographed: {type(exc).__name__}")
        broll.prepare(st, d)
        dst = out / st["id"]
        dst.mkdir(parents=True)
        for f in [*d.glob("broll*.jpg"), *d.glob("broll*.mp4")]:
            shutil.copy(f, dst / f.name)
        if (d / "shots").is_dir():
            shutil.copytree(d / "shots", dst / "shots", ignore=lambda p, names: [n for n in names if n.startswith("full_")])
        (dst / "story.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    pack = dict(week=week, number=number, made=int(now), presenter=cfg["presenter"], show=cfg["show"], minutes=round(minutes(secs), 1), sections=secs)
    (out / "current.json").write_text(json.dumps(pack, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"{week}: {len(cases)} cases, about {pack['minutes']} minutes")
    return pack


def last(folder):
    f = Path(folder) / "last.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}


def note(pack, repo):
    """The message that tells the presenter the script is ready. Plain Markdown, so it also works without the page."""
    page = "https://{0}.github.io/{1}/record.html".format(*repo.split("/"))
    cases = "\n".join(f"- **{s['title']}** ([{s['source']['publisher']}]({s['source']['url']}))" for s in pack["sections"] if s.get("source"))
    lines = [f"@{repo.split('/')[0]} the script for **{pack['show']} #{pack['number']}** is ready. It takes about {round(pack['minutes'])} minutes to read.", "",
             f"1. **[Open the recording page]({page})** on your phone. Read each part, and answer the questions in your own words.",
             "2. Tap **Save recording**. One file is saved to your phone.",
             f"3. [Upload that file here](https://github.com/{repo}/upload/main/my-voice) and tap **Commit changes**.", "",
             "The video is then made and scheduled on YouTube by itself, and I write the link here. No recording means no video this week.", "", "### This week's cases", cases, "",
             "Please read the source links first. You are the expert: change any sentence you don't agree with.", "", "<details><summary>The whole script</summary>", ""]
    for s in pack["sections"]:
        lines += [f"**{s['chip']}: {s['title']}**", ""] + [f"> 💬 *In your own words:* {c['ask']} ({c['hint']})" if "ask" in c else c["say"] for c in s["cards"]] + [""]
    return "\n".join(lines + ["</details>"])


# ---------- the recording ----------
def unpack(path, folder):
    """The file from the recording page: one sound file per part, and the moments at which each card was opened."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 300_000_000 or len(z.infolist()) > 60:
            raise ValueError("The recording is too large")
        info = json.loads(z.read("recording.json"))
        for part in info["parts"]:
            if not re.fullmatch(r"[a-z0-9-]{2,30}\.(?:webm|m4a|mp4|ogg|wav|mp3)", part["file"]):
                raise ValueError("Unknown file in the recording")
            (folder / part["file"]).write_bytes(z.read(part["file"]))
    return info


def clean(src):
    """One part as sound: low rumble and room noise reduced, level evened."""
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-af", "highpass=f=75,afftdn=nr=10:nf=-32,loudnorm=I=-18:TP=-2:LRA=8", "-ac", "1", "-ar", str(V.SR), "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32).copy()


def edges(a, room=.3):
    """Where speech starts and ends, in seconds, with a little air on both sides."""
    f = V.SR // 50
    if len(a) < f * 10:
        raise ValueError("a part of the recording is empty")
    level = np.sqrt((a[: len(a) // f * f].reshape(-1, f) ** 2).mean(1))
    loud = np.flatnonzero(level > max(.006, .12 * np.percentile(level, 95)))
    if not len(loud):
        raise ValueError("a part of the recording is silent")
    return max(0., loud[0] / 50 - room), min(len(a) / V.SR, (loud[-1] + 1) / 50 + room + .15)


def timeline(pack, info, folder, gap=.55):
    """Sections with exact card times, and the whole voice track. A part that was not recorded is left out."""
    parts, t, sound, secs = {p["id"]: p for p in info["parts"]}, .4, [np.zeros(int(.4 * V.SR), np.float32)], []
    for s in pack["sections"]:
        p = parts.get(s["id"])
        if not p:
            continue
        a = clean(Path(folder) / p["file"])
        lo, hi = edges(a)
        voice = a[int(lo * V.SR): int(hi * V.SR)]
        n, dur = len(s["cards"]), len(voice) / V.SR
        marks = [max(0., m / 1000 - lo) for m in (p.get("marks") or [0])[:n]]
        cards = []
        for i, c in enumerate(s["cards"][: len(marks)]):
            start = 0. if i == 0 else min(dur, marks[i])
            end = min(dur, marks[i + 1]) if i + 1 < len(marks) else dur
            if end - start > .6:                                    # a skipped card is not shown
                cards.append(dict(c, at=t + start, till=t + end))
        if not cards:
            continue
        cards[0]["at"], cards[-1]["till"] = t, t + dur + gap
        secs.append(dict(s, cards=cards, at=t, till=t + dur + gap))
        sound += [voice, np.zeros(int(gap * V.SR), np.float32)]
        t += dur + gap
    if not {"open"} < {s["id"] for s in secs}:
        raise ValueError("The recording needs the opening and at least one more part")
    return secs, np.concatenate(sound), t


def stamp(t):
    return f"{int(t) // 60}:{int(t) % 60:02}"


def words_for(pack, secs):
    """Title, description with chapters, and tags."""
    cases = [s for s in secs if s["id"].startswith("case")]
    lead = cases[0]["title"].rstrip(".") if cases else pack["show"]
    title = script.fit_title(f"{lead} | {pack['show']} #{pack['number']}", 100, lead)
    chapters = [(0, "Real or fake? This week")] + [(s["at"], {"lesson": "Try this: ", "news": "", "close": ""}.get(s["id"], f"{s['chip'].title()}: ") + s["title"].rstrip(".")) for s in secs[1:]]
    lines = [f"{pack['show']} A deepfake researcher checks this week's viral videos, pictures and voices.", "",
             *[f"{c['chip'].title()}: {c['title'].rstrip('.')}" for c in cases], "", "Chapters", *[f"{stamp(a)} {b}" for a, b in chapters], "",
             "Seen something suspicious? Write it in the comments.", "Subscribe for a new check every week: https://www.youtube.com/@ainewsinshorts?sub_confirmation=1", "", "Fact checks and sources",
             *[f"{s['source']['publisher']}: {s['source']['url']}" for s in cases], *[f"{c['source']['publisher']}: {c['source']['url']}" for s in secs for c in s["cards"] if c.get("source")], "",
             "Presented by a " + pack["presenter"]["name"].lower() + ". Fact checks are credited to the organisations above. Background footage from Wikimedia Commons:", *pack.get("credits", []), "", "#Deepfake #FactCheck #AI"]
    from .mirror import nameless
    text = nameless("\n".join(lines).replace("<", "").replace(">", ""))
    while len(text.encode()) > 4900 and pack.get("credits"):
        pack = dict(pack, credits=pack["credits"][:-1])
        return words_for(pack, secs)
    tags = ["deepfake", "deepfake detection", "real or fake", "fact check", "AI video", "fake video check", "how to spot a deepfake", "AI news", "viral video fact check", "News In Shorts"]
    return dict(title=title, description=text, tags=tags)


def next_evening(now=None):
    """6:30 pm in India, when both India and the UK are awake. At least three hours away, so there is time to look first."""
    now = datetime.fromtimestamp(now or time.time(), IST)
    at = now.replace(hour=18, minute=30, second=0, microsecond=0)
    while at - now < timedelta(hours=3):
        at += timedelta(days=1)
    return at


def build(folder, recording, out, log=print):
    from . import wide
    folder, out = Path(folder), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pack = json.loads((folder / "current.json").read_text(encoding="utf-8"))
    info = unpack(recording, out / "voice")
    if info.get("week") != pack["week"]:
        raise ValueError(f"This recording is for {info.get('week')}, but the current script is {pack['week']}")
    secs, sound, total = timeline(pack, info, out / "voice")
    pack["credits"] = wide.render(pack, secs, sound, total, folder, out / "video.mp4", out / "thumbnail.jpg", log)
    meta = dict(words_for(pack, secs), week=pack["week"], number=pack["number"], seconds=round(total))
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"{meta['title']} · {stamp(total)}")
    return meta


def upload(folder, out, privacy="public", log=print):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build as service
    from googleapiclient.http import MediaFileUpload
    from .mirror import SCOPES, login, verify
    folder, out = Path(folder), Path(out)
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    if last(folder).get("week") == meta["week"]:
        raise RuntimeError("This week's video is already on YouTube: https://youtu.be/" + last(folder)["video"])
    info = login()
    api = service("youtube", "v3", credentials=Credentials.from_authorized_user_info(info, info.get("scopes") or SCOPES))
    verify(api)
    at = next_evening()
    status = dict(privacyStatus="private", selfDeclaredMadeForKids=False, containsSyntheticMedia=False)
    if privacy == "public":
        status["publishAt"] = at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    body = dict(snippet=dict(title=meta["title"], description=meta["description"], tags=meta["tags"], categoryId="28", defaultLanguage="en", defaultAudioLanguage="en"), status=status)
    done = api.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(out / "video.mp4"), mimetype="video/mp4", resumable=True), notifySubscribers=True).execute(num_retries=3)
    item = dict(week=meta["week"], number=meta["number"], video=done["id"], title=meta["title"], at=int(at.timestamp()) if privacy == "public" else 0)
    (folder / "last.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
    try:
        api.thumbnails().set(videoId=done["id"], media_body=MediaFileUpload(str(out / "thumbnail.jpg"), mimetype="image/jpeg")).execute()
    except Exception as exc:                     # needs a verified phone number on the channel
        item["thumbnail"] = False
        log(f"::warning::YouTube did not take the thumbnail: {str(exc)[:160]}")
    log(f"https://youtu.be/{done['id']} goes public on {at:%a %d %b at %H:%M} India time" if privacy == "public" else f"https://youtu.be/{done['id']} is private")
    return item
