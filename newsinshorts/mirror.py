"""Publish new, already-public feed MP4s to the verified channel."""
import json, time
import os
from pathlib import Path
import re
import subprocess
import sys

HANDLE = "@ainewsinshorts"
SITE = "https://bibek-cse.github.io/NewsInShorts/#"
SCOPES = ["https://www.googleapis.com/auth/youtube." + s for s in ("upload", "readonly")]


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


STOP = set("the a an and or of to in on for with from by at as is are was were be this that these those its it his her their our your new how why what who when where after before over into about than more most just now says said".split())
TAGS = {"en": ["news shorts", "news explained", "latest news"], "hi": ["hindi news", "समाचार", "ताज़ा खबर"], "bn": ["bangla news", "খবর", "বাংলা সংবাদ"]}


def named(text):
    """Names in the headline (ISRO, NASA, Kolkata...), the words people search for."""
    out = []
    for m in re.finditer(r"[A-Z][\w.-]*[A-Za-z0-9](?:[ -][A-Z][\w-]*)*", text):
        w, start = m[0], not text[:m.start()].strip() or text[:m.start()].rstrip()[-1] in ".:!?|"
        plain = " " not in w and not re.search(r"[A-Z]{2}|\d", w)
        if w.lower() not in STOP and len(w) > 2 and not (start and plain) and w not in out:
            out.append(w)      # a plain word that only starts a sentence ("Rivers", "Update") is not a name
    return out


def title_of(s):
    """The checked hook, led by the subject when the hook leaves it out. Nothing is added that the short does not show."""
    hook = " ".join(s["hook"].split())
    subject = (s.get("place") or s["sources"][0]["publisher"]).split(" (")[0].strip()
    title = hook if not subject or subject.lower() in hook.lower() or len(subject) + len(hook) + 2 > 70 else f"{subject}: {hook}"
    return title + (" #Shorts" if len(title) <= 92 else "")


def keywords(s):
    """Tags: the topic, the source, the names in the headline and the language. YouTube allows 500 characters."""
    pub = s["sources"][0]["publisher"]
    tags = [s["domain"], s.get("group", ""), pub, s.get("place", ""), *named(s["hook"] if s["lang"] == "en" else s["sources"][0].get("title", "")), *TAGS[s["lang"]], "NewsInShorts", "News In Shorts"]
    out = []
    for t in tags:
        t = re.sub(r"[<>,]", "", t or "").strip()
        if t and t.lower() not in {x.lower() for x in out} and len(",".join(out + [t])) <= 480:
            out.append(t)
    return out[:20]


def hashtags(s):
    """#Shorts and four more. Up to three show above the title; more than 60 makes YouTube ignore them all."""
    tag = lambda x: "#" + re.sub(r"\W", "", x.title()) if x else ""
    lang = {"en": "#News", "hi": "#HindiNews", "bn": "#BanglaNews"}[s["lang"]]
    return " ".join(dict.fromkeys(filter(lambda t: len(t) > 2, ["#Shorts", tag(s["domain"]), tag(s["sources"][0]["publisher"].split(" (")[0]), lang, "#NewsInShorts"])))


def metadata(s, privacy):
    if privacy not in ("private", "public", "unlisted"):
        raise ValueError("Invalid visibility")
    lang = s["lang"]
    title = title_of(s)
    if not title or len(title) > 100 or "<" in title or ">" in title:
        raise ValueError("Review title before publishing")
    sources = [f'{x["publisher"]} — {x["url"]}' for x in s["sources"]]
    credits = [f'{p.get("credit", "")} {p["url"]}' for p in s.get("photos", [])]
    lines = (["Paid link. We may earn a commission."] if s.get("paid") else [])
    lines += [s["text"], "", "Watch with the original source: " + SITE + s["id"], "", "Sources", *sources, *credits, "",
              "Original explainers. Sources on screen. Subscribe to News In Shorts https://www.youtube.com/@ainewsinshorts\nVoice by " + ("Emma" if lang == "en" else "Diya") + " · Synthetic narration and AI-assisted summary.", "", hashtags(s)]
    description = "\n".join(lines).replace("<", "").replace(">", "")
    if len(description.encode()) > 5000:
        raise ValueError("Review long description")
    return dict(snippet=dict(title=title, description=description,
                             categoryId={"Explore": "19", "Shop": "26"}.get(s["group"], "25"),
                             defaultLanguage=lang, defaultAudioLanguage=lang,
                             tags=keywords(s)),
                status=dict(privacyStatus=privacy, selfDeclaredMadeForKids=False,
                            containsSyntheticMedia=True),
                paidProductPlacementDetails=dict(hasPaidProductPlacement=bool(s.get("paid"))))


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
            m = re.search(re.escape(SITE) + r"([A-Za-z0-9_-]+)", it["snippet"].get("description", ""))
            if m:
                found.setdefault(m.group(1), it["snippet"]["resourceId"]["videoId"])
        token = page.get("nextPageToken")
        if not token:
            break
    return found


def sync(site, api, privacy, checkpoint, media, feed=None):
    verify(api)
    print("Connected to", HANDLE)
    feed = feed or json.loads((site / "feed.json").read_text())
    have = on_channel(api)
    for s in reversed(feed["shorts"]):
        if s.get("youtube") != "queued":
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
        body = metadata(s, privacy)
        if privacy == "public" and s.get("added", 0) > time.time() + 15 * 60:     # YouTube publishes it at the audience's peak
            body["status"].update(privacyStatus="private", publishAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(s["added"])))
        request = api.videos().insert(part="snippet,status,paidProductPlacementDetails",
                                      body=body, media_body=media(str(path), mimetype="video/mp4", resumable=True),
                                      notifySubscribers=privacy == "public")
        # Persist before the first network write. An ambiguous response needs review.
        s["youtube"] = "sending"
        checkpoint(feed)
        result = request.execute(num_retries=3)
        st = result.get("status", {})
        s["youtube"] = result["id"] if st.get("privacyStatus") == "public" or st.get("publishAt") else "uploaded"
        print(sid, "https://youtube.com/shorts/" + result["id"])
        checkpoint(feed)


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
            if not s.get("youtube") and re.fullmatch(r"[A-Za-z0-9_-]+", s["id"]) and (site / "media" / (s["id"] + ".mp4")).is_file():
                s["youtube"], n = "queued", n + 1
        f.write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
        print(n, "shorts queued for YouTube")
    info = login()
    creds = Credentials.from_authorized_user_info(info, info.get("scopes") or SCOPES)
    if sys.argv[1:] == ["--test"]:                      # one private upload to check the connection; the site is left alone
        feed = json.loads((site / "feed.json").read_text())
        pick = next(s for s in feed["shorts"] if s["lang"] == "en" and not s.get("youtube") and (site / "media" / (s["id"] + ".mp4")).is_file())
        test = dict(shorts=[dict(pick, youtube="queued")])
        sync(site, build("youtube", "v3", credentials=creds), "private", lambda f: None, MediaFileUpload, feed=test)
        print("Test done. The full upload records it and does not send it twice.")
        return

    def checkpoint(feed):
        (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
        subprocess.run(["bash", ".github/put_online.sh", str(site)], check=True)

    sync(site, build("youtube", "v3", credentials=creds),
         os.environ["YT_VISIBILITY"], checkpoint, MediaFileUpload)


if __name__ == "__main__":
    main()
