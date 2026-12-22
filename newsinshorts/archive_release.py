"""One-off archive update. Stage replacements privately and retain every original."""
import json
import hashlib
import time
import sys
from pathlib import Path
from . import mirror

IDS = [
    "how-we-built-intelligent-ui-in-chatgpt-44630e",
    "how-we-built-intelligent-ui-in-chatgpt-44630e-hi",
    "how-we-built-intelligent-ui-in-chatgpt-44630e-bn",
    "durga-puja-2c5c90",
    "durga-puja-2c5c90-hi",
    "durga-puja-2c5c90-bn",
    "living-root-bridge-33beaa",
    "living-root-bridge-33beaa-hi",
    "federal-reserve-board-invites-comment-on-13eb67",
    "federal-reserve-board-invites-comment-on-13eb67-bn",
    "federal-reserve-board-invites-comment-on-13eb67-hi",
    "navic-is-back",
    "navic-is-back-hi",
    "300-million-stars",
    "300-million-stars-hi"
]
UPLOADED = [IDS[0]]  # Only the verified ChatGPT release remains in the AI edition.
ORIGINAL = "tzD56ky6HoM"
MARK = "Diya narration edition · December 2026"
ROOT = Path("public")
FEED = ROOT/"feed.json"


def update_site(feed, stories):
    for sid in IDS:
        target = ROOT/"media"/(sid+".mp4")
        old = json.loads(Path("dub",sid+".json").read_text())
        replacement = Path("finished",sid+".mp4")
        if target.read_bytes() != replacement.read_bytes():
            if hashlib.sha256(target.read_bytes()).hexdigest() != old["source"]:
                raise RuntimeError("Website media changed since preparation: "+sid)
            target.write_bytes(replacement.read_bytes())
        stories[sid]["narration"] = "Diya"
    feed["updated"] = int(time.time())
    FEED.write_text(json.dumps(feed,ensure_ascii=False,separators=(",",":")))


def videos(api,ids):
    return {v["id"]:v for v in api.videos().list(part="snippet,status",id=",".join(ids)).execute()["items"]}


def visibility(api,vid,desired):
    status = videos(api,[vid])[vid]["status"]
    if status["privacyStatus"] == desired:
        return
    body = {k:status[k] for k in ("license","embeddable","publicStatsViewable","selfDeclaredMadeForKids","containsSyntheticMedia") if k in status}
    body["privacyStatus"] = desired
    api.videos().update(part="status",body={"id":vid,"status":body}).execute()
    if videos(api,[vid])[vid]["status"]["privacyStatus"] != desired:
        raise RuntimeError("Visibility verification failed")


def youtube(feed,stories):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from .performance import playlist
    info = mirror.login()
    api = build("youtube","v3",credentials=Credentials.from_authorized_user_info(info,info.get("scopes") or mirror.SCOPES))
    mirror.verify(api)
    up = api.channels().list(mine=True,part="contentDetails").execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    items = api.playlistItems().list(part="contentDetails",playlistId=up,maxResults=50).execute()["items"]
    inventory = videos(api,[i["contentDetails"]["videoId"] for i in items])
    prior, fresh = {}, {}
    for vid, video in inventory.items():
        desc = video["snippet"]["description"]
        for sid in UPLOADED:
            if mirror.SITE+sid in desc.split():
                group = fresh if MARK in desc else prior
                if sid in group:
                    raise RuntimeError("Ambiguous upload: "+sid)
                group[sid] = vid
    print("Matched originals",len(prior),"existing replacements",len(fresh),flush=True)
    if prior.get(IDS[0])!=ORIGINAL or set(prior)!=set(UPLOADED):
        raise RuntimeError("Original channel inventory changed")
    for sid in UPLOADED[1:]:
        if inventory[prior[sid]]["status"]["privacyStatus"]!="private":
            raise RuntimeError("Original privacy changed")
    from googleapiclient.errors import HttpError
    if IDS[0] not in fresh:
        raise RuntimeError("Expected the already staged ChatGPT Short")
    new = fresh[IDS[0]]
    if sys.argv[1]=="switch":
        info = inventory[new]
        if info["status"]["uploadStatus"] != "processed":
            raise RuntimeError("Replacement not processed")
        visibility(api,new,"public")
        print("Confirmed public",new,flush=True)
        visibility(api,ORIGINAL,"unlisted")
        print("Confirmed previous unlisted",flush=True)
        stories[IDS[0]]["youtube"] = new
        stories[IDS[0]]["youtubeNarration"] = "Diya"
        stories[IDS[0]].pop("ytSamples",None)
        FEED.write_text(json.dumps(feed,ensure_ascii=False,separators=(",",":")))
        try:
            playlist(api,stories[IDS[0]],new)
        except Exception:
            print("Check playlist separately")
        return
    if sys.argv[1] != "private":
        raise ValueError("Unknown task")
    for sid in UPLOADED[1:]:
        assert stories[sid].get("narration") == "Diya"
        if stories[sid].get("youtubeNarration") == "Diya" and sid not in fresh:
            raise RuntimeError("Previously verified replacement missing. Check Studio")
    for sid in UPLOADED[1:]:
        if sid in fresh:
            continue
        body = mirror.metadata(stories[sid],"private")
        snippet = body["snippet"]
        desc = snippet["description"].replace("NewsInShorts · Synthetic narration","NewsInShorts · Voice by Diya · Synthetic narration")
        snippet["description"] = desc+"\n\n"+MARK
        media = MediaFileUpload(str(ROOT/"media"/(sid+".mp4")),mimetype="video/mp4",resumable=True)
        try:
            result = api.videos().insert(part="snippet,status,paidProductPlacementDetails",body=body,
                                      media_body=media,notifySubscribers=False).execute(num_retries=3)
        except HttpError as exc:
            if b"uploadLimitExceeded" in exc.content:
                print("::warning::YouTube upload limit reached. Retaining completed private uploads.")
                break
            raise
        fresh[sid] = result["id"]
        print("Staged private",sid,flush=True)
    for attempt in range(60):
        current = videos(api,list(fresh.values()))
        states = [v["status"]["uploadStatus"] for v in current.values()]
        print("Processed",states.count("processed"),"of",len(fresh),flush=True)
        if any(x in ("failed","rejected","deleted") for x in states):
            raise RuntimeError("Check upload in Studio")
        if states.count("processed") == len(fresh):
            break
        time.sleep(10)
    else:
        raise RuntimeError("Processing pending")
    for sid in UPLOADED[1:]:
        if sid in fresh:
            assert current[fresh[sid]]["status"]["privacyStatus"] == "private"
            stories[sid]["youtubeNarration"] = "Diya"
    print("Confirmed private replacements",len(fresh)-1,flush=True)
    FEED.write_text(json.dumps(feed,ensure_ascii=False,separators=(",",":")))


if __name__ == "__main__":
    feed = json.loads(FEED.read_text())
    stories = {s["id"]:s for s in feed["shorts"]}
    if sys.argv[1]=="site":
        update_site(feed,stories)
    elif sys.argv[1] in ("switch","private"):
        youtube(feed,stories)
