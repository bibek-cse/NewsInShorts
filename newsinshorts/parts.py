"""One story, told in chapters: a small label above each line says which question it answers.

The writer names the chapter. A label is itself a claim, so code checks it: "The key number" needs a number,
"The reason" needs a source line that gives a reason, "What comes next" needs one that speaks of the future."""
import re

from .script import FUTURE, SAYS_FUTURE, norm, numbers

LABELS = {
    "what": ("What happened", "क्या हुआ", "কী হয়েছে"),
    "who": ("Who is involved", "कौन शामिल है", "কারা জড়িত"),
    "number": ("The key number", "सबसे अहम आँकड़ा", "মূল সংখ্যা"),
    "why": ("The reason", "वजह", "কারণ"),
    "how": ("How it works", "यह कैसे काम करता है", "কীভাবে কাজ করে"),
    "background": ("The background", "पृष्ठभूमि", "প্রেক্ষাপট"),
    "sides": ("What they say", "किसने क्या कहा", "কে কী বলছে"),
    "impact": ("Who is affected", "किस पर असर", "কার ওপর প্রভাব"),
    "next": ("What comes next", "आगे क्या होगा", "এরপর কী"),
    "limit": ("What we don't know", "अभी क्या पता नहीं", "যা এখনও অজানা"),
}
NEEDS = {
    "why": r"\b(?:because|due to|caus\w+|led to|result\w*|amid|following|linked to|in response|to (?:avoid|protect|prevent|stop|curb|reduce)|blam\w+|triggered|reason)\b",
    "next": FUTURE,
    "sides": r"\b(?:sa(?:y|ys|id)|told|den(?:y|ies|ied)|accus\w+|claim\w*|call\w*|warn\w*|according|demand\w*|praise\w*|critici\w+|announc\w+|insist\w*|vow\w*|urg\w+|report\w*)\b",
    "limit": r"\b(?:not|no|never|unclear|unknown|uncertain\w*|yet|limit\w*|only|cannot|without|remain\w*|investigat\w+|unconfirmed)\b|n't\b",
}


def keep(beat):
    """The chapter of a line when its own words and quote support that label, otherwise nothing."""
    part, quote = str(beat.get("part") or "").strip().lower(), norm((beat.get("evidence") or {}).get("quote", ""))
    if part not in LABELS:                 # the writer forgot: only what code can see for itself
        part = "next" if re.search(FUTURE, quote) and re.search(SAYS_FUTURE, norm(beat["text"])) else "number" if re.search(r"\d", beat["text"]) else ""
    if part not in LABELS or part == "number" and not numbers(beat["text"]) or part in NEEDS and not re.search(NEEDS[part], quote):
        return None
    return part


def label(beat, lang, before=None):
    """The words above a line: its chapter, unless the line before has the same one, and the outlet it rests on."""
    row = LABELS.get(beat.get("part")) if beat.get("part") != (before or {}).get("part") else None
    name = row[("en", "hi", "bn").index(lang)] if row and lang in ("en", "hi", "bn") else ""
    return " · ".join(filter(None, [name.upper() if lang == "en" else name, (beat.get("evidence") or {}).get("by")]))
