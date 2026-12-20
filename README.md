<p align="center"><a href="https://bibek-cse.github.io/NewsInShorts/"><img src="docs/img/banner.jpg" alt="NewsInShorts: the news in under a minute, the proof on screen" width="100%"></a></p>

<h1 align="center">The news in under a minute. The proof on screen.</h1>

<p align="center"><b><a href="https://bibek-cse.github.io/NewsInShorts/">▶ Watch today's shorts</a></b><br>English and हिन्दी · Free · Installs from Chrome, no app store</p>

Most short news asks you to trust the person talking. NewsInShorts shows you the page.

Each short opens with one line worth stopping for. Then it takes you to the original announcement from ISRO, NASA, RBI or another official source, and a highlighter runs across the exact sentence the story rests on. Thirty seconds later you know what happened and where it came from.

<p align="center"><img src="docs/img/preview.gif" alt="A short opening on a rocket launch, then highlighting a sentence on the ISRO website" width="270"></p>

## Why people keep swiping

- **Straight from the source.** Space agencies, central banks, UNESCO and research labs. No rewrites of rewrites.
- **You can check it.** Tap *See the proof* on any short for the exact quotes and links to the original pages.
- **It looks like a documentary.** Slow camera moves, a natural voice, an original score and clear captions.
- **It's always fresh.** New editions arrive morning, noon and evening, with something from each group.
- **English and Hindi.** One tap switches language. A warm female voice reads both.
- **Made for your phone.** Swipe up for the next story, pick your topics, share in one tap. Chrome offers to install it on your first visit, and then it opens like any app.

<p align="center"><img src="docs/img/frames.jpg" alt="Four frames: a hook, a highlighted ISRO page, a highlighted NASA quote, and the Milky Way" width="100%"></p>

## Four tabs, one habit

| | What you get | How it looks |
| --- | --- | --- |
| **Tech** | AI, science, space, defence, technology and cybersecurity | One sharp hook, then a highlighter on the original announcement |
| **Explore** | Places, nature, culture and food, from Hampi and the Sundarbans to biryani and Baul music | Full-screen photography, calm serif titles and a warm score |
| **News** | World, India, economy and health | Headlines from different channels side by side, then what the official record says. No official page yet? Every line must be backed by two channels |
| **Shop** | Products picked for the festival or season, from Diwali and Durga Puja to summer and New Year | Big counted specs, the maker's own words, then store price tags |

**When a channel and the record disagree,** the short puts both figures on screen with the exact quotes. Those shorts, and stories with no official page yet, don't go out until a person has watched them and agreed.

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

It all runs on free, open tools inside GitHub Actions: a local language model, Kokoro for the voice, Chromium for the pages, and OpenCV with FFmpeg for the film.

---

## Run your own

### Put it online

1. Make the repository **public** (Settings > General > Change visibility).
2. Turn on Pages: Settings > Pages > Deploy from a branch > `gh-pages`, `/ (root)`.
3. Open the Actions tab, choose **New shorts**, and press **Run workflow** for an edition right away. After that it runs at about 6:17 am, 12:17 pm and 6:17 pm India time. GitHub sometimes starts scheduled jobs late.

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

### Your own studio

Review, edit and re-render shorts on your computer. You need Python 3.11 or newer, FFmpeg and [Ollama](https://ollama.com).

```bash
pip install -r requirements.txt && playwright install chromium
ollama pull qwen2.5:7b
export LLM_BASE_URL=http://localhost:11434/v1 LLM_MODEL=qwen2.5:7b LLM_SOURCE_CHARS=5000
export OLLAMA_CONTEXT_LENGTH=12000   # set this for the Ollama app too, then restart it
python -m newsinshorts serve         # open http://localhost:8000
```

Other commands: `check` tests every source, `make <official link>` makes one short, and `render examples/navic/story.json out.mp4` rebuilds a sample. The first render downloads the voice model (about 350 MB).

### Upload to YouTube

Optional, and not yet tested against a live channel. Run `pip install google-api-python-client google-auth-oauthlib`, save your Google OAuth client as `data/client_secret.json`, then use **Upload as private** on an approved short. Nothing goes public on YouTube until you publish it there.

## Good to know

- Publisher pictures are used only where `images: true` is set, and always with credit. Everything else is a capture of the page being quoted. Check each publisher's terms before adding a source.
- Feeds marked `checked: true` were confirmed live on 20 December 2026. Sites redesign and block robots, so a source can stop working. Each run lists any it could not read.
- News channels appear as a headline with their name, for comparison. Their articles, photos and video are not reproduced. Stories about crimes against private people are left out.
- Explore photographs come from Wikimedia Commons under open licences that allow reuse. The photographer and licence are named on screen and linked under *See the proof*. UNESCO and Wikipedia text is used under CC BY-SA.
- Shop shorts summarise the maker's own claims. They are not hands-on reviews, and the app says so.
- Hindi versions are translated by software, checked for changed numbers and read a second time against the English. If that fails, only the English short is published.
- The newest 100 shorts stay online.
- Spotted a mistake? [Open an issue](https://github.com/bibek-cse/NewsInShorts/issues) with the link to the short.

NewsInShorts is an independent project. It is not affiliated with the Inshorts app or with any publisher shown.
