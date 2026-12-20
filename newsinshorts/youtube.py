"""Optional upload of an approved short. Uploads as PRIVATE; you make it public in YouTube Studio.
Needs: pip install google-api-python-client google-auth-oauthlib, and an OAuth client file from
Google Cloud (YouTube Data API v3 enabled) saved as data/client_secret.json."""
import json
from . import DATA, db
from .pipeline import folder

SCOPE = ["https://www.googleapis.com/auth/youtube.upload"]


def service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build
    tok = DATA / "youtube_token.json"
    cr = Credentials.from_authorized_user_file(str(tok), SCOPE) if tok.exists() else None
    if cr and cr.expired and cr.refresh_token:
        cr.refresh(Request())
    if not cr or not cr.valid:
        cr = InstalledAppFlow.from_client_secrets_file(str(DATA / "client_secret.json"), SCOPE).run_local_server(port=0)
    tok.write_text(cr.to_json())
    tok.chmod(0o600)
    return build("youtube", "v3", credentials=cr)


def upload(sid):
    from googleapiclient.http import MediaFileUpload
    row = db.shorts(sid)
    if not row or row[0]["status"] != "approved":
        raise ValueError("Only approved shorts can be uploaded")
    if row[0]["published_url"]:
        raise ValueError("Already uploaded: " + row[0]["published_url"])
    m = json.loads((folder(sid) / "meta.json").read_text(encoding="utf-8"))
    body = dict(snippet=dict(title=m["title"], description=m["description"][:4900], tags=m["tags"], categoryId="25"),
                status=dict(privacyStatus="private", selfDeclaredMadeForKids=False))
    r = service().videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(folder(sid) / "video.mp4"), resumable=True)).execute()
    url = f"https://youtube.com/shorts/{r['id']}"
    db.update(sid, published_url=url)
    return url
