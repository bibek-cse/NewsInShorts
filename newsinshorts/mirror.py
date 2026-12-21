"""Publish new, already-public feed MP4s to the verified channel."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HANDLE = "@ainewsinshorts"
SITE = "https://bibek-cse.github.io/NewsInShorts/#"
SCOPES = ["https://www.googleapis.com/auth/youtube." + s for s in ("upload", "readonly")]


def verify(api):
    def channels(**params):
        return {c["id"] for c in api.channels().list(part="id", **params).execute()["items"]}
    expected = channels(forHandle=HANDLE)
    if len(expected) != 1 or expected != channels(mine=True):
        raise RuntimeError("Sign in to " + HANDLE + " only")


def metadata(s, privacy):
    if privacy not in ("private", "public", "unlisted"):
        raise ValueError("Invalid visibility")
    lang = s["lang"]
    label = {"en": "English", "hi": "हिन्दी", "bn": "বাংলা"}[lang]
    title = " ".join(s["hook"].split())
    suffix = f" | {label} #Shorts"
    if len(title + suffix) > 100:
        suffix = ""
    if not title or len(title) > 100 or "<" in title or ">" in title:
        raise ValueError("Review title before publishing")
    sources = [f'{x["publisher"]} — {x["url"]}' for x in s["sources"]]
    credits = [f'{p.get("credit", "")} {p["url"]}' for p in s.get("photos", [])]
    lines = (["Paid link. We may earn a commission."] if s.get("paid") else [])
    lines += [s["text"], SITE + s["id"], "Sources", *sources, *credits,
              "Original explainers. Sources on screen. Subscribe to News In Shorts https://www.youtube.com/@ainewsinshorts\nVoice by Diya · Synthetic narration and AI-assisted summary.", "#Shorts #NewsInShorts"]
    description = "\n".join(lines).replace("<", "").replace(">", "")
    if len(description.encode()) > 5000:
        raise ValueError("Review long description")
    return dict(snippet=dict(title=title + suffix, description=description,
                             categoryId={"Explore": "19", "Shop": "26"}.get(s["group"], "25"),
                             defaultLanguage=lang, defaultAudioLanguage=lang,
                             tags=[s["domain"], label, "NewsInShorts"]),
                status=dict(privacyStatus=privacy, selfDeclaredMadeForKids=False,
                            containsSyntheticMedia=True),
                paidProductPlacementDetails=dict(hasPaidProductPlacement=bool(s.get("paid"))))


def sync(site, api, privacy, checkpoint, media):
    verify(api)
    feed = json.loads((site / "feed.json").read_text())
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
        body = metadata(s, privacy)
        request = api.videos().insert(part="snippet,status,paidProductPlacementDetails",
                                      body=body, media_body=media(str(path), mimetype="video/mp4", resumable=True),
                                      notifySubscribers=False)
        # Persist before the first network write. An ambiguous response needs review.
        s["youtube"] = "sending"
        checkpoint(feed)
        result = request.execute(num_retries=3)
        s["youtube"] = result["id"] if result.get("status", {}).get("privacyStatus") == "public" else "uploaded"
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
    creds = Credentials.from_authorized_user_info(json.loads(os.environ["YOUTUBE_OAUTH"]), SCOPES)

    def checkpoint(feed):
        (site / "feed.json").write_text(json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
        subprocess.run(["bash", ".github/put_online.sh", str(site)], check=True)

    sync(site, build("youtube", "v3", credentials=creds),
         os.environ["YT_VISIBILITY"], checkpoint, MediaFileUpload)


if __name__ == "__main__":
    main()
