import json, sqlite3, time
from contextlib import contextmanager
from . import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS items(url TEXT PRIMARY KEY, domain TEXT, publisher TEXT, title TEXT, summary TEXT, published REAL, seen REAL);
CREATE TABLE IF NOT EXISTS shorts(id TEXT PRIMARY KEY, domain TEXT, title TEXT, status TEXT, stage TEXT, progress REAL DEFAULT 0,
  error TEXT, created REAL, updated REAL, published_url TEXT, urls TEXT);
"""
# status: queued > working > review > approved | rejected, or failed


@contextmanager
def db():
    DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DATA / "newsinshorts.db", timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    try:
        yield c
        c.commit()
    finally:
        c.close()


def add_items(items):
    with db() as c:
        before = c.execute("SELECT COUNT(*) FROM items").fetchone()[0]
        c.executemany("INSERT OR IGNORE INTO items VALUES(:url,:domain,:publisher,:title,:summary,:published,:seen)", items)
        return c.execute("SELECT COUNT(*) FROM items").fetchone()[0] - before


def recent(days):
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM items WHERE published>? ORDER BY published DESC", (time.time() - days * 86400,))]


def known_urls():
    with db() as c:
        return {r[0] for r in c.execute("SELECT url FROM items")}


def new_short(sid, domain, title, urls):
    with db() as c:
        c.execute("INSERT INTO shorts(id,domain,title,status,stage,created,updated,urls) VALUES(?,?,?,'queued','Waiting',?,?,?)",
                  (sid, domain, title, time.time(), time.time(), json.dumps(urls)))


def update(sid, **kw):
    kw["updated"] = time.time()
    with db() as c:
        c.execute(f"UPDATE shorts SET {','.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), sid))


def shorts(sid=None):
    with db() as c:
        q = "SELECT * FROM shorts" + (" WHERE id=?" if sid else "") + " ORDER BY created DESC"
        return [dict(r) for r in c.execute(q, (sid,) if sid else ())]


def used_urls():
    return {u for s in shorts() if s["status"] != "failed" for u in json.loads(s["urls"])}
