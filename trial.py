import time, yaml
from newsinshorts import pipeline, script, hindi, explore
ex = {s["name"]: s for s in explore.subjects()}
jobs = [("tech", None, u) for u in ("https://www.nasa.gov/news-release/nasa-announces-new-awards-for-11-innovative-aerospace-concepts/",)]
from newsinshorts import sources
sources.discover(lambda *_: None)
jobs = [("tech", None, c["items"][0]["url"]) for c in script.choose([v[0] for v in sources.topics(1, []).values() if v][:12], 4, script.llm)[:4]]
jobs += [("explore", n, ex[n]["page"]) for n in list(ex) if any(k in n for k in ("Kaziranga", "Western Ghats", "Gal"))][:2]
ok = 0
for kind, name, u in jobs:
    t = time.time()
    try:
        a = pipeline.read_article(u)
        st = script.write([a], kind=kind, name=name)
        ok += 1
        print(f"@@ OK {time.time()-t:.0f}s {a['title']}\n@@ HOOK {st['hook']}")
        for b in st["beats"]: print("@@  -", b["text"], "<<", b["evidence"]["quote"])
        t = time.time(); en = [st["hook"]] + [b["text"] for b in st["beats"]]
        hi = [script.translate(x) for x in en]; print(f"@@ HI {time.time()-t:.0f}s", " | ".join(hi))
        t = time.time()
        try: hindi.by_translator(en, script.llm, script.translate); print(f"@@ HINDI PASSED {time.time()-t:.0f}s")
        except Exception as e: print("@@ HINDI REFUSED", e)
    except Exception as e:
        print(f"@@ NO {time.time()-t:.0f}s {u} {type(e).__name__}: {str(e)[:900]}")
print("@@ TOTAL", ok, "of", len(jobs))
