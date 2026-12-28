"""Scouting for a person to review: python tools/scout.py music|video|photo|probe. Writes contact sheets and lists to public/."""
import json, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
import cv2, httpx, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from newsinshorts import broll
out = Path("public"); out.mkdir(exist_ok=True)
MUSIC = """Dark Fog|Volatile Reaction|Echoes of Time v2|Lightless Dawn|The Hive|Darkling|Cyborg Ninja|Crypto|Decision|Static Motion|Unseen Horrors|Hitman|Crossing the Chasm|Black Vortex|In the Hall of the Mountain King|Five Armies|Prelude and Action|Clash Defiant|Heroic Age|Impact Prelude|Impact Moderato|Strength of the Titans|Movement Proposition|All This|Motivator|Harmful or Fatal|Firebrand|Raving Energy|Neolith|Rocket|Dance of the Sugar Plum Fairy|Investigations|Sneaky Snitch|Monkeys Spinning Monkeys|Scheming Weasel faster|Fluffing a Duck|Cipher|Deep Haze|Wallpaper|Pamgaea|Voxel Revolution|Ether Vox|Digital Lemonade|Mesmerize|Dreamy Flashback|Floating Cities|Marty Gots a Plan|Gymnopedie No 1|Heartbreaking|Long Note Two|Relent|Despair and Triumph|Sad Trio|Ouroboros|Phantom from Space|Inspired|Mining by Moonlight|The Builder|Oppressive Gloom|Night of Chaos""".split("|")
VIDEO = """chess|cricket|soccer goal|football match|tennis|basketball game|athletics sprint|swimming race|formula 1|motorsport race|marathon|stadium|hockey|boxing|table tennis|skiing race
industrial robot|robot arm|humanoid robot|robot|semiconductor|wafer|cleanroom|data center|3D printer|drone|self-driving car|animation|hard disk|quantum computer|circuit board|smartphone|virtual reality|microscope
jet engine|electric motor|wind turbine|washing machine|elevator|clockwork|steam engine|gears|container crane|excavator|CNC machine|printing press|maglev|Shinkansen|loom|satellite|rocket launch|earth from space|factory|hydroelectric dam|nuclear power plant
Tokyo|Shibuya|Taipei|Singapore|New York City|Washington DC|Moscow|London|Paris|Mumbai|Delhi|Beijing|Seoul|Dubai|Berlin|Hong Kong|Kolkata|Tehran|Jerusalem|Kyiv
container ship|aircraft carrier|fighter jet|helicopter|tank military|flood|ocean waves|snowfall|airport|train|traffic timelapse|crowd street|money counting|refinery|solar panels|power lines|newspaper|parliament|voting|hospital|laboratory|vaccine|typing keyboard|server|ship port|wildfire|lightning storm|clouds timelapse|city night timelapse|fireworks|protest""".replace("\n", "|").split("|")
PHOTO = """chess|chess pieces|cricket stadium|cricket ground|football stadium|soccer ball|formula one car|racing circuit|trophy cup|badminton|field hockey|boxing ring|olympic stadium|marathon
silicon wafer|semiconductor|cleanroom|industrial robot|robot arm|humanoid robot|animation|drawing tablet|autonomous vehicle|drone|smartphone|virtual reality|supercomputer|quantum computer|hard disk|solar cell|telescope|MRI scanner|refrigerator|washing machine|locomotive|wind turbine|clockwork|gears|3D printer|satellite|brain|GPU
Shibuya|Akihabara|Tokyo Tower|Singapore skyline|Marina Bay|Hsinchu|Mount Fuji|Osaka|Red Square|Times Square|Big Ben|Gateway of India|Bangalore|Kremlin|New York skyline|Shanghai|Shenzhen""".replace("\n", "|").split("|")


