"""Dashboard server. One background worker, so a laptop renders one short at a time."""
import os, queue, secrets, threading, time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field
from . import ai, ROOT, db, pipeline, sources, voice

jobs, state = queue.Queue(), dict(discovering=False, report=[], last=None)


def worker():
    while True:
        fn, args = jobs.get()
        try:
            fn(*args)
        except Exception as e:
            print("worker:", e)
        jobs.task_done()


def scan():
    state["discovering"] = True
    try:
        rep = []
        n, _ = sources.discover(rep.append)
        state.update(report=rep, last=time.time(), new=n)
    finally:
        state["discovering"] = False


def clock():
    """Set NIS_DAILY=06:00 to draft shorts every day at that local time."""
    done = None
    while True:
        at = os.environ.get("NIS_DAILY")
        if at and time.strftime("%H:%M") == at and done != time.strftime("%j"):
            done = time.strftime("%j")
            jobs.put((pipeline.daily, (int(os.environ.get("NIS_DAILY_LIMIT", 3)),)))
        time.sleep(20)


@asynccontextmanager
async def life(app):
    for s in db.shorts():
        if s["status"] in ("working", "queued"):
            db.update(s["id"], status="failed", error="Stopped when the server restarted. Press Retry.")
    for f in (worker, clock):
        threading.Thread(target=f, daemon=True).start()
    yield


basic = HTTPBasic(auto_error=False)


def auth(request: Request, c: HTTPBasicCredentials | None = Depends(basic)):
    pw = os.environ.get("NIS_PASSWORD")
    if pw and not (c and secrets.compare_digest(c.password.encode(), pw.encode())):
        raise HTTPException(401, "Password needed", {"WWW-Authenticate": "Basic"})
    if request.method != "GET" and request.headers.get("x-newsinshorts") != "1":      # stops other sites posting to this server
        raise HTTPException(403, "Missing header")


app = FastAPI(title="NewsInShorts", lifespan=life, dependencies=[Depends(auth)])


def row(sid):
    r = db.shorts(sid)
    if not r or r[0]["domain"] not in ai.SECTIONS:
        raise HTTPException(404, "No such short")
    return r[0]


class New(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=3)
    title: str | None = Field(None, max_length=200)
    domain: str | None = Field(None, max_length=40)
    lang: str = Field("en", pattern="^(en|hi)$")
    voice: str | None = None


class Edit(BaseModel):
    hook: str = Field(min_length=3, max_length=120)
    beats: list[str] = Field(min_length=1, max_length=8)
    voice: str
    speed: float = Field(1.05, ge=.8, le=1.3)


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


@app.get("/fonts/{name}")
def fonts(name: str):
    if name not in ("Anton.ttf", "InterDisplay-Medium.otf", "InterDisplay-SemiBold.otf"):
        raise HTTPException(404)
    return FileResponse(ROOT / "assets" / "fonts" / name, headers={"Cache-Control": "max-age=604800"})


@app.get("/api/topics")
def topics():
    return dict(domains=sources.topics(), order=list(sources.registry()["domains"]), **state)


@app.post("/api/discover")
def discover():
    if not state["discovering"]:
        state["discovering"] = True
        threading.Thread(target=scan, daemon=True).start()
    return {"ok": True}


@app.get("/api/config")
def config():
    return dict(voices=[dict(id=k, label=v[0], lang="hi" if v[1] == "hi" else "en") for k, v in voice.VOICES.items() if v[1] != "bn" and (not k.endswith("Neural") or os.environ.get("NIS_ONLINE_SPEECH") == "1")], model=os.environ.get("LLM_MODEL") if os.environ.get("LLM_BASE_URL") else None,
                sources=[dict(name=s["name"], domain=s["domain"], hosts=s["hosts"]) for s in sources.all_sources()])


@app.get("/api/shorts")
def listing():
    return [s for s in db.shorts() if s["domain"] in ai.SECTIONS]


@app.post("/api/shorts")
def make(n: New):
    try:
        sid = pipeline.create(n.urls, n.title, n.domain, n.lang, n.voice)
    except ValueError as e:
        raise HTTPException(400, str(e))
    jobs.put((pipeline.run, (sid,)))
    return {"id": sid}


@app.get("/api/shorts/{sid}")
def detail(sid: str):
    r = row(sid)
    if (pipeline.folder(sid) / "story.json").exists():
        r["story"], r["problems"] = pipeline.load(sid), pipeline.problems(sid)
    return r


@app.patch("/api/shorts/{sid}")
def edit(sid: str, e: Edit):
    from .script import split_lines
    r, st = row(sid), pipeline.load(sid)
    if r["status"] in ("working", "queued"):
        raise HTTPException(409, "Wait for the current render to finish")
    if len(e.beats) != len(st["beats"]) - 1 or e.voice not in voice.VOICES:
        raise HTTPException(400, "Sentences or voice do not match this short")
    old = [b["text"] for b in st["beats"]]
    if e.hook != st["hook"]:
        st["hook"], st["hook_lines"], st["beats"][0]["text"] = e.hook, split_lines(e.hook), e.hook
    for b, t in zip(st["beats"][1:], e.beats):
        b["text"] = t.strip()
    st["voice"], st["speed"] = e.voice, e.speed
    if st.get("needs_rewrite") and all(b["text"] != o for b, o in zip(st["beats"][1:], old[1:])):
        del st["needs_rewrite"]
    pipeline.store(sid, st)
    if (pr := [p for p in pipeline.problems(sid, st) if "rewrite" not in p["message"]]):
        db.update(sid, status="review", stage="Needs a fix before rendering")
        return dict(problems=pr)
    db.update(sid, status="queued", stage="Waiting", progress=0)
    jobs.put((pipeline.run, (sid, "render")))
    return dict(problems=[])


@app.post("/api/shorts/{sid}/{act}")
def action(sid: str, act: str):
    r = row(sid)
    if act == "retry" and r["status"] == "failed":
        db.update(sid, status="queued", stage="Waiting", progress=0, error=None)
        jobs.put((pipeline.run, (sid,)))
    elif act == "approve" and r["status"] == "review":
        if pipeline.problems(sid) or r["stage"] != "Ready for review":
            raise HTTPException(409, "Fix the flagged sentences and render again first")
        db.update(sid, status="approved", stage="Approved")
    elif act == "reject" and r["status"] in ("review", "approved", "failed"):
        db.update(sid, status="rejected", stage="Rejected")
    elif act == "upload" and r["status"] == "approved":
        from . import youtube
        try:
            return {"url": youtube.upload(sid)}
        except ImportError:
            raise HTTPException(400, "YouTube libraries are not installed. See docs/YOUTUBE.md.")
        except (FileNotFoundError, ValueError) as e:
            raise HTTPException(400, str(e))
    else:
        raise HTTPException(409, f"Cannot {act} a short that is {r['status']}")
    return row(sid)


@app.get("/files/{sid}/{name:path}")
def files(sid: str, name: str):
    row(sid)
    base = pipeline.folder(sid).resolve()
    f = (base / name).resolve()
    if base not in f.parents or not f.is_file() or f.suffix not in (".mp4", ".jpg", ".png", ".json"):
        raise HTTPException(404)
    return FileResponse(f)
