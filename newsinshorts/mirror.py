"""Publish new, already-public feed MP4s to the verified channel."""
import json, time
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import timezone
from . import reader, relabel
from .ai import allowed
from .discovery import title_of, keywords, hashtags, kind, KIND

from .music import credit

HANDLE = "@ainewsinshorts"
ASK = {"en": "Subscribe for daily Global + AI news in short videos:", "hi": "रोज़ दुनिया और AI की खबरों के लिए सब्सक्राइब करें:", "bn": "রোজ বিশ্ব ও AI-এর খবরের জন্য সাবস্ক্রাইব করুন:"}
BATCH = 5                     # recovery batch per run, not a daily public limit
SITE = "https://bibek-cse.github.io/NewsInShorts/#"
SCOPES = ["https://www.googleapis.com/auth/youtube." + s for s in ("upload", "readonly")]


REF = "Story reference: "                                   # finds a Short on the channel again, without a link to the website
NAME = re.compile(r"bibek", re.I)


def nameless(text):
    """The owner's name never goes to YouTube. The website address contains it, so lines with that address go too."""
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line for line in text.split("\n") if not NAME.search(line)))


def story_ids(description):
    """The story a video belongs to. Older descriptions have the website link, newer ones the reference line."""
    return re.findall(r"(?:" + re.escape(SITE) + "|" + re.escape(REF) + r")([A-Za-z0-9_-]+)", description or "")


def login():
    """The channel login: either the YOUTUBE_OAUTH JSON, or three plain secrets that are easy to add from a phone
    (YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN, from the OAuth Playground steps in docs/YOUTUBE.md)."""
    if os.environ.get("YOUTUBE_OAUTH", "").strip():
        return json.loads(os.environ["YOUTUBE_OAUTH"])
    parts = {k: os.environ.get(e, "").strip() for k, e in
             (("client_id", "YT_CLIENT_ID"), ("client_secret", "YT_CLIENT_SECRET"), ("refresh_token", "YT_REFRESH_TOKEN"))}
    missing = [e for k, e in (("client_id", "YT_CLIENT_ID"), ("client_secret", "YT_CLIENT_SECRET"), ("refresh_token", "YT_REFRESH_TOKEN")) if not parts[k]]
    sealed = Path(os.environ.get("YT_LOGIN_FILE", ".yt-login.enc"))
    if parts["client_secret"] and not parts["refresh_token"]:
        if sealed.is_file() and sealed.stat().st_size:          # made by the Connect YouTube button
            from .connect import unseal, client_id, SCOPE
            return dict(client_id=client_id(), client_secret=parts["client_secret"], scopes=[SCOPE],
                        refresh_token=unseal(sealed.read_bytes(), parts["client_secret"]), token_uri="https://oauth2.googleapis.com/token")
        missing = ["the Connect YouTube sign-in (Actions -> Connect YouTube)"]
    if missing:
        raise RuntimeError("Connect the channel first (docs/YOUTUBE.md). Missing: " + ", ".join(missing))
    return dict(parts, token_uri="https://oauth2.googleapis.com/token")


def verify(api):
    def channels(**params):
        return {c["id"] for c in api.channels().list(part="id", **params).execute()["items"]}
    expected = channels(forHandle=HANDLE)
    if len(expected) != 1 or expected != channels(mine=True):
        raise RuntimeError("Sign in to " + HANDLE + " only")


def metadata(s, privacy, signals=None, more=""):
    if privacy not in ("private", "public", "unlisted"):
        raise ValueError("Invalid visibility")
    lang = s["lang"]
    made = s.get("yt") or {}                         # the channel manager's choice, checked against the story when it was made
    title = made.get("title") or title_of(s, signals)
    if not title or NAME.search(title) or len(title) > 100 or "<" in title or ">" in title:
        raise ValueError("Review title before publishing")
    sources = [f'{x["publisher"]} — {x["url"]}' for x in s["sources"]]
    credits = [f'{p.get("credit", "")} {p["url"]}' for p in s.get("photos", [])]
    lines = ["arXiv preprint · Results reported by the authors."] if s.get("preprint") else []
    if "medicine" in s.get("topics", []):
        lines.append("Research summary only. Consult a qualified clinician for medical decisions.")
    lines += [s["hook"], "", s["text"], "", *([more] if more and lang == "en" else []), ASK.get(lang, ASK["en"]) + " " + "https://www.youtube.com/" + HANDLE + "?sub_confirmation=1", "", "Sources", *sources, *credits, "",
              *([credit(s["music"])] if s.get("music") else []),
              *(["Backgrounds: real photos and footage, redrawn in an anime style by our own software. Source pages are shown unchanged."] if s.get("anime") else []),
              f"Original explainers. Sources on screen. Voice by {s['narrator']}. AI-assisted summary." if reader.owner(s) else
              "Original explainers. Sources on screen. Synthetic narration and AI-assisted summary.", REF + s["id"], "", hashtags(s)]
    description = nameless("\n".join(lines).replace("<", "").replace(">", ""))
    if len(description.encode()) > 5000:
        raise ValueError("Review long description")
    return dict(snippet=dict(title=title, description=description,
                             categoryId=KIND.get(kind(s), KIND["AI"])[3],
                             defaultLanguage=lang, defaultAudioLanguage=lang,
                             tags=[k for k in keywords(s) if not NAME.search(k)]),
                status=dict(privacyStatus=privacy, selfDeclaredMadeForKids=False,
                            containsSyntheticMedia=True),
                paidProductPlacementDetails=dict(hasPaidProductPlacement=bool(s.get("paid"))))