# python tools/scout.py sport: grounds, courts and equipment for the sport reels (newsinshorts/sport.py).
SPORT_PHOTO = """football pitch grass|soccer ball grass|football goal net|football stadium floodlights|corner flag football|football stadium seats
rugby ball|rugby stadium|rugby posts|rugby pitch|cricket bat ball|cricket stumps|cricket stadium floodlights|cricket pitch|tennis racket ball|clay tennis court|tennis stadium|grass tennis court
badminton shuttlecock|badminton court|table tennis table|table tennis racket|basketball court indoor|basketball hoop|basketball arena|field hockey stick|field hockey pitch|ice hockey rink|ice hockey puck
running track lanes|athletics stadium track|starting blocks athletics|hurdles track|long jump pit|velodrome|road cycling race|racing bicycle|olympic swimming pool|swimming pool lanes|golf ball|golf green flag
boxing ring|boxing gloves|wrestling mat|kabaddi|volleyball net|volleyball court|beach volleyball court|formula one car|race track asphalt|motor racing circuit|starting grid racing|motorcycle racing
baseball stadium|baseball glove|american football ball|american football stadium|dartboard|darts|snooker table|billiard balls|gymnastics hall|ski slope|ski jumping hill|barbell weights|archery target|horse racing track
trophy cup|medals sport|stadium lights night|empty stadium seats|olympic rings""".replace("\n", "|").split("|")
SPORT_VIDEO = """football stadium|soccer match|soccer training|rugby match|cricket stadium|cricket match|tennis match|badminton|table tennis match|basketball|field hockey|ice hockey game|athletics race|hurdles race|cycling race|velodrome|swimming competition|golf
boxing match|wrestling match|kabaddi|volleyball match|formula one|motor racing|karting race|motorcycle race|baseball game|american football game|darts|snooker|gymnastics|ski race|ski jumping|weightlifting|archery|horse race|stadium crowd|chess game""".replace("\n", "|").split("|")


def sport():
    global PHOTO, VIDEO
    PHOTO, VIDEO = SPORT_PHOTO, SPORT_VIDEO
    photo(); video()


def music():
    rows = {}
    def one(t):
        raw = out / "m.mp3"; raw = out / (t.replace(" ", "_") + ".mp3")
        try:
            r = httpx.get("https://incompetech.com/music/royalty-free/mp3-royaltyfree/" + quote(t) + ".mp3", timeout=90, follow_redirects=True, headers=broll.UA)
            if r.status_code != 200 or len(r.content) < 200000: rows[t] = r.status_code; return
            raw.write_bytes(r.content)
            pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(raw), "-ac", "1", "-ar", "11025", "-f", "f32le", "-"], capture_output=True).stdout
            x = np.frombuffer(pcm, np.float32); sec = len(x) // 11025
            e = np.sqrt((x[:sec * 11025].reshape(sec, -1) ** 2).mean(1) + 1e-12); db = 20 * np.log10(e)
            on = np.maximum(0, np.diff(np.log(np.abs(np.lib.stride_tricks.sliding_window_view(x[:11025 * min(sec, 150)], 512)[::256]).mean(1) + 1e-6)))
            ac = np.correlate(on - on.mean(), on - on.mean(), "full")[len(on) - 1:]; fps = 11025 / 256; lo, hi = int(fps * 60 / 180), int(fps * 60 / 55)
            bpm = 60 * fps / (lo + int(np.argmax(ac[lo:hi])))
            f = np.abs(np.fft.rfft(x[:2 ** 21] if len(x) > 2 ** 21 else x)) ** 2; fr = np.fft.rfftfreq(min(len(x), 2 ** 21), 1 / 11025)
            # the liveliest 78 seconds that start with a clear entry
            n = min(78, sec); best = max(range(0, max(1, sec - n)), key=lambda i: db[i:i + n].mean() + 1.2 * (db[i] - (db[i - 1] if i else -60)) * (i == 0 or db[i] - db[i - 1] > 2) * .1)
            rows[t] = dict(sec=sec, bpm=round(bpm), start=best, level=[round(v) for v in db[::4]], bass=round(float(f[fr < 150].sum() / f.sum()), 2), high=round(float(f[fr > 2000].sum() / f.sum()), 3))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(best), "-t", str(n), "-i", str(raw), "-ac", "2", "-ar", "48000", "-c:a", "libopus", "-b:a", "96k", str(raw.with_suffix(".ogg"))])
        except Exception as exc:
            rows[t] = repr(exc)[:120]
        finally:
            raw.unlink(missing_ok=True)
    with ThreadPoolExecutor(3) as p: list(p.map(one, MUSIC))
    json.dump(rows, open(out / "music.json", "w"), indent=0)


def tries(term, kind, extra):
    for wait in (0, 8, 25, 60):
        time.sleep(wait)
        try: return broll.commons(term, kind, extra, strict=False)
        except Exception as exc: print("retry", term, repr(exc)[:90])
    return []


def patient(c, url):
    """One picture, politely: the file host refuses quick visitors, and an empty row then looks like "nothing found"."""
    for wait in (1.2, 10, 30, 75):
        time.sleep(wait)
        r = c.get(url)
        if r.status_code not in (429, 500, 502, 503, 504): break
        print("busy", r.status_code, r.headers.get("retry-after"), flush=True)
    r.raise_for_status()
    return cv2.imdecode(np.frombuffer(r.content, np.uint8), 1)


