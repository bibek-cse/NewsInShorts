"""Subject checks shared by discovery, article review, both feeds and release.

The app has two parts. Global News is the World section: world affairs, countries and sport. AI News is the AI
section (labs, press, research, model rankings and "How it works" explainers) plus Trending (new GitHub repos)."""
import re
from urllib.parse import urlsplit

AI = re.compile(
    r"\b(?:AI|artificial intelligence|machine learning|deep learning|reinforcement learning|"
    r"vision.language|computer vision|neural (?:networks?|nets?|models?)|(?:language|foundation|diffusion|generative|multimodal|reasoning) models?|"
    r"(?:LLM|VLM|MLLM|MoE|RAG|LoRA|GAN|CNN|ViT)s?|transformers?|agentic|fine.tuning|"
    r"image generation|text.to.(?:image|video)|generative AI|deepfakes?|chatbots?|"
    r"ChatGPT|GPT(?:[-‑ ]?\w+)?|Claude|Gemini|Llama\d*|Qwen\d*|DeepSeek|Mistral|Sora|"
    r"AlphaFold\w*|AlphaGenome|Gemma\d*|Codex|DALL.E|Lyria|NVIDIA Nemotron|OpenAI Voyager|"
    r"humanoids?|semiconductors?|chipmak\w+|TSMC|ASML|Nvidia|HBM|robotaxis?|(?:advanced|memory|logic) chips?|chip (?:plant|factory|exports?|curbs?|design)|data cent(?:er|re)s?)\b", re.I)
SKIP = re.compile(
    r"\b(?:careers?|hiring|appoints?|appointed|board of directors|fundraising|financial results|"
    r"obituary|steps? down|vacanc\w*|meet the team|annual report|scholarships?|fellowships?|"
    r"terms of use|privacy policy|newsletter|webinar|call for papers|job openings?|sponsorship)\b", re.I)
FIELDS = {
    "medicine": r"medic\w+|health(?:care)?|health care|clinical\w*|hospital\w*|patients?|diseases?|diagnos(?:is|tic|es|tics)|drug discovery|radiolog\w+|cancers?|tumou?rs?|patholog\w+|mri|fmri|x.ray|ct scans?|ultrasound|retina\w*|ophthalm\w+|therapy|therapies",
    "science": r"scientists?|scientific|physics|physicists?|astrophys\w*|quantum|cosmolog\w*|galax\w+|universe|mathemat\w+|biology|biolog\w*|molecul\w+|chemistr\w*|material science|proteins?|genom\w*|climate|weather|astronom\w+|fusion energy|theorems?",
    "models": r"models?|chatgpt|claude|gemini|gpt\w*|qwen\w*|llama\w*|deepseek|mistral|llms?|vlms?|foundation model|gemma\w*|sora",
    "technology": r"robot\w*|hardware|chips?|inference|accelerators?|coding|agents?|agentic|developers?|software|api|on.device|devices?|interfaces?|tools?|compilers?|processors?|gpu\w*",
}
FIELDS = {k: re.compile(r"\b(?:" + v + r")\b", re.I) for k, v in FIELDS.items()}

SECTIONS = ("AI", "World", "Trending")
LABEL = {"AI": "AI News", "World": "Global News", "Trending": "Trending on GitHub"}
SPORT = re.compile(r"\b(?:football|soccer|premier league|champions league|la liga|fifa|uefa|cricket|test match|odis?|t20s?|ipl|bcci|icc|ashes|wickets?|tennis|grand slam|wimbledon|"
                   r"(?:australian|french|us) open|atp|wta|olympics?|paralympics?|asian games|commonwealth games|chess|grandmaster|fide|candidates tournament|gukesh|carlsen|"
                   r"formula (?:1|one)|f1|grand prix|motogp|nba|nfl|mlb|nhl|basketball|baseball|hockey|badminton|athletics|marathon|swimming|cycling|tour de france|rugby|golf|"
                   r"boxing|wrestling|kabaddi|world cup|world champion\w*|championships?|semi-?finals?|quarter-?finals?)\b", re.I)