def weekly_link(now=None):
    """One line that leads viewers of a Short to the latest long video, once that video is public."""
    import httpx
    try:
        v = httpx.get(f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', 'bibek-cse/NewsInShorts')}/weekly/last.json", timeout=15).raise_for_status().json()
        if re.fullmatch(r"[\w-]{11}", v["video"]) and 0 < v["at"] < (now or time.time()):
            return f"This week's full video, Real or Fake?: https://youtu.be/{v['video']}"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        pass
    return ""


def on_channel(api):
    """Shorts already on the channel, found by the site link in each description: {short id: video id}.
    Keeps a retried or test upload from going up twice."""
    try:
        up = api.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    except (KeyError, IndexError, TypeError):
        return {}
    found, token = {}, None
    for _ in range(4):                                   # the latest 200 uploads
        page = api.playlistItems().list(part="snippet", playlistId=up, maxResults=50, pageToken=token).execute()
        for it in page.get("items", []):
            for sid in story_ids(it["snippet"].get("description"))[:1]:
                found.setdefault(sid, it["snippet"]["resourceId"]["videoId"])
        token = page.get("nextPageToken")
        if not token:
            break
    return found


def take_name_out(api, log=print):
    """Remove the owner's name and the website address from descriptions that are already on the channel. Nothing else changes."""
    up = api.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while True:
        page = api.playlistItems().list(part="contentDetails", playlistId=up, maxResults=50, pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in page.get("items", [])]
        token = page.get("nextPageToken")
        if not token:
            break
    done = 0
    for k in range(0, len(ids), 50):
        for v in api.videos().list(part="snippet", id=",".join(ids[k:k + 50])).execute()["items"]:
            old = v["snippet"]
            if not NAME.search(old.get("description", "")) and not any(NAME.search(t) for t in old.get("tags", [])):
                continue
            text, sid = nameless(old["description"]), story_ids(old["description"])[:1]
            if sid and REF not in text:
                text = text.rstrip() + "\n\n" + REF + sid[0]
            new = {key: old[key] for key in ("title", "categoryId", "defaultLanguage", "defaultAudioLanguage") if old.get(key)}
            api.videos().update(part="snippet", body=dict(id=v["id"], snippet=dict(new, description=text, tags=[t for t in old.get("tags", []) if not NAME.search(t)]))).execute()
            done += 1
            log("Cleaned", v["id"], old["title"][:70])
            if NAME.search(old["title"]):
                log("::warning::The title itself has the name:", v["id"])
    log(done, "of", len(ids), "videos had the name or the website address")
    ch = api.channels().list(part="snippet,brandingSettings", mine=True).execute()["items"][0]
    for where, text in (("channel name", ch["snippet"]["title"]), ("channel description", ch["snippet"].get("description", "")), ("channel keywords", ch.get("brandingSettings", {}).get("channel", {}).get("keywords", ""))):
        log(where + ":", "HAS THE NAME" if NAME.search(text) else "clean")
    for p in api.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", []):
        if NAME.search(p["snippet"]["title"] + p["snippet"].get("description", "")):
            log("Playlist with the name:", p["snippet"]["title"])
    return done


def limited(exc):
    text = str(exc)
    return "uploadLimitExceeded" in text or "exceeded the number of videos" in text


def ready_queue(feed, ids=None):
    """Newest first. Recheck eligibility after each upload, including translated pairs."""
    from . import growth, performance, viral
    count = 0
    for s in sorted(feed["shorts"], key=lambda item: item.get("added", 0), reverse=True):
        if ids is not None and s["id"] not in ids:
            continue
        if s.get("youtube") != "queued" or not s.get("ytAuto"):
            continue
        now = performance.datetime.now(performance.IST)
        if now.date().isoformat() >= (os.getenv("YT_TRIAL_END") or "9999-12-31"):
            return
        if not performance.fresh(s, now) or growth.spent(s, feed) or viral.doubled(s, feed, now.timestamp()):
            continue
        yield s
        count += 1
        if count >= BATCH:
            return


def sync(site, api, privacy, checkpoint, media, feed=None, automatic=False, ready_ids=None):
    verify(api)
    print("Connected to", HANDLE)
    feed = feed or json.loads((site / "feed.json").read_text())
    have = on_channel(api)
    for story in feed["shorts"]:
        if story.get("youtube") in ("queued", "sending") and story["id"] in have:
            story["youtube"] = "uploaded"
            checkpoint(feed)
        elif automatic and have and story.get("youtube") == "sending" and time.time() - story.get("ytTry", 0) > 2 * 3600:
            # A run stopped in the middle, and two hours later the channel still has no such video.
            print(story["id"], "never arrived; it goes back in the queue")
            story["youtube"] = "queued"
            checkpoint(feed)
    signals, slot, more = {}, None, ""
    immediate = automatic and privacy == "public"
    if immediate:
        if not have:
            raise RuntimeError("No matching channel uploads. Check the sign-in before publishing.")
        waiting = ready_queue(feed, ready_ids)
    elif automatic:
        more = weekly_link()
        if not have:
            raise RuntimeError("No matching channel uploads. Check the sign-in before scheduling.")
        from .performance import choose, collect, looks
        taken, signals, trends = collect(api, feed, checkpoint)
        from .growth import progress
        from . import audience, manager
        for line in filter(None, (progress(api), looks(feed), audience.report(feed), manager.report(feed))):
            print("::notice::" + line)
        def queue():
            """Up to BATCH uploads a run, each with its own public time."""
            nonlocal slot
            from . import performance
            for n in range(BATCH):
                pick, slot = choose(feed, performance.datetime.now(performance.IST), taken, signals, trends)
                if not pick:
                    print("Nothing more to upload now" if n else "No new reel is waiting, or the next hours are full")
                    return
                if manager.prepare(pick, feed):            # its audience is known now, so its time may be better
                    slot = performance.when(pick, performance.datetime.now(performance.IST), [d.timestamp() for d in taken]) or slot
                taken.append(slot)
                yield pick
        waiting = queue()
    else:
        waiting = reversed(feed["shorts"])
    for s in waiting:
        if not allowed(s) or s.get("youtube") != "queued":
            if s.get("youtube") == "sending":
                print("::warning::Check Studio for interrupted upload", s["id"])
            continue
        sid = s["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]+", sid):
            raise ValueError("Invalid media ID")
        path = site / "media" / (sid + ".mp4")
        if path.is_symlink() or not path.is_file() or path.resolve().parent != site.resolve() / "media":
            raise ValueError("Missing published MP4")
        if sid in have:
            s["youtube"] = "uploaded"
            print(sid, "is already on the channel: https://youtube.com/shorts/" + have[sid])
            checkpoint(feed)
            continue
        try:
            if s.get("added", 0) < relabel.SINCE and relabel.clean(path):
                print(sid, "had an old end card; it is clean now")
            body = metadata(s, privacy, signals, more)
        except (ValueError, subprocess.CalledProcessError) as exc:                   # one odd story must never stop the others from going up
            s["youtube"] = "held"
            if slot:
                taken.remove(slot)                  # its time goes to the next reel
            print("::warning::" + sid, "is held back from YouTube:", exc)
            checkpoint(feed)
            continue
        if slot and privacy == "public":
            body["status"].update(privacyStatus="private", publishAt=slot.astimezone(timezone.utc).isoformat().replace("+00:00","Z"))
        elif not automatic and privacy == "public" and s.get("added", 0) > time.time() + 15 * 60:     # YouTube publishes it at the audience's peak
            body["status"].update(privacyStatus="private", publishAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(s["added"])))
        request = api.videos().insert(part="snippet,status,paidProductPlacementDetails",
                                      body=body, media_body=media(str(path), mimetype="video/mp4", resumable=True),
                                      notifySubscribers=privacy == "public")
        # Persist before the first network write. An ambiguous response needs review.
        s["youtube"], s["ytTry"] = "sending", int(time.time())
        checkpoint(feed)
        try:
            result = request.execute(num_retries=3)
        except Exception as exc:
            if not limited(exc):
                raise
            # YouTube's own daily limit for the channel. Nothing was uploaded, so the reel waits for the next run.
            s["youtube"] = "queued"
            s.pop("ytTry", None)
            checkpoint(feed)
            print("::warning::YouTube's daily upload limit for this channel is reached. Waiting reels go up at a later run.")
            return
        st = result.get("status", {})
        if immediate and st.get("privacyStatus") == "public":
            s["ytAt"] = int(time.time())
        elif immediate:
            print("::warning::YouTube did not confirm public visibility for", sid, "Check Studio.")
        if slot:
            s["ytAt"] = int(slot.timestamp())
            print("Public at", slot.strftime("%d %b %H:%M IST"), end=" · ")
        s["youtube"] = result["id"] if st.get("privacyStatus") == "public" or st.get("publishAt") else "uploaded"
        print(sid, "https://youtube.com/shorts/" + result["id"])
        checkpoint(feed)
        if automatic and privacy == "public" and s["youtube"] == result["id"]:
            from .performance import playlist
            try:
                playlist(api, s, result["id"])
            except Exception:
                print("::warning::Playlist assignment failed. Upload is already recorded.")