def grid(found, rows, prefix, per=8):
    for n in range(0, len(rows), per):
        cv2.imwrite(str(out / f"{prefix}{n // per:02}.jpg"), np.vstack(rows[n:n + per]), [1, 80])
    json.dump(found, open(out / f"{prefix}.json", "w"), ensure_ascii=False, indent=0)


def label(term, h=240, w=130):
    im = np.zeros((h, w, 3), np.uint8)
    for k, t in enumerate(term.split()): cv2.putText(im, t, (3, 40 + 30 * k), 0, .55, (255, 255, 255), 1)
    return im


def video():
    """Posters only. The chosen files are downloaded and cut later, one at a time."""
    c = httpx.Client(timeout=40, headers=broll.UA, follow_redirects=True)
    def one(term):
        cells, picks = [], []
        for i in tries(term, "video", "haslicense:unrestricted") + tries(term, "video", "haslicense:attribution"):
            if len(picks) >= 9: break
            if max(i.get("width", 0), i.get("height", 0)) < 1000: continue
            try: im = patient(c, i.get("thumburl") or "")
            except Exception as exc:
                print("poster", term, repr(exc)[:110]); continue
            if im is None: continue
            h, w = im.shape[:2]; k = 190 / max(w, h * 1.78); im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)[:110]
            cell = np.zeros((165, 194, 3), np.uint8); cell[:im.shape[0], :im.shape[1]] = im
            for k, t in enumerate((f"{len(picks)} {i['licence'][:11]} {i.get('width')}", i["title"][:30], i["title"][30:60])): cv2.putText(cell, t, (2, 124 + 16 * k), 0, .36, (255, 255, 255), 1)
            srcs = sorted([d for d in i.get("derivatives", []) if d.get("src") and "webm" in d.get("type", "")], key=lambda d: abs(max(d.get("width", 0), d.get("height", 0)) - 1920))
            cells.append(cell); picks.append(dict(title=i["title"], page=i["page"], who=i["who"], licence=i["licence"], w=i.get("width"), h=i.get("height"), size=i.get("size"), src=(srcs or [dict(src=i["url"])])[0]["src"]))
        print(term, len(picks), flush=True)
        return term, picks, np.hstack([label(term, 165)] + cells + [np.zeros((165, 194, 3), np.uint8)] * (9 - len(cells)))
    done = [one(t) for t in VIDEO]
    grid({t: x for t, x, _ in done}, [r for *_, r in done], "v", 9)


def photo():
    c = httpx.Client(timeout=40, headers=broll.UA, follow_redirects=True)
    def one(term):
        cells, picks, seen = [], [], set()
        for extra in ("Unsplash haslicense:unrestricted", "haslicense:attribution", "haslicense:unrestricted"):
            for i in tries(term, "bitmap", extra)[:7]:
                if len(picks) >= 10 or i["page"] in seen or i.get("mime") != "image/jpeg" or min(i.get("width", 0), i.get("height", 0)) < 1080: continue
                seen.add(i["page"])
                try:
                    im = cv2.resize(broll.portrait(patient(c, i.get("thumburl") or i["url"])), (150, 267), interpolation=cv2.INTER_AREA)
                except Exception as exc:
                    print("picture", term, repr(exc)[:110]); continue
                cv2.putText(im, str(len(picks)), (5, 30), 0, 1, (0, 0, 0), 6); cv2.putText(im, str(len(picks)), (5, 30), 0, 1, (0, 255, 255), 2)
                cells.append(im); picks.append(dict(title=i["title"], page=i["page"], who=i["who"], licence=i["licence"]))
        print(term, len(picks), "of", len(seen), flush=True)
        return term, picks, np.hstack([label(term, 267)] + cells + [np.zeros((267, 150, 3), np.uint8)] * (10 - len(cells)))
    done = [one(t) for t in PHOTO]
    grid({t: x for t, x, _ in done}, [r for *_, r in done], "p")


