# Connect @ainewsinshorts

The public website and YouTube use the same 720 × 1280 MP4. The New shorts workflow checks the feed after deployment, including manually approved stories. It skips old videos, held drafts and personalised browser-only headlines. The manual workflow defaults to private.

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

## Automatic schedule

After every edition, waiting reels are uploaded, each with its own public time. YouTube releases them by itself. The rules are in `slots.next_release` and `performance.choose`:

- Hindi and Bengali go out in North and East India's peak windows. English goes out in South India's, the UK's, the US East Coast's and a global window. The minute is random inside the window.
- World news, and any story that several outlets report, takes the first free time (after 06:00 IST for Hindi and Bengali) instead of waiting for a peak.
- At most 5 public Shorts per India day, at least 2¼ hours apart, planned no more than 16 hours ahead. Every story still goes in the app. To change this, edit `PER_DAY` and `APART` in `newsinshorts/slots.py`.
- YouTube also has its own daily upload limit for each channel, and it is lower for new channels. When it is reached, the waiting reels stay in the queue and the next run tries again. [Advanced features](https://support.google.com/youtube/answer/9891124) raise the limit.
- The daily mix is two lessons or rankings, one GitHub tool, one AI story and one world story. A story goes up in one language; see [GROWTH.md](GROWTH.md). After that, the language that went out least lately goes first.
- Only reels in the current full-screen style, with a verified source date within seven days, qualify. Older ones stay on the website. Run New shorts with **remake** to make them again; they then qualify too.

Set the repository variable YT_VISIBILITY to `off` to stop new uploads, `private` for private uploads, or `public` (the default) for scheduled releases. YT_TRIAL_END is an optional ISO end date; empty means no end. Change releases that are already scheduled in YouTube Studio. Leave the manual bulk action alone unless you intend to send the entire backlog. Indian trending searches only influence ordering. They never become claims or tags.

Public like and view counts are sampled on the first edition in the 24–48 hour and 168–192 hour windows. The feed records the actual sample age in hours. Seven-day performance affects topic and title selection after at least three qualifying videos per group with at least 100 views each. This is an observational comparison. Public counts cannot measure swipe rate.

Optional settings
- YT_ANALYTICS_OAUTH is a separate authorized-user JSON **secret** with youtube.readonly and yt-analytics.readonly. Enable YouTube Analytics API for that client. The existing device login continues working without this extra grant. Private retention data stays in memory. The 28-day report uses average percentage viewed for ranking when enough videos qualify.
- YT_PLAYLISTS is a repository variable mapping topic or group to existing channel playlist IDs, e.g. `{"AI":"PL..."}`. With the variable unset, the daily workflow looks for a unique exact match per section: AI & Technology Explained | NewsInShorts, World Affairs | NewsInShorts and Trending on GitHub | NewsInShorts. Create those three playlists on the channel to use them. Set the variable to {} to disable this.
- See [YouTube API revision history](https://developers.google.com/youtube/data/revision_history) for current upload policy.

## Publishing checks

The feed only queues new entries while visibility is configured. Before uploading, the workflow saves a sending marker on gh-pages. If interrupted, check Studio before changing that marker in feed.json. Set it to the confirmed YouTube ID for a public upload, uploaded for a private video, or queued only if no upload exists. Run the next edition after the change. Feed retention is 100 entries. YouTube removals and corrections are separate from website removals.

Use a specific, verified headline that makes viewers want the explanation. Answer it immediately, show the source, then explain the consequence. Keep qualifiers and credit the source. Examples of question-led titles include this [BBC News Short](https://www.youtube.com/watch?v=pmuwkS9KCzE) and [Prashant Dhawan explainer](https://www.youtube.com/watch?v=DdiW06O41kU). The generated title uses the checked hook so metadata does not introduce a new claim.

Videos credit the presenter by name. The description says that the narration is synthetic, and each upload is marked as altered or synthetic content. In this repository, narration text goes to Microsoft online speech: Emma Multilingual (English), Swara (Hindi) or Tanishaa (Bengali). To try another English voice, set NIS_VOICE in the workflow, for example `en-US-AndrewMultilingualNeural`. Set NIS_ONLINE_SPEECH to 0 in Actions variables to use only local speech. Forks default to offline. If a voice fails after a retry, the entire story uses local Kokoro for English or Hindi, or eSpeak NG for Bengali. The channel does not copy or clone the voice of a real presenter.

The weekly long video is described in [WEEKLY.md](WEEKLY.md).

## Footage

Backgrounds come from `config/library.yaml`: Wikimedia Commons photographs (CC0, public domain or CC BY) that were checked by eye. `newsinshorts/broll.py` matches places to the countries and cities a line names, and the writer model picks the other scenes from the list. `newsinshorts/depth.py` estimates how far each part of a photograph is, so the camera can glide through it. Credits appear on screen as File footage, on the site and in the video description.

With a free `PEXELS_API_KEY`, `PIXABAY_API_KEY` or `COVERR_API_KEY` secret, moving clips are searched first for the general scenes. Each clip is checked for blank frames, title slides, close-up faces and frozen pictures.

To add pictures, edit the scenes in `tools/candidates.py`, run it, choose from the contact sheets and add the file name and credit to the library.

Do not add footage from TV channels or other creators: it leads to copyright claims.
