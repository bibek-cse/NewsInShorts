"""The two evergreen series of AI News.

"How it works": one subject from config/learn.yaml, explained from its reference pages.
"Which AI leads": the open Arena leaderboard data, told by code. No language model touches a rank or a score."""
import json
import re
import time
from functools import lru_cache
from urllib.parse import quote, urlencode
import yaml
from . import ROOT, sources

WIKI = "https://en.wikipedia.org/wiki/"
AGAIN = 150 * 86400                         # a subject can come back after five months


@lru_cache(1)
def series():
    data = yaml.safe_load((ROOT / "config" / "learn.yaml").read_text(encoding="utf-8"))
    return {k: [dict(x, id=str(x["id"]), series=k, urls=[p if p.startswith("https://") else WIKI + p for p in x["pages"]]) for x in v] for k, v in data.items()}


def find(lesson_id):
    return next(x for rows in series().values() for x in rows if x["id"] == lesson_id)


def queue(feed):
    """Subjects not told lately, as clusters like the news ones: the series told least comes first."""
    done, now = feed.get("learned", {}), time.time()
    left = {k: [x for x in rows if now - done.get(x["id"], 0) > AGAIN] for k, rows in series().items()}
    told = {k: sum(x["id"] in done for x in rows) / len(rows) for k, rows in series().items()}
    out = []
    while any(left.values()):
        for k in sorted(left, key=lambda k: told[k]):
            if left[k]:
                x = left[k].pop(0)
                pub = sources.source_for(x["urls"][0], "AI")
                out.append(dict(domain="AI", kind="learn", lesson=x["id"], title=x["title"], score=50, publishers=[pub["name"]],
                                items=[dict(url=x["urls"][0], title=x["title"], summary="", publisher=pub["name"], domain="AI", published=now)]))
    return out


def sections(text, focus, room=9000):
    """The opening of an article, then the sections whose headings match, as plain sentences."""
    parts = re.split(r"\n(={2,4}) *(.+?) *\1\n", "\n" + text)
    lead = parts[0].strip()
    out, used = [lead[:2600]], len(lead[:2600])
    for head, body in zip(parts[2::3], parts[3::3]):
        body = body.strip()
        if re.search(focus or ".", head, re.I) and len(body) > 120 and not re.search(r"see also|references|further|external|notes", head, re.I):
            out.append(body[:3200]); used += len(out[-1])
        if used > room:
            break
    return re.sub(r"[ \t]+", " ", "\n".join(out))


def wikipedia(url, focus):
    page = url.removeprefix(WIKI)
    api = "https://en.wikipedia.org/w/api.php?" + urlencode(dict(action="query", prop="extracts", explaintext=1, format="json", redirects=1, titles=page.replace("_", " ")))
    _, body = sources.fetch_again(api)
    doc = next(iter(json.loads(body)["query"]["pages"].values()))
    text = doc.get("extract") or ""
    if len(text.split()) < 200:
        raise ValueError("Reference page is too short: " + page)
    return dict(publisher="Wikipedia", outlet=False, title=doc["title"], url=WIKI + quote(doc["title"].replace(" ", "_"), safe="()_-,'"), date="", text=sections(text, focus))


def read(lesson_id):
    """The reference pages of a subject, in the form the writer expects."""
    import trafilatura
    x, out = find(lesson_id), []
    for url in x["urls"]:
        if url.startswith(WIKI):
            out.append(wikipedia(url, x.get("focus")))
            continue
        final, body = sources.fetch_again(url)
        text = trafilatura.extract(body, include_comments=False, include_tables=False) or ""
        if len(text.split()) < 90:
            raise ValueError("Reference page is too short: " + url)
        m = trafilatura.extract_metadata(body)
        out.append(dict(publisher=sources.source_for(final, "AI")["name"], outlet=False, title=re.split(r" [|\u2013-] ", (m and m.title) or x["title"])[0], url=final, date="", text=text[:12000]))
    return out


# ---------- the model ranking ----------
DATA = "lmarena-ai/leaderboard-dataset"
PAGE = "https://huggingface.co/datasets/" + DATA
SKILLS = [("text", "Everyday chat", "For everyday chat"), ("webdev", "Building websites", "For building websites"), ("agent_capability", "Agent tasks", "For long agent tasks"),
          ("text_to_image", "Making pictures", "For making pictures"), ("text_to_video", "Making video", "For making video"), ("search", "Web search", "For searching the web"), ("vision", "Reading images", "For reading images")]
MAKER = {"openai": "OpenAI", "google": "Google", "anthropic": "Anthropic", "xai": "xAI", "meta": "Meta", "alibaba": "Alibaba", "deepseek": "DeepSeek", "mistral": "Mistral", "bytedance": "ByteDance",
         "microsoft": "Microsoft", "microsoft-ai": "Microsoft", "amazon": "Amazon", "moonshot": "Moonshot AI", "zai": "Z.ai", "z.ai": "Z.ai", "tencent": "Tencent", "baidu": "Baidu", "nvidia": "NVIDIA", "minimax": "MiniMax", "kuaishou": "Kuaishou", "kling": "Kling"}


