"""Numbers and signs as words. The cloning model reads digits badly, and a wrong number is a wrong fact."""
import re
from num2words import num2words

HI = """शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस
तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन
चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी
इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे""".split()
MONEY = {"$": ("dollars", "डॉलर"), "€": ("euros", "यूरो"), "£": ("pounds", "पाउंड"), "₹": ("rupees", "रुपये"), "¥": ("yen", "येन")}
SCALE = {"k": "thousand", "m": "million", "bn": "billion", "b": "billion", "tn": "trillion", "t": "trillion"}
AFTER = {"%": ("percent", "प्रतिशत"), "°c": ("degrees Celsius", "डिग्री सेल्सियस"), "km": ("kilometres", "किलोमीटर"), "kg": ("kilograms", "किलोग्राम")}


def hindi(n):
    for size, name in ((10 ** 7, "करोड़"), (10 ** 5, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            return " ".join(filter(None, [hindi(n // size), name, hindi(n % size) if n % size else ""]))
    return HI[n]


def number(text, lang="en"):
    """'1,200' or '5.2' in words."""
    whole, _, part = text.replace(",", "").partition(".")
    if lang == "hi":
        return hindi(int(whole)) + (" दशमलव " + " ".join(HI[int(d)] for d in part) if part else "")
    if not part and re.fullmatch(r"(?:1[1-9]|20)\d\d", text):           # a year, and round hundreds read the same way
        return num2words(int(whole), to="year") if not text.startswith("200") else num2words(int(whole)).replace(" and ", " ")
    return num2words(int(whole)) + (" point " + " ".join(num2words(int(d)) for d in part) if part else "")


BIG = r"million|billion|trillion|thousand|crore|lakh|लाख|करोड़|हज़ार|अरब"
FIGURE = re.compile(r"(?P<sign>[$€£₹¥])?(?P<n>\d+(?:,\d+)*(?:\.\d+)?)(?:(?P<scale>bn|tn|[kmbt])\b)?(?:\s(?P<big>" + BIG + r")(?!\w))?(?:\s?(?P<unit>%|°C|(?:km|kg)\b))?", re.I)


def words(text, lang="en"):
    """The sentence as it should be said."""
    h = lang == "hi"
    def figure(m):
        out = [number(m["n"], lang), SCALE.get((m["scale"] or "").lower()), m["big"], MONEY[m["sign"]][h] if m["sign"] else None, AFTER[m["unit"].lower()][h] if m["unit"] else None]
        return " ".join(filter(None, out))
    text = re.sub(r"(?<=\d\d)\s?[-–]\s?(?=\d\d)", " से " if h else " to ", text)          # 2024-25, but 2-1 is a score
    text = re.sub(r"(?<=\d\.\d)\.(?=\d)", " दशमलव " if h else " point ", text)                  # version 2.5.1
    text = re.sub(r"(?<=\d)[-–:/](?=\d)|(?<=\b[vV])(?=\d)|(?<=\d)(?=[A-Z]\b)", " ", text)       # 12:30, 24/7, v2, 3D
    if not h:
        text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: num2words(int(m[1]), to="ordinal"), text)
        text = re.sub(r"\b((?:1[1-9]|20)\d0)s\b", lambda m: re.sub("y$", "ie", num2words(int(m[1]), to="year")) + "s", text)
    text = FIGURE.sub(figure, text).replace("&", " और " if h else " and ")
    return re.sub(r"\s+", " ", text).strip()


def letters(text, lang="en"):
    """Only what can be heard, for comparing two sentences."""
    return re.sub(r"[\W_]+", "", words(text, lang).lower())