FEEDS = """https://www.japantimes.co.jp/feed/ https://english.kyodonews.net/rss/all.xml https://www3.nhk.or.jp/nhkworld/en/news/list.rss https://www.themoscowtimes.com/rss/news https://indianexpress.com/section/world/feed/ https://indianexpress.com/section/sports/feed/ https://news.un.org/feed/subscribe/en/news/all/rss.xml https://abcnews.go.com/abcnews/internationalheadlines https://www.straitstimes.com/news/world/rss.xml https://www.straitstimes.com/news/tech/rss.xml https://www.hindustantimes.com/feeds/rss/world-news/rssfeed.xml https://www.independent.co.uk/news/world/rss https://www.rfi.fr/en/rss https://timesofindia.indiatimes.com/rssfeeds/296589292.cms
https://feeds.bbci.co.uk/sport/rss.xml https://www.skysports.com/rss/12040 https://www.espn.com/espn/rss/news https://www.espncricinfo.com/rss/content/story/feeds/0.xml https://www.thehindu.com/sport/feeder/default.rss https://feeds.feedburner.com/ndtvsports-latest https://www.theguardian.com/uk/sport/rss https://www.chess.com/rss/news https://en.chessbase.com/feed https://www.fide.com/feed/ https://www.france24.com/en/sport/rss https://timesofindia.indiatimes.com/rssfeeds/4719148.cms https://www.cbssports.com/rss/headlines/ https://rss.dw.com/rdf/rss-en-sports
https://techcrunch.com/category/artificial-intelligence/feed/ https://www.theverge.com/rss/ai-artificial-intelligence/index.xml https://arstechnica.com/ai/feed/ https://spectrum.ieee.org/feeds/topic/artificial-intelligence.rss https://www.technologyreview.com/topic/artificial-intelligence/feed https://feeds.bbci.co.uk/news/technology/rss.xml https://www.theguardian.com/technology/artificialintelligenceai/rss https://www.wired.com/feed/tag/ai/latest/rss https://www.theregister.com/software/ai_ml/headlines.atom https://www.scmp.com/rss/36/feed https://asia.nikkei.com/rss/feed/nar https://www.taipeitimes.com/xml/index.rss https://focustaiwan.tw/rss https://analyticsindiamag.com/feed/ https://www.euronews.com/rss?level=vertical&name=next https://www.cnbc.com/id/19854910/device/rss/rss.html https://www.koreaherald.com/rss/newsAll https://blogs.nvidia.com/feed/ https://blogs.microsoft.com/ai/feed/ https://blog.google/technology/ai/rss/ https://machinelearning.apple.com/rss.xml https://aws.amazon.com/blogs/machine-learning/feed/ https://www.digitimes.com/rss/daily.xml https://the-decoder.com/feed/ https://news.samsung.com/global/feed https://rss.dw.com/rdf/rss-en-science""".split()
WIKI = """Transformer_(deep_learning) Large_language_model Graphics_processing_unit Neural_processing_unit Semiconductor_device_fabrication Photolithography Extreme_ultraviolet_lithography TSMC Diffusion_model Neural_network_(machine_learning) Prompt_engineering Retrieval-augmented_generation AI_agent Hallucination_(artificial_intelligence) Reinforcement_learning_from_human_feedback Deepfake Digital_watermarking Computer_vision Speech_synthesis Self-driving_car Industrial_robot Humanoid_robot Computer Central_processing_unit Random-access_memory Solid-state_drive Internet Submarine_communications_cable Fiber-optic_cable Search_engine Public-key_cryptography QR_code Global_Positioning_System 5G Data_center Quantum_computing Jet_engine Electric_motor Wind_turbine Nuclear_reactor Refrigerator Washing_machine Elevator 3D_printing Magnetic_resonance_imaging Maglev Rocket_engine Solar_cell Lithium-ion_battery Microwave_oven Touchscreen Chess_engine Hawk-Eye Video_assistant_referee Artificial_intelligence_industry_in_China Artificial_intelligence_in_India Regulation_of_artificial_intelligence Computer_animation Anime Semiconductor_industry_in_Taiwan""".split()
DOCS = """https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview https://help.openai.com/en/articles/6654000-best-practices-for-prompt-engineering-with-the-openai-api https://platform.openai.com/docs/guides/prompt-engineering https://ai.google.dev/gemini-api/docs/prompting-strategies https://support.google.com/gemini/answer/15235603 https://www.asml.com/en/technology/all-about-microchips/how-microchips-are-made https://www.nvidia.com/en-us/glossary/large-language-models/ https://www.ibm.com/think/topics/large-language-models https://www.ibm.com/think/topics/machine-learning https://www.nist.gov/semiconductors https://www.energy.gov/eere/wind/how-do-wind-turbines-work https://www.energy.gov/ne/articles/nuclear-101-how-does-nuclear-reactor-work https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/how-does-a-jet-engine-work/ https://www.gps.gov/systems/gps/ https://lmarena.ai/leaderboard https://arena.ai/leaderboard https://epoch.ai/benchmarks""".split()


