# NewsInShorts guide

How to publish it, change it and run it yourself.

## Put it online

1. Make the repository **public** (Settings > General > Change visibility).
2. Turn on Pages: Settings > Pages > Deploy from a branch > `gh-pages`, `/ (root)`.
3. Open the Actions tab, choose **New shorts**, and press **Run workflow** for an edition right away. After that it posts 3 to 7 stories a day, each in every language, at irregular times between 7 am and 10 pm India time: the count, the hours and the minutes change every day, at least 2 hours apart. The timer wakes every hour and `newsinshorts/slots.py` decides whether this hour is one of the day's slots (each story is picked for its hour: news first in the morning and evening). Each language then goes out at its own audience's peak: Hindi and Bengali in North and East India's viewing windows (morning, lunch, after work, prime time, late night, India time); English in South India's windows, around UK lunch and early evening, US East Coast lunch and after work, and a global slot when those overlap. The app shows a short from its release time, and YouTube publishes it then as a scheduled video. Each story gets its own accent colour, caption style, title card and music key, and news and tech shorts end on a "Why it matters" line. Each short goes online as soon as it passes its checks, and the app loads new ones when a viewer comes back online. GitHub sometimes starts scheduled jobs late.

For sharper writing, use a larger hosted model: add the secrets `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` for any OpenAI-compatible service. Nothing else changes.

| To change | Edit |
| --- | --- |
| Sources, channels and topics | `config/sources.yaml` |
| Places, dishes and traditions for Explore | `config/explore.yaml` |
| Products, prices and store links for Shop | `config/products.yaml` |
| Festival and season dates | `config/seasons.yaml` |
| How names are spoken | `config/pronounce.yaml`, `config/pronounce_hi.yaml` |
| Publishing times and number of shorts | `.github/workflows/daily.yml` |
| Take a short offline | add its id to `config/removed.txt`, then run the workflow |

**Products and prices.** Add a product to `config/products.yaml` with its maker's page, three facts with exact quotes, and your store links. Amazon and Flipkart don't offer an open price feed, so you type the price and the day you saw it. The short shows both. After 2 days the app switches to "See today's price" by itself, so nobody sees an old price as a current one. If a brand pays you or a link earns commission, set `paid: true` and the short is marked AD.

**Held shorts.** A news short is held when a channel and the official page disagree, or when there is no official page yet. The run's summary says why. Download `held-for-review` from that run and watch it. To publish, run the workflow again with that run's number (from its web address) in *approve_run*. To publish cross-checked news without asking you, add a repository variable `NEWS_AUTO` with the value `1` (Settings > Secrets and variables > Actions > Variables). Disagreements are still held.

## Your own studio

Review, edit and re-render shorts on your computer. You need Python 3.11 or newer, FFmpeg and [Ollama](https://ollama.com).

```bash
pip install -r requirements.txt && playwright install chromium
ollama pull gemma4:e4b && ollama pull translategemma:12b
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=gemma4:e4b LLM_NO_THINK=1 LLM_TRANSLATOR=translategemma:12b LLM_SOURCE_CHARS=5000
export OLLAMA_CONTEXT_LENGTH=12000   # set this for the Ollama app too, then restart it
python -m newsinshorts serve         # open http://localhost:8000
```

Other commands: `check` tests every source, `make <official link>` makes one short, and `render examples/navic/story.json out.mp4` rebuilds a sample. The first render downloads the voice model (about 350 MB).

## Upload to YouTube

For automatic publication follow the [channel setup](YOUTUBE.md). For the separate manual private uploader, run `pip install google-api-python-client google-auth-oauthlib`, save your Google OAuth client as `data/client_secret.json`, then use **Upload as private** on an approved short. Nothing goes public on YouTube until you publish it there.

## Good to know

- Publisher pictures are used only where `images: true` is set, and always with credit. Everything else is a capture of the page being quoted. Check each publisher's terms before adding a source.
- Feeds marked `checked: true` were confirmed live on 20 December 2026. Sites redesign and block robots, so a source can stop working. Each run lists any it could not read.
- News channels appear as a headline with their name, for comparison. Their articles, photos and video are not reproduced. Stories about crimes against private people are left out.
- Explore photographs come from Wikimedia Commons under open licences that allow reuse. The photographer and licence are named on screen and linked under *See the proof*. UNESCO and Wikipedia text is used under CC BY-SA.
- Shop shorts summarise the maker's own claims. They are not hands-on reviews, and the app says so.
- Hindi versions are translated by software, checked for changed numbers and read a second time against the English. Bangla is checked independently. A failed translation is omitted.
- The newest 100 shorts stay online.
- Spotted a mistake? [Open an issue](https://github.com/bibek-cse/NewsInShorts/issues) with the link to the short.

## If it can't be proved, it doesn't run

Every sentence must carry an exact quote from the official page. Software then checks four things:

1. The page belongs to a publisher on the [approved list](config/sources.yaml).
2. The quote is on that page, word for word.
3. Every number in the sentence is in its quote, and something finished is not told as a plan.
4. A second reading, separate from the writing, agrees that the quote supports the sentence.

Sentences that fail are cut. If too few are left, the story is dropped. The check can't catch every misleading phrase, which is why the proof is always one tap away.

The voice is synthetic. The pages are real captures, and the yellow highlight is the only thing added to them.

## How an edition is made

```mermaid
flowchart LR
  A[Official sites] --> C[Write hook and script]
  U[UNESCO, Wikipedia and open photographs] --> C
  N[News channels] --> B[Match reports of one story] --> O{Official page found?}
  O -- yes --> C
  O -- no --> H[Cross-check two channels, hold for a person]
  C --> D{Every line proved?}
  D -- no --> X[Dropped]
  D -- yes --> E[Photograph the real pages]
  E --> F[Voice, camera, captions, score]
  F --> G[Live on the site]
```

The scheduled edition uses a local language model by default, local Kokoro and eSpeak NG narration with optional network speech, Chromium for the pages, and OpenCV with FFmpeg for the film.
- The look of the app lives in `web/site`. After a change, run `cp web/site/* .` and push: the live site updates by itself. The copy in the main folder lets the app open even if Pages is set to `main`, using the shorts from `gh-pages`.

## The scanner and the phone agent

- **Scan for new posts** (`watch.yml`) looks at every site in `config/sources.yaml` every 30 minutes and puts all new posts online together, on the `wire` branch: the headline, a few exact lines, and a picture of the page with the place of each line. It uses no language model. News channels give only their headline and their own feed text.
- The app reads that list when it opens, when it comes back online and every 5 minutes. `agent.js` runs [all-MiniLM-L6-v2](https://huggingface.co/Xenova/all-MiniLM-L6-v2) (Apache 2.0, about 23 MB, kept by the browser) on the phone. It picks the lines, and finds channels that report the same event. It never writes text. On mobile data or with Data Saver on, a simple word match does the picking unless the viewer switches the model on under More.
- A phone browser may not read other websites directly, so the scan itself runs on GitHub.