YOUTH = re.compile(r"\b(?:juniors?|youth|schools?|schoolboys?|schoolgirls?|cadets?|under-?\s?\d\d|u-?1\d)\b", re.I)      # children's competitions stay out
# The countries the channel follows, by the names headlines use. They become filters in the app.
COUNTRY = {"usa": r"U\.S\.|US|USA|United States|America\w*|Washington|White House|Trump|Pentagon", "japan": r"Japan\w*|Tokyo", "russia": r"Russia\w*|Moscow|Kremlin|Putin",
           "india": r"India\w*|New Delhi|Modi", "uk": r"UK|U\.K\.|Britain|British|United Kingdom|London", "france": r"France|French|Paris|Macron",
           "china": r"China|Chinese|Beijing", "taiwan": r"Taiwan\w*|Taipei|TSMC", "singapore": r"Singapore\w*", "korea": r"South Korea\w*|Seoul|Samsung|SK Hynix"}
COUNTRY = {k: re.compile(r"(?<![\w.])(?:" + v + r")(?![\w])") for k, v in COUNTRY.items()}
RACE = re.compile(r"\b(?:leaderboard|benchmarks?|outperform\w*|beats?|rivals?|race|compet\w+|overtak\w*|surpass\w*|versus|vs|state.of.the.art|flagship|new model|releases?|launch\w*|unveil\w*)\b", re.I)
CHIPS = re.compile(r"\b(?:chips?|semiconductors?|chipmak\w+|TSMC|ASML|Nvidia|HBM|GPUs?|wafers?|foundry|data cent(?:er|re)s?)\b", re.I)
# Soft news and entertainment never make a World Affairs short.
SOFT = re.compile(r"\b(?:celebrit\w+|recipes?|horoscope|fashion|"
                  r"box office|film review|album|concert|royal wedding|lottery|quiz|puzzle|crossword|in pictures|photos of the week|live:|transfer (?:news|gossip|rumou?rs?)|gossip|predictions?|"
                  r"how to watch|tv channel|live stream|fantasy|betting|odds|best photos|power rankings?|player ratings|watch:|podcast)\b|\blive\b.*(?:score|updates|blog)", re.I)
WORLD = {
    "diplomacy": r"summit|talks|treaty|accord|diplomat\w*|foreign minist\w+|ambassador\w*|bilateral|united nations|security council|general assembly|g7|g20|brics|nato|asean|european union|eu",
    "conflict": r"(?<!trade )war|ceasefire|(?<!trade )truce|troops|military|missile\w*|drone strikes?|airstrikes?|invasion|peace (?:talks|deal|plan)|hostages?|sanctions?",
    "climate": r"climate|emissions?|cop\d+|heatwave|floods?|drought|wildfires?|cyclone|hurricane|typhoon|earthquake|glacier",
    "health": r"who|pandemic|outbreak|vaccin\w+|cholera|measles|malaria|mpox|ebola|health emergency",
    "economy": r"trade|tariffs?|economy|economic|inflation|imf|world bank|gdp|exports?|imports?|debt",
    "people": r"refugees?|migrants?|humanitarian|famine|aid|displaced|elections?|vote|parliament|president|prime minister",
    "space": r"nasa|isro|spacex|spacecraft|space (?:station|agency|telescope|mission)|astronauts?|asteroids?|comets?|eclipse|lunar|(?:the|to|on) moon|mars|rocket launch|satellites?|telescope|galax(?:y|ies)|exoplanets?",
    "discovery": r"scientists?|researchers|archaeolog\w+|fossils?|dinosaurs?|ancient|new species|species|breakthrough|physicists?|nobel",
    "business": r"companies|merger|takeover|stock market|stocks|airlines?|automakers?|carmakers?|factory|factories|layoffs?|startups?|chipmakers?|retailers?",
    "culture": r"unesco|heritage|museum|festival|temple|pyramids?|artefacts?|artifacts?|world record|wildlife|tigers?|elephants?|whales?|pandas?|tourism|tourists?",
}
WORLD = {k: re.compile(r"\b(?:" + v + r")\b", re.I) for k, v in WORLD.items()}
AGENT = re.compile(r"\b(?:agents?|agentic|autonomous|multi.agent|mcp|tool.use|browser.use|computer.use|assistant|copilot|swarm|workflow)\b", re.I)
DEV = re.compile(r"\b(?:framework|library|sdk|cli|toolkit|open.source|self.hosted|inference|fine.tun\w+|rag|vector|embedding|benchmark|"
                 r"python|typescript|rust|go(?:lang)?|plugin|extension|api|server|compiler|database|terminal|editor|ide)\b", re.I)


