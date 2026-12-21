# Connect @ainewsinshorts

The public website and YouTube use the same 720 × 1280 MP4. The New shorts workflow checks the feed after deployment, including manually approved stories. It skips old videos, held drafts and personalised browser-only headlines. The separate manual uploader still uploads privately.

## Connect the channel (5 minutes, from a phone)

The Google project, consent screen and the **NewsInShorts connect (TV)** sign-in client are already set up.

1. Open [the TV client](https://console.cloud.google.com/auth/clients/132252089383-r4mkhojv866gf6mrf7kmcsansl30d5hd.apps.googleusercontent.com?project=newsinshorts-518403), tap **ⓘ** (top right), then **+ Add secret** and copy the new `GOCSPX-…` code.
2. [Add a repository secret](https://github.com/bibek-cse/NewsInShorts/settings/secrets/actions/new) named `YT_CLIENT_SECRET` with that code.
3. Run [Actions → Connect YouTube](https://github.com/bibek-cse/NewsInShorts/actions/workflows/connect.yml). Its log shows a short code. Open [google.com/device](https://www.google.com/device), type it, choose **@ainewsinshorts** and allow (tap Advanced → Go to News In Shorts at the unverified-app warning).
4. Run [Actions → Upload to YouTube](https://github.com/bibek-cse/NewsInShorts/actions/workflows/youtube.yml) with **test** ticked to send one private short.

The login is stored encrypted on the `yt-login` branch; it only works together with the `YT_CLIENT_SECRET` secret. To disconnect, delete that secret or remove access at [Google account permissions](https://myaccount.google.com/permissions).

## Other ways to connect

Only you can do these steps: they sign in to your Google account and grant access to your channel. Never paste the keys into a chat, an issue or a file.

1. **Make the API project.** Open [Google Cloud](https://console.cloud.google.com/projectcreate), signed in as the Google account that owns **@ainewsinshorts**. Create a project named `NewsInShorts`, then open [YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com) and press **Enable**.
2. **Consent screen.** Open [Google Auth Platform → Branding](https://console.cloud.google.com/auth/branding) and fill the app name `News In Shorts`, your email for support and contact. Under **Audience** choose **External**, then press **Publish app** so it is *In production*. In testing mode the login expires after 7 days.
3. **Client keys.** Open [Clients → Create client](https://console.cloud.google.com/auth/clients/create). Type: **Web application**. Under *Authorized redirect URIs* add `https://developers.google.com/oauthplayground` and press **Create**. Keep the window with the **Client ID** and **Client secret** open.
4. **Get the login.** Open the [OAuth Playground](https://developers.google.com/oauthplayground). Tap the gear ⚙ (top right), tick **Use your own OAuth credentials**, and enter the Client ID and secret. In *Step 1* type both scopes on their own line and press **Authorize APIs**:
   `https://www.googleapis.com/auth/youtube.upload`
   `https://www.googleapis.com/auth/youtube.readonly`
   Choose the **@ainewsinshorts** channel. Google warns that the app is unverified: tap **Advanced → Go to News In Shorts** (it is your own app) and allow. In *Step 2* press **Exchange authorization code for tokens** and copy the **Refresh token**.
5. **Give it to GitHub.** Open the repository's [Actions secrets](https://github.com/bibek-cse/NewsInShorts/settings/secrets/actions) and add three repository secrets: `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN`.
6. **First upload.** Open [Actions → Upload to YouTube](https://github.com/bibek-cse/NewsInShorts/actions/workflows/youtube.yml), press **Run workflow**, keep **private**, and run. It checks that the login belongs to @ainewsinshorts, then sends every published short. Watch them in [YouTube Studio](https://studio.youtube.com/).

From then on it is automatic: every new short is uploaded right after it is made, privately until you choose otherwise. When you are happy, add the repository variable `YT_VISIBILITY` = `public` under [Actions variables](https://github.com/bibek-cse/NewsInShorts/settings/variables/actions). Public shorts are then scheduled on YouTube for their audience's peak time. Set it to `private` to pause public releases.

**Public uploads need Google's audit.** Videos uploaded through the API by an unverified project created after 28 July 2020 are locked to private until the project passes [Google's API audit](https://support.google.com/youtube/contact/yt_api_form). Apply once the private uploads look right. Until then you can make videos public by hand in Studio.

Quota: a project may upload about 100 videos a day through the API, well above the 3 to 7 stories a day (each in two or three languages).

Prefer a computer? Create a **Desktop app** client instead, save it as `data/client_secret.json`, then run `python -m newsinshorts.mirror authorize` and `gh secret set YOUTUBE_OAUTH --repo bibek-cse/NewsInShorts < data/mirror.json`.

**Channel look.** In [YouTube Studio](https://studio.youtube.com/) open Customization → Profile. Choose [the logo](../icon.png) and [channel banner](img/youtube.jpg), check mobile cropping and publish. The website poster is also the opening frame. Use the YouTube mobile Shorts thumbnail editor to select that frame.

## Publishing checks

The feed only queues new entries while visibility is configured. Before uploading, the workflow saves a sending marker on gh-pages. If interrupted, check Studio before changing that marker in feed.json. Set it to the confirmed YouTube ID for a public upload, uploaded for a private video, or queued only if no upload exists. Run the next edition after the change. Feed retention is 100 entries. YouTube removals and corrections are separate from website removals.

Use a specific, verified headline that makes viewers want the explanation. Answer it immediately, show the source, then explain the consequence. Keep qualifiers and credit the source. Examples of question-led titles include this [BBC News Short](https://www.youtube.com/watch?v=pmuwkS9KCzE) and [Prashant Dhawan explainer](https://www.youtube.com/watch?v=DdiW06O41kU). The generated title uses the checked hook so metadata does not introduce a new claim.

Scheduled narration defaults to local Kokoro female voices in English and Hindi and a female eSpeak NG voice for Bengali. Install espeak-ng for local Bengali rendering. Its sound is more mechanical than the neural option.

Only set the repository variable `NIS_ONLINE_SPEECH=1` if you approve external processing. Network speech sends the script to Microsoft's online speech service via edge-tts. It uses Indian female voices with a changing rate and pauses. English and Hindi can fall back to local Kokoro. Bengali retries with a Bangladesh voice and skips the edition if both fail. Set NIS_BANGLA=0 to disable Bengali. Device-generated headlines use the voices available on the viewer's phone.


## Documentary footage and sound

The renderer matches the story title and sources against the reviewed clips in [the catalogue](../config/footage.yaml). The clips play silently under the opening and the original evidence pages. They are illustrative views, with their own credits. Source photos remain on their original beats. Paid and shopping stories keep their product visuals.

For a named Explore subject or a supported concrete keyword the pipeline can also try Wikimedia Commons. It requires a matching video title, public domain or CC0 metadata, no declared restrictions and a bounded download. Metadata alone cannot establish what the camera recorded. Review new matches before relying on them as evidence. A miss keeps the existing photographs or source captures.

To add a cleared clip, place a short silent MP4 in both the project root and web/site. Add its specific phrases, filename, credit, source URL and terms to config/footage.yaml. Keep the matching web entry in the clips array of both index files in sync. Use unique subject phrases. Do not pass footage off as a recording of the reported event.

The two featured English web stories use timed female narration mixes. Other instant stories prefer a matching female voice on the device and use the available system voice if needed. Existing uploaded MP4s retain their original audio.
