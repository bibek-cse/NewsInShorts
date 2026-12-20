# Connect @ainewsinshorts

The public website and YouTube use the same 720 × 1280 MP4. The New shorts workflow checks the feed after deployment, including manually approved stories. It skips old videos, held drafts and personalised browser-only headlines. The separate manual uploader still uploads privately.

## One-time setup

1. In [Google Cloud](https://console.cloud.google.com/apis/library/youtube.googleapis.com), enable YouTube Data API v3, configure OAuth consent and create a **Desktop app** client. Download it into the cloned repository as `data/client_secret.json`. The data directory is ignored by Git. Never paste these files into chat or commit them.
2. In a terminal on a computer with a browser, run the commands below from the repository. Sign in as **@ainewsinshorts**. The helper requests upload and read-only access and checks the channel ID against the handle. Use GitHub CLI signed in to an account that manages repository secrets.

```sh
python -m pip install google-api-python-client google-auth-oauthlib
python -m newsinshorts.mirror authorize
gh secret set YOUTUBE_OAUTH --repo bibek-cse/NewsInShorts < data/mirror.json
gh variable set YT_VISIBILITY --repo bibek-cse/NewsInShorts --body private
```

3. Check the next scheduled edition in [Actions](https://github.com/bibek-cse/NewsInShorts/actions/workflows/daily.yml) and watch the private test in Studio. For automatic public releases run `gh variable set YT_VISIBILITY --repo bibek-cse/NewsInShorts --body public`. Existing private uploads stay private. Remove the variable to pause. The [Actions settings](https://github.com/bibek-cse/NewsInShorts/settings/secrets/actions) also accept the JSON as a secret and visibility as a variable. Google may restrict unverified API projects to private uploads. See [videos.insert](https://developers.google.com/youtube/v3/docs/videos/insert). OAuth testing credentials may expire and require reauthorization.
4. In [YouTube Studio](https://studio.youtube.com/) open Customization → Profile. Choose [the logo](../icon.png) and [channel banner](img/youtube.jpg), check mobile cropping and publish. The website poster is also the opening frame. Use the YouTube mobile Shorts thumbnail editor to select that frame.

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