def canonical(url):
    u = urlsplit(url)
    path = u.path.rstrip("/")
    if u.hostname == "arxiv.org":
        path = re.sub(r"v\d+$", "", path)
    return (u.hostname or "") + path


def relevant(title, summary="", domain="AI"):
    """Require a signal for the section in the title or lead. A publisher alone is insufficient for AI."""
    if not title or SKIP.search(title):
        return False
    lead = (summary or "")[:400]
    if domain == "World":
        if YOUTH.search(title) and SPORT.search(title + " " + lead):
            return False
        return not SOFT.search(title) and bool(SPORT.search(title) or SPORT.search(lead) or any(p.search(title) or p.search(lead) for p in WORLD.values()))
    if domain == "Trending":
        return bool(AI.search(title + " " + lead) or AGENT.search(title + " " + lead) or DEV.search(title + " " + lead))
    return bool(AI.search(title) or AI.search(lead))


def sport(title, summary=""):
    """A sports story: the headline says so, or the lead does and the headline is not about politics."""
    return bool(SPORT.search(title) or SPORT.search((summary or "")[:300]) and not any(p.search(title) for p in WORLD.values()))


def countries(title, lead="", most=2):
    """The followed countries a headline names; those of the lead only when the headline names none."""
    found = [k for k, p in COUNTRY.items() if p.search(title)] or [k for k, p in COUNTRY.items() if p.search(lead)]
    return found[:most]


def topics(title, summary="", url="", domain="AI"):
    lead = title + " " + (summary or "")[:480]
    if domain == "World":
        if sport(title, summary):
            return ["world", "sports"] + countries(title)
        hits = sorted(WORLD, key=lambda k: -(3 * bool(WORLD[k].search(title)) + len(WORLD[k].findall(lead))))
        return ["world"] + [k for k in hits[:2] if WORLD[k].search(lead)] + countries(title, lead)
    if domain == "Trending":
        return ["trending"] + (["agents"] if AGENT.search(lead) else []) + (["models"] if FIELDS["models"].search(lead) else []) + ["repos"]
    out = []
    for key, pat in FIELDS.items():
        # "A small device like a health tracker" is an example, not a medical study.
        if pat.search(title) or len(pat.findall(lead)) >= (2 if key in {"medicine","science"} else 1):
            out.append(key)
    host = urlsplit(url).hostname
    if host != "arxiv.org":
        out += [k for k, p in (("chips", CHIPS), ("race", RACE)) if p.search(title)]
        if where := countries(title):
            out += ["around", *where]                      # AI around the world: which country works on what
    if host == "arxiv.org":
        out.append("papers")
    if host in {"arxiv.org", "research.google", "news.mit.edu"} or re.search(r"\b(study|research\w*|benchmarks?|papers?|preprints?|evaluat\w+)\b", lead, re.I):
        out.append("research")
    return out or ["technology"]


def allowed(item):
    """Fail closed on archived categories, stale queues and unknown publishers."""
    domain = item.get("domain")
    if domain not in SECTIONS or item.get("group") not in (None, domain) + (("Tech",) if domain == "AI" else ()) or item.get("paid") or item.get("outlet"):
        return False
    from .sources import owners
    refs = item.get("sources") or [item]
    lesson = (item.get("topics") or [""])[0] in ("learn", "ranking")      # a hand-picked subject from config/learn.yaml, or the open model ranking
    for ref in refs:
        mine = [s for s in owners(ref.get("url") or "") if s["name"] == ref.get("publisher") and s["domain"] == domain]
        if not mine or ref.get("outlet") or not lesson and all(s.get("learn") for s in mine):
            return False
    if lesson:
        return domain == "AI"
    if domain != "Trending" and len({r.get("publisher") for r in refs}) > 1:      # several outlets agree that it is news
        return not SOFT.search(refs[0].get("title") or "") and not SKIP.search(refs[0].get("title") or "")
    title = refs[0].get("title") or item.get("title") or ""
    lead = " ".join(filter(None, [item.get("hook", ""), item.get("summary", ""), item.get("text", "")] +
                    [x.get("t", "") for x in item.get("lines", [])[:3]]))
    return relevant(title, lead, domain)