def probe():
    import feedparser, trafilatura
    c = httpx.Client(timeout=30, headers={"User-Agent": "Mozilla/5.0 (compatible; NewsInShortsBot/1.0; news summaries with attribution)"}, follow_redirects=True)
    res = {}
    def page(u):
        try:
            r = c.get(u); t = trafilatura.extract(r.content, include_comments=False, include_tables=False) or ""; m = trafilatura.extract_metadata(r.content)
            return dict(status=r.status_code, url=str(r.url), words=len(t.split()), date=m and m.date, title=(m and m.title or "")[:90], start=t[:160])
        except Exception as exc: return repr(exc)[:120]
    def feed(u):
        try:
            r = c.get(u); d = feedparser.parse(r.content); e = d.entries
            res[u] = dict(status=r.status_code, n=len(e), dated=sum(bool(x.get("published_parsed") or x.get("updated_parsed")) for x in e), titles=[x.get("title", "")[:90] for x in e[:5]], page=page(e[0].link) if e else None)
        except Exception as exc: res[u] = repr(exc)[:120]
    with ThreadPoolExecutor(8) as p: list(p.map(feed, FEEDS))
    pages = {u: page(u) for u in ["https://en.wikipedia.org/wiki/" + w for w in WIKI] + DOCS}
    arena = {}
    for u in ("https://datasets-server.huggingface.co/splits?dataset=lmarena-ai%2Fleaderboard-dataset", "https://huggingface.co/api/datasets/lmarena-ai/leaderboard-dataset"):
        try: arena[u] = c.get(u).json()
        except Exception as exc: arena[u] = repr(exc)[:200]
    for s in arena.get("https://datasets-server.huggingface.co/splits?dataset=lmarena-ai%2Fleaderboard-dataset", {}).get("splits", [])[:40]:
        u = f"https://datasets-server.huggingface.co/rows?dataset=lmarena-ai%2Fleaderboard-dataset&config={s['config']}&split={s['split']}&offset=0&length=6"
        try: arena[f"{s['config']}/{s['split']}"] = [x["row"] for x in c.get(u).json().get("rows", [])]
        except Exception as exc: arena[u] = repr(exc)[:200]
    try: arena["card"] = c.get("https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset/raw/main/README.md").text[:7000]
    except Exception as exc: arena["card"] = repr(exc)
    json.dump(dict(feeds=res, pages=pages, arena=arena), open(out / "probe.json", "w"), ensure_ascii=False, indent=1)


def clips():
    """Cut the clips listed in tools/clips.json: the clearest six and a half seconds, upright, without sound."""
    rows, broll.SHOT = [], 6.5
    for c in json.load(open(Path(__file__).parent / "clips.json")):
        raw = Path("download" + (Path(c["src"].split("?")[0]).suffix or ".webm"))
        try:
            for wait in (2, 20, 60, 120):
                time.sleep(wait)
                with httpx.stream("GET", c["src"], headers=broll.UA, timeout=120, follow_redirects=True) as r:
                    if r.status_code == 429: continue
                    r.raise_for_status(); n = 0
                    with open(raw, "wb") as f:
                        for part in r.iter_bytes(1 << 18):
                            f.write(part); n += len(part)
                            if n > 260_000_000: break
                break
            at = (broll.best_parts(raw, 6.5, 1) or [0.5])[0]
            dst = out / (c["id"] + ".mp4")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{at:.2f}", "-i", str(raw), "-t", "6.5", "-an", "-sn", "-vf", "fps=30,scale=810:1440:force_original_aspect_ratio=increase:flags=lanczos,crop=810:1440,setsar=1",
                            "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dst)], check=True, timeout=400)
            cap, shots = cv2.VideoCapture(str(dst)), []
            for q in (.3, 3, 6): cap.set(0, q * 1000); ok, im = cap.read(); shots.append(cv2.resize(im, (110, 196)) if ok else np.zeros((196, 110, 3), np.uint8))
            cell = np.vstack([np.hstack(shots), np.zeros((26, 330, 3), np.uint8)]); cv2.putText(cell, c["id"], (3, 213), 0, .5, (255, 255, 255), 1); rows.append(cell); print("ok", c["id"], round(at, 1), flush=True)
        except Exception as exc: print("failed", c["id"], repr(exc)[:140], flush=True)
        finally: raw.unlink(missing_ok=True)
    while len(rows) % 5: rows.append(np.zeros((222, 330, 3), np.uint8))
    cv2.imwrite(str(out / "sheet.jpg"), np.vstack([np.hstack(rows[i:i + 5]) for i in range(0, len(rows), 5)]), [1, 82])


globals()[sys.argv[1]]()
