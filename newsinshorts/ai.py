"""Subject checks shared by discovery, article review, both feeds and release.

Three sections: AI (AI & Technology), World (World Affairs) and Trending (new GitHub repos and AI agents)."""
import re
from urllib.parse import urlsplit

AI = re.compile(
    r"\b(?:AI|artificial intelligence|machine learning|deep learning|reinforcement learning|"
    r"vision.language|computer vision|neural (?:networks?|nets?|models?)|(?:language|foundation|diffusion|generative|multimodal|reasoning) models?|"
    r"(?:LLM|VLM|MLLM|MoE|RAG|LoRA|GAN|CNN|ViT)s?|transformers?|agentic|fine.tuning|"
    r"image generation|text.to.(?:image|video)|generative AI|deepfakes?|chatbots?|"
    r"ChatGPT|GPT(?:[-‑ ]?\w+)?|Claude|Gemini|Llama\d*|Qwen\d*|DeepSeek|Mistral|Sora|"
    r"AlphaFold\w*|AlphaGenome|Gemma\d*|Codex|DALL.E|Lyria|NVIDIA Nemotron|OpenAI Voyager)\b", re.I)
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
LABEL = {"AI": "AI & Technology", "World": "World Affairs", "Trending": "Trending on GitHub"}
# Soft news and entertainment never make a World Affairs short.
SOFT = re.compile(r"\b(?:football|cricket|tennis|olympics?|premier league|world cup|celebrit\w+|recipes?|horoscope|fashion|"
                  r"box office|film review|album|concert|royal wedding|lottery|quiz|puzzle|crossword|in pictures|photos of the week|live:)\b", re.I)
WORLD = {
    "diplomacy": r"summit|talks|treaty|accord|diplomat\w*|foreign minist\w+|ambassador\w*|bilateral|united nations|security council|general assembly|g7|g20|brics|nato|asean|european union|eu",
    "conflict": r"war|ceasefire|truce|troops|military|missile\w*|drone strikes?|airstrikes?|invasion|peace (?:talks|deal|plan)|hostages?|sanctions?",
    "climate": r"climate|emissions?|cop\d+|heatwave|floods?|drought|wildfires?|cyclone|hurricane|typhoon|earthquake|glacier",
    "health": r"who|pandemic|outbreak|vaccin\w+|cholera|measles|malaria|mpox|ebola|health emergency",
    "economy": r"trade|tariffs?|economy|economic|inflation|imf|world bank|gdp|exports?|imports?|debt",
    "people": r"refugees?|migrants?|humanitarian|famine|aid|displaced|elections?|vote|parliament|president|prime minister",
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
        return not SOFT.search(title) and any(p.search(title) or p.search(lead) for p in WORLD.values())
    if domain == "Trending":
        return bool(AI.search(title + " " + lead) or AGENT.search(title + " " + lead) or DEV.search(title + " " + lead))
    return bool(AI.search(title) or AI.search(lead))


def topics(title, summary="", url="", domain="AI"):
    lead = title + " " + (summary or "")[:480]
    if domain == "World":
        hits = sorted(WORLD, key=lambda k: -(3 * bool(WORLD[k].search(title)) + len(WORLD[k].findall(lead))))
        return ["world"] + [k for k in hits[:2] if WORLD[k].search(lead)]
    if domain == "Trending":
        return ["trending"] + (["agents"] if AGENT.search(lead) else []) + (["models"] if FIELDS["models"].search(lead) else []) + ["repos"]
    out = []
    for key, pat in FIELDS.items():
        # "A small device like a health tracker" is an example, not a medical study.
        if pat.search(title) or len(pat.findall(lead)) >= (2 if key in {"medicine","science"} else 1):
            out.append(key)
    host = urlsplit(url).hostname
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
    from .sources import source_for
    refs = item.get("sources") or [item]
    for ref in refs:
        src = source_for(ref.get("url") or "")
        if not src or src["name"] != ref.get("publisher") or src["domain"] != domain or ref.get("outlet"):
            return False
    title = refs[0].get("title") or item.get("title") or ""
    lead = " ".join(filter(None, [item.get("hook", ""), item.get("summary", ""), item.get("text", "")] +
                    [x.get("t", "") for x in item.get("lines", [])[:3]]))
    return relevant(title, lead, domain)
