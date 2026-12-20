"""Shop group: product shorts from the maker's own page, chosen by festival or season."""
import datetime as dt
from functools import lru_cache
from urllib.parse import urlsplit
import yaml
from . import ROOT


@lru_cache(1)
def products():
    f = ROOT / "config" / "products.yaml"
    return yaml.safe_load(f.read_text(encoding="utf-8")) or [] if f.exists() else []


def season(today=None):
    d = (today or dt.date.today()).strftime("%m-%d")
    for s in yaml.safe_load((ROOT / "config" / "seasons.yaml").read_text(encoding="utf-8")):
        a, b = str(s["from"]), str(s["to"])
        if (a <= d <= b) if a <= b else (d >= a or d <= b):
            return s
    return None


def maker_of(host):
    """Maker pages in products.yaml are approved sources for that product only."""
    for p in products():
        h = urlsplit(p["page"]).hostname
        if host == h:
            return dict(name=p["maker"], domain="Shop", hosts=[h], maker=True)
    return None


def prices(p, today=None):
    """Only prices a person or an affiliate feed saw within the last 2 days."""
    today, out = today or dt.date.today(), []
    for s in p.get("stores", []):
        seen = s.get("checked")
        seen = dt.date.fromisoformat(seen) if isinstance(seen, str) else seen
        ok = isinstance(s.get("price"), (int, float)) and s["price"] > 0 and seen and 0 <= (today - seen).days <= 2
        out.append(dict(name=s["name"], url=s["url"], **(dict(price=s["price"], checked=seen.isoformat()) if ok else {})))
    return out


def rupees(n):
    """Indian grouping: 1,24,999"""
    s = f"{n:.0f}"
    head, tail = s[:-3], s[-3:]
    while len(head) > 2:
        tail, head = head[-2:] + "," + tail, head[:-2]
    return "₹" + (head + "," + tail if head else tail)


def key(p, today=None):
    """One short per product per week, so a product can return with a fresh price."""
    y, w, _ = (today or dt.date.today()).isocalendar()
    return f"shop:{p['name']}:{y}-{w}"


def queue(seen, today=None):
    now = season(today)
    fit = [p for p in products() if now and now["id"] in p.get("season", [])] + [p for p in products() if "any" in p.get("season", [])]
    return [p for i, p in enumerate(fit) if fit.index(p) == i and key(p, today) not in seen]


def story(p, art, sid, voice, today=None):
    """Built by code, not by a language model: every claim is one you wrote with the maker's words beside it."""
    now, tags = season(today), prices(p, today)
    ev = lambda q: dict(source=0, quote=q)
    beats = [dict(text=p["hook"], text_hi=p.get("hook_hi"), evidence=ev(p["points"][0]["quote"]))]
    beats += [dict(text=x["text"], text_hi=x.get("text_hi"), evidence=ev(x["quote"]), big=x["big"], unit=x["unit"], unit_hi=x.get("unit_hi", "")) for x in p["points"]]
    live = [t for t in tags if t.get("price")]
    if live:
        day = dt.date.fromisoformat(live[0]["checked"])
        say = " and ".join(f"{rupees(t['price'])} on {t['name']}" for t in live)
        say_hi = " और ".join(f"{t['name']} पर {rupees(t['price'])}" for t in live)
        MON = "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split()
        text, hi = f"On {day.day} {day:%B} it was {say}. Prices change, so check before you buy.", f"{day.day} {MON[day.month - 1]} को इसकी कीमत थी {say_hi}। कीमत बदलती रहती है, खरीदने से पहले ज़रूर देखें।"
    else:
        text, hi = "Prices change every day, so tap below for today's price.", "कीमत रोज़ बदलती है, इसलिए आज की कीमत नीचे देखें।"
    beats.append(dict(text=text, text_hi=hi, evidence=ev(p["points"][-1]["quote"]), price=True))
    from .script import split_lines
    st = dict(id=sid, domain="Shop", title=p["name"], lang="en", voice=voice, speed=1.0, hook=p["hook"], hook_lines=split_lines(p["hook"]), beats=beats, template="shop", place=p["name"],
              stores=tags, paid=bool(p.get("paid")), season=now and dict(label=now["label"], hi=now["hi"]), sources=[dict(publisher=p["maker"], title=p["name"], url=art["url"], date="")])
    return st