def live_publisher(site, log=print):
    """Load credentials once and remove them from the environment before rendering."""
    if os.getenv("NIS_LIVE_YOUTUBE") != "1":
        return None
    try:
        if os.getenv("YT_VISIBILITY") != "public":
            return None
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        info = login()
        creds = Credentials.from_authorized_user_info(info, info.get("scopes") or SCOPES)
    except Exception as exc:
        log("::warning::Live upload unavailable. Edition-end retry enabled: " + type(exc).__name__)
        return None
    finally:
        for key in ("YOUTUBE_OAUTH", "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
            os.environ.pop(key, None)

    def send(feed, ids):
        try:
            sync(site, build("youtube", "v3", credentials=creds), "public",
                 lambda data: persist(site, data), MediaFileUpload, feed, automatic=True, ready_ids=ids)
        except Exception as exc:
            log("::warning::Live upload interrupted. Checkpoint retained: " + type(exc).__name__)
    return send


def persist(site, feed):
    (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
    subprocess.run(["bash", ".github/put_online.sh", str(site)], check=True)


def main():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    if sys.argv[1:] == ["authorize"]:
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file("data/client_secret.json", SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
        verify(build("youtube", "v3", credentials=creds))
        if not creds.refresh_token:
            raise RuntimeError("Offline access required")
        with open("data/mirror.json", "x", opener=lambda p, f: os.open(p, f, 0o600)) as out:
            out.write(creds.to_json(strip=["token"]))
        print("Verified channel. Saved data/mirror.json")
        return
    site = Path("public")
    if sys.argv[1:] == ["--all"]:                       # the Upload to YouTube button: every short not on YouTube yet
        f = site / "feed.json"
        feed = json.loads(f.read_text())
        n = 0
        for s in feed["shorts"]:
            if allowed(s) and not s.get("youtube") and re.fullmatch(r"[A-Za-z0-9_-]+", s["id"]) and (site / "media" / (s["id"] + ".mp4")).is_file():
                s["youtube"], n = "queued", n + 1
        f.write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
        print(n, "shorts queued for YouTube")
    info = login()
    creds = Credentials.from_authorized_user_info(info, info.get("scopes") or SCOPES)
    if sys.argv[1:] == ["--nameless"]:
        api = build("youtube", "v3", credentials=creds)
        verify(api)
        take_name_out(api)
        return
    if sys.argv[1:] == ["--test"]:                      # one private upload to check the connection; the site is left alone
        feed = json.loads((site / "feed.json").read_text())
        pick = next(s for s in feed["shorts"] if allowed(s) and s["lang"] == "en" and s.get("youtube") in (None, "queued") and (site / "media" / (s["id"] + ".mp4")).is_file())
        test = dict(shorts=[dict(pick, youtube="queued")])
        sync(site, build("youtube", "v3", credentials=creds), "private", lambda f: None, MediaFileUpload, feed=test)
        print("Test done. The full upload records it and does not send it twice.")
        return

    def checkpoint(feed):
        persist(site, feed)

    api = build("youtube", "v3", credentials=creds)
    automatic = sys.argv[1:] == ["--auto"]
    privacy = os.environ["YT_VISIBILITY"]
    sync(site, api, privacy, checkpoint, MediaFileUpload, automatic=automatic)
    if automatic and privacy == "public":
        # Keep the channel reports, but do not hold breaking news for analytics.
        from . import performance, audience, manager, growth
        feed = json.loads((site / "feed.json").read_text())
        performance.collect(api, feed, checkpoint)
        for line in filter(None, (growth.progress(api), performance.looks(feed), audience.report(feed), manager.report(feed))):
            print("::notice::" + line)


if __name__ == "__main__":
    main()