def board(config):
    """The current top five for one skill: [{name, maker, score, low, high}], and the date of the snapshot."""
    url = "https://datasets-server.huggingface.co/rows?" + urlencode(dict(dataset=DATA, config=config, split="latest", offset=0, length=100))
    _, body = sources.fetch_again(url)
    rows = [x["row"] for x in json.loads(body)["rows"] if x["row"].get("category") == "overall" and x["row"].get("rank")]
    out, seen = [], set()
    for r in sorted(rows, key=lambda r: r["rank"]):
        name = re.sub(r"\s*\((?:max|x?high|medium|low|minimal|thinking|auto)[^)]*\)$", "", r["model_name"], flags=re.I).strip()
        k = "rating" if r.get("rating") is not None else "index_score"
        low, high = (r.get("rating_lower"), r.get("rating_upper")) if k == "rating" else (r.get("index_score_ci_lower"), r.get("index_score_ci_upper"))
        if name in seen or r.get(k) is None:              # one line per model, at its best setting
            continue
        seen.add(name)
        org = str(r.get("organization") or "").lower()
        out.append(dict(name=name, maker=MAKER.get(org, org.title()), score=round(r[k]), low=low or r[k], high=high or r[k]))
        if len(out) == 5:
            break
    if len(out) < 3:
        raise ValueError("No ranking for " + config)
    return out, rows[0]["leaderboard_publish_date"]


def rankings(now=None, max_age=45):
    """Every skill with a recent snapshot: {config: (label, phrase, rows, date)}."""
    out = {}
    for config, label, phrase in SKILLS:
        try:
            rows, day = board(config)
            if (now or time.time()) - time.mktime(time.strptime(day, "%Y-%m-%d")) < max_age * 86400:
                out[config] = (label, phrase, rows, day)
        except Exception as exc:
            print("Ranking skipped:", config, type(exc).__name__, str(exc)[:90])
    return out


def day_name(day):
    t = time.strptime(day, "%Y-%m-%d")
    return f"{t.tm_mday} {time.strftime('%b %Y', t)}"


def ranking_story(found, sid, voice):
    """A finished story from the data. Each line rests on one row of numbers, which is also what the screen shows."""
    if len(found) < 3:
        raise ValueError("Too few current rankings")
    keep = [k for k, *_ in SKILLS if k in found][:5]
    lines, beats = [], []
    for k in keep:
        label, phrase, rows, day = found[k]
        line = f"{label}, Arena snapshot of {day_name(day)}: " + "; ".join(f"{i + 1}. {r['name']} by {r['maker']}, {r['score']}" for i, r in enumerate(rows[:3])) + "."
        a, b = rows[0], rows[1]
        close = a["low"] <= b["high"]             # the uncertainty ranges overlap: say so, do not crown a winner
        text = f"{phrase}, {a['name']} by {a['maker']} leads" + (f", but {b['name']} is almost level." if close else f", ahead of {b['name']}.")
        lines.append(line)
        beats.append(dict(text=text, evidence=dict(source=0, quote=line), board=k))
    method = "Historical snapshots of the Arena leaderboard."
    beats.append(dict(text="These rankings change often, so test two models on your own task.", evidence=dict(source=0, quote=method)))
    newest = max(found[k][3] for k in keep)
    hook = "Which AI model leads right now?"
    source = dict(publisher="Arena", title="Arena Leaderboard Dataset (CC BY 4.0)", url=PAGE, date=day_name(newest), outlet=False)
    story = dict(id=sid, domain="AI", title="Which AI model is best at what", lang="en", voice=voice, speed=1.0, hook=hook, hook_lines=["Which AI model", "leads right now?"],
                 beats=[dict(text=hook, evidence=beats[0]["evidence"])] + beats, sources=[source], template="ranking", topics=["ranking", "race", "models"], preprint=False,
                 boards={k: dict(label=found[k][0], date=day_name(found[k][3]), rows=found[k][2]) for k in keep}, posts=[])
    return story, ["\n".join(lines + [method])]


def ranking_due(feed, found, now=None):
    """Once a week, or two days after the last one when a new model has taken the lead in some skill."""
    last = feed.get("ranking") or {}
    gone = (now or time.time()) - last.get("at", 0)
    leaders = {k: v[2][0]["name"] for k, v in found.items()}
    changed = any(last.get("leaders", {}).get(k, n) != n for k, n in leaders.items())
    return gone > 6.5 * 86400 or changed and gone > 2 * 86400


def draw_board(b, path):
    """A ranking table as a picture: five models with their makers, scores and bars."""
    from PIL import Image, ImageDraw
    from . import render as R
    w, row = 850, 104
    im = Image.new("RGB", (w, 118 + row * len(b["rows"]) + 14), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f, _ = R.fit_copy(b["label"], "cap", "en", 640, 1, 50)
    d.text((34, 58), b["label"], font=f, anchor="lm", fill=(18, 19, 26))
    d.text((w - 34, 60), "score", font=R.font("text", 28), anchor="rm", fill=(96, 99, 112))
    low, high = min(r["score"] for r in b["rows"]) - 25, max(r["score"] for r in b["rows"])
    for i, r in enumerate(b["rows"]):
        y = 108 + i * row
        long = int((w - 68) * (.35 + .65 * (r["score"] - low) / max(1, high - low)))
        d.rounded_rectangle((34, y, 34 + long, y + row - 14), 14, fill=(214, 200, 255) if i == 0 else (236, 237, 243))
        d.text((62, y + 45), str(i + 1), font=R.font("cap", 40), anchor="lm", fill=(88, 52, 190) if i == 0 else (96, 99, 112))
        f, _ = R.fit_copy(r["name"], "cap", "en", 520, 1, 36)
        d.text((112, y + 30), r["name"], font=f, anchor="lm", fill=(18, 19, 26))
        d.text((112, y + 66), r["maker"], font=R.font("text", 26), anchor="lm", fill=(84, 87, 100))
        d.text((w - 50, y + 45), str(r["score"]), font=R.font("cap", 38), anchor="rm", fill=(18, 19, 26))
    im.save(path)
