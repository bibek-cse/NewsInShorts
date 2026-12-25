import httpx, feedparser, re, time, calendar
from concurrent.futures import ThreadPoolExecutor
UA={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"}
F="""https://www.boomlive.in/rss https://www.boomlive.in/feeds.xml https://www.boomlive.in/fact-check/feed https://www.boomlive.in/category/fact-check/google_feeds.xml https://www.altnews.in/feed/ https://factcheck.afp.com/rss.xml https://factcheck.afp.com/rss https://fullfact.org/feed/ https://fullfact.org/feed/all/ https://www.politifact.com/rss/all/ https://www.politifact.com/rss/factchecks/ https://www.snopes.com/feed/ https://factly.in/feed/ https://factly.in/category/fake-news/feed/ https://newschecker.in/feed https://newschecker.in/feed/ https://dfrlab.org/feed/ https://leadstories.com/atom.xml https://checkyourfact.com/feed/ https://newsmeter.in/rss https://newsmeter.in/feed https://www.thequint.com/stories.rss https://www.vishvasnews.com/feed/ https://www.vishvasnews.com/english/feed/ https://www.dw.com/en/fact-check/s-56584214 https://rss.dw.com/rdf/rss-en-factcheck https://www.factcheck.org/feed/ https://africacheck.org/rss.xml https://www.france24.com/en/tag/fact-check/rss https://observers.france24.com/en/rss https://www.newsguardrealitycheck.com/feed https://www.bellingcat.com/feed/ https://www.fact-crescendo.com/feed/ https://english.factcrescendo.com/feed/ https://dau.mcaindia.in/feed https://www.factcheckhub.com/feed/ https://www.rmit.edu.au/rss https://www.aap.com.au/factcheck/feed/ https://aap.com.au/feed/ https://www.verafiles.org/feed https://www.euronews.com/rss?level=program&name=the-cube https://www.logicallyfacts.com/en/rss""".split()
def go(u):
    try:
        r=httpx.get(u,headers=UA,timeout=25,follow_redirects=True); d=feedparser.parse(r.content)
        es=[(e.title,calendar.timegm(e.published_parsed) if e.get("published_parsed") else 0,e.link) for e in d.entries]
        new=[e for e in es if time.time()-e[1]<9*86400]
        ai=[e for e in new if re.search(r"\bAI\b|deep ?fake|synthetic|artificial|generated|manipulated|edited|clone",e[0],re.I)]
        out=f"{r.status_code} {u} n={len(es)} new={len(new)} ai={len(ai)} -> {r.url}"
        return out+"".join(f"\n     {e[0][:140]} | {e[2]}" for e in ai[:9])
    except Exception as x: return f"ERR {u} {type(x).__name__} {str(x)[:80]}"
with ThreadPoolExecutor(8) as p:
    for x in p.map(go,F): print(x)
