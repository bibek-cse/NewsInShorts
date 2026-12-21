"""Connect YouTube with Google's TV-style sign-in: run the Connect YouTube workflow, open google.com/device,
type the short code and allow. No token is copied by hand.

The refresh token is stored encrypted on the yt-login branch. The key comes from the YT_CLIENT_SECRET repository
secret, and the token is useless without that secret anyway."""
import base64, hashlib, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from . import ROOT

SCOPE = "https://www.googleapis.com/auth/youtube"          # the device flow allows this scope, which covers uploads
BRANCH, FILE = "yt-login", "youtube-login.enc"


def client_id():
    return json.loads((ROOT / "config" / "youtube.json").read_text())["client_id"]


def _box(secret):
    from cryptography.fernet import Fernet
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("newsinshorts|" + secret).encode()).digest()))


def seal(refresh_token, secret):
    return _box(secret).encrypt(refresh_token.encode())


def unseal(blob, secret):
    return _box(secret).decrypt(blob).decode()


def publish(files, message):
    """Replace the yt-login branch with these files (name: bytes)."""
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]
    with tempfile.TemporaryDirectory() as d:
        for name, data in files.items():
            Path(d, name).write_bytes(data)
        run = lambda *a: subprocess.run(a, cwd=d, check=True, capture_output=True)
        run("git", "init", "-q", "-b", BRANCH)
        run("git", "add", "-A")
        run("git", "-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-qm", message)
        run("git", "push", "-qf", f"https://x-access-token:{token}@github.com/{repo}", BRANCH)


def main():
    import requests
    secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    if not secret:
        sys.exit("::error::Add the YT_CLIENT_SECRET repository secret first (docs/YOUTUBE.md)")
    cid = client_id()
    r = requests.post("https://oauth2.googleapis.com/device/code", data=dict(client_id=cid, scope=SCOPE), timeout=30)
    if r.status_code != 200:
        sys.exit(f"::error::Google refused the sign-in request ({r.status_code}): {r.text[:300]}")
    d = r.json()
    url, code = d.get("verification_url", "https://www.google.com/device"), d["user_code"]
    line = f"Open {url} and type the code  {code}  then choose @ainewsinshorts and allow."
    print("\n" + "=" * 60 + f"\n{line}\n" + "=" * 60 + "\n", flush=True)
    publish({"CODE.txt": (line + "\n").encode()}, "Waiting for YouTube sign-in")
    stop, wait = time.time() + min(int(d.get("expires_in", 1800)), 1500), int(d.get("interval", 5))
    while time.time() < stop:
        time.sleep(wait)
        t = requests.post("https://oauth2.googleapis.com/token", timeout=30, data=dict(
            client_id=cid, client_secret=secret, device_code=d["device_code"],
            grant_type="urn:ietf:params:oauth:grant-type:device_code")).json()
        if "refresh_token" in t:
            break
        err = t.get("error")
        if err == "slow_down":
            wait += 5
        elif err != "authorization_pending":
            publish({"CODE.txt": f"Sign-in failed: {err}. Run Connect YouTube again.\n".encode()}, "YouTube sign-in failed")
            sys.exit(f"::error::Sign-in failed: {err} {t.get('error_description', '')}")
    else:
        publish({"CODE.txt": b"The code expired. Run Connect YouTube again.\n"}, "YouTube sign-in expired")
        sys.exit("::error::The code expired before it was used. Run the workflow again.")
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from .mirror import verify, HANDLE
    creds = Credentials(None, refresh_token=t["refresh_token"], token_uri="https://oauth2.googleapis.com/token",
                        client_id=cid, client_secret=secret, scopes=[SCOPE])
    verify(build("youtube", "v3", credentials=creds))          # refuses any channel but @ainewsinshorts
    publish({FILE: seal(t["refresh_token"], secret), "CODE.txt": f"Connected to {HANDLE}.\n".encode()}, "YouTube connected")
    print(f"Connected to {HANDLE}. Uploads can start.")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text(f"## Connected to {HANDLE}\n\nRun **Upload to YouTube** (tick test) to send a first short.\n")


if __name__ == "__main__":
    main()
