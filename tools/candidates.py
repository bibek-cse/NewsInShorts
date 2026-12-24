"""Find candidate pictures for config/library.yaml and lay them out in contact sheets for a person to choose from."""
import json, sys, time
from pathlib import Path
import cv2, httpx, numpy as np
SCENES_NOTE = "Edit SCENES below, run where Commons is reachable, then pick from public/sheet*.jpg"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from newsinshorts import broll

SCENES = """server rack|data center|industrial robot|humanoid robot|laboratory|microscope laboratory|smartphone|classroom|stock exchange|vaccine|blue marble earth|freight train|car assembly line|gold bullion|supermarket|wheat
lightning|flooded street|cracked earth|glacier|earthquake damage building|volcano eruption|snow street|parliament chamber|conference hall|microphone|newspapers|courthouse|refugee camp|navy ship|tank army|railway station|barbed wire|shaking hands
White House Washington|Kyiv Maidan|Kyiv panorama|Forbidden City|Tiananmen|Beijing central business district|Seoul|India Gate|Rashtrapati Bhavan|Parliament of India|Jerusalem|Tel Aviv|Gaza City|Tehran|Riyadh|Cairo|Baghdad city|Beirut|Lagos|Buenos Aires|Mexico City Zocalo|Parliament House Canberra|Sydney Opera House|Taipei 101|Madrid|Palace of Nations Geneva|Colombo skyline|Kabul|Hanoi|Yangon|Addis Ababa|Khartoum|Kinshasa|Stockholm|Copenhagen|Nuuk Greenland|Pyongyang|Kolkata Howrah Bridge|Karachi|Budapest parliament|Vienna|The Hague Peace Palace|NATO headquarters|European Parliament Strasbourg|Pretoria Union Buildings|Bogota|Lima|Santiago Chile|Algiers|Tripoli Libya|Sanaa|Doha skyline"""
out = Path("public"); out.mkdir(exist_ok=True)
found, rows, sheet = {}, [], 0
names = [t for line in SCENES.split("\n") for t in line.split("|")]
with httpx.Client(timeout=40, headers=broll.UA, follow_redirects=True) as c:
    for n, term in enumerate(names):
        cells, picks, seen = [], [], set()
        for extra in ("Unsplash", 'incategory:"Quality images"', 'incategory:"Featured pictures on Wikimedia Commons"', ""):
            try:
                for wait in (0, 8, 25, 60):
                    time.sleep(wait)
                    try:
                        hits = broll.commons(term, "bitmap", extra, strict=False); break
                    except httpx.HTTPStatusError as exc:
                        print("retry", term, exc.response.status_code); hits = []
            except Exception as exc:
                print("search", term, extra, repr(exc)[:150]); continue
            for i in hits[:5 if extra else 8]:
                if len(picks) >= 9 or i["page"] in seen or i.get("mime") != "image/jpeg" or min(i.get("width", 0), i.get("height", 0)) < 1080:
                    continue
                seen.add(i["page"])
                try:
                    url = (i.get("thumburl") or i["url"])
                    r = c.get(url); r.raise_for_status()
                    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
                    img = cv2.resize(broll.portrait(img), (180, 320), interpolation=cv2.INTER_AREA)
                except Exception as exc:
                    print("image", term, type(exc).__name__, str(exc)[:80]); time.sleep(1); continue
                cv2.putText(img, str(len(picks)), (6, 34), 0, 1.1, (0, 0, 0), 6); cv2.putText(img, str(len(picks)), (6, 34), 0, 1.1, (0, 255, 255), 2)
                cells.append(img); picks.append(dict(title=i["title"], page=i["page"], who=i["who"], licence=i["licence"]))
                time.sleep(.3)
        found[term] = picks
        label = np.zeros((320, 180, 3), np.uint8)
        for k, w in enumerate(term.split()): cv2.putText(label, w, (4, 60 + 40 * k), 0, .75, (255, 255, 255), 2)
        row = np.hstack([label] + cells + [np.zeros((320, 180, 3), np.uint8)] * (9 - len(cells)))
        rows.append(row)
        if len(rows) == 8 or n == len(names) - 1:
            cv2.imwrite(str(out / f"sheet{sheet:02}.jpg"), np.vstack(rows), [1, 82]); rows, sheet = [], sheet + 1
json.dump(found, open(out / "found.json", "w"), ensure_ascii=False, indent=0)
