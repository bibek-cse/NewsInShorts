# NewsInShorts • Global News and AI News in short videos

[Watch the reels](https://bibek-cse.github.io/NewsInShorts/) · [Hindi example](https://bibek-cse.github.io/NewsInShorts/#gpt-ada-cosmic-expansion-hi) · [YouTube](https://www.youtube.com/@ainewsinshorts)

Swipe through short, sourced reels in two parts.

- **Global News**: world affairs, the USA, India, Japan, Russia, the UK and France, conflict, economy, climate, and sport from cricket and football to chess. Official bodies first; a story from news outlets needs at least two of them.
- **AI News**: the labs, the technology press, new papers, chips and what each country works on, trending GitHub projects, and two series of our own:
  - **How it works**: one thing explained at a time, from ChatGPT to chip factories, jet engines and MRI scanners. The subjects are in [config/learn.yaml](config/learn.yaml).
  - **Best AI models**: once a week, or when a new model takes the lead, from the open [Arena data](https://huggingface.co/datasets/lmarena-ai/leaderboard-dataset). Code writes this one; no language model touches a rank.

[![Reel player showing the GPT-Ada explainer and the next four stories](docs/img/ai-feed.jpg)](https://bibek-cse.github.io/NewsInShorts/)

## Watch

Two tabs, Global News and AI News, show every reel of that part, with topics below them. The grid button shows the same stories as picture posts. The reel keeps its own bordered 9:16 frame on phones, foldables, tablets, laptops and large screens, and no control covers the video.

Swipe up for the next reel. Tap the picture to pause or play. Use **Source** to read the quoted passages and open the publisher’s page. **Save** remembers a story on your device. **Share** copies or shares a direct link. The MP4 button downloads a rendered video. Use the menu to change your preferred language.

On desktop, the arrow keys move between stories. Space or K toggles playback and M controls sound. Autoplay starts muted. The player loads the active video and keeps nearby posters ready.

## How the reels make themselves

1. **Find.** The scanner reads the [source registry](config/sources.yaml) through the day: official bodies, about 35 news outlets, AI labs, arXiv and GitHub.
2. **React.** When three or more outlets report the same world event within a few hours, an extra World reel starts at the next scan (at most three a day).
3. **Write and check.** A free local model drafts a short script. Every line needs an exact quote from the source page. In World news, the reel needs at least two outlets, and a line that only one outlet supports names that outlet.
4. **Film.** Each line gets backgrounds from a [library of about 285 free photographs and 35 real moving clips](config/library.yaml) that were checked by eye: places for the countries it names, and scenes such as a container port or a server room. The camera moves through them in depth, like footage. Conflict stories must also pass a fairness check, so both sides are heard.
5. **Produce.** A bordered, branded frame, the original report shown on screen as a source card, full-screen moving pictures, a natural AI voice, and the narration typed over the picture in time with the voice. A story with a strong mood gets [music that fits it](config/music.yaml), such as a slowed dark track for a cyber attack; the others keep the uplifting score. A Subscribe button closes each reel. Each piece of footage is credited on screen as *File footage*. New reels keep footage photographic. The documentary renderer shows a publisher’s headline or highlighted passage alongside the line it supports, rotating between cited outlets where possible. If a page cannot be matched, the reel keeps its caption and illustrative footage.
6. **Publish.** The site gets the reel straight away. YouTube gets it as a scheduled public Short: world news at the first free time, other stories in the next peak window for that language, five a day. The mix leads with lessons and tools, and each story goes up in one language ([growth plan](docs/GROWTH.md)).
7. **Share.** Each story also gets a picture post (1080 × 1350) and its own [story page](https://bibek-cse.github.io/NewsInShorts/news/) with the video, text, quotes and links.

Three to seven stories are planned each day at irregular hours, in English, Hindi and Bengali when the translation passes its own checks. If GitHub starts a timer late, the next run catches up. New research submissions carry a preprint label.

## For AI agents and developers

Free, no key, refreshed after every edition and scan. Start with [llms.txt](https://bibek-cse.github.io/NewsInShorts/llms.txt).

| File | Content |
|---|---|
| [latest.md](https://bibek-cse.github.io/NewsInShorts/latest.md) | The newest stories and headlines as plain Markdown |
| [news.json](https://bibek-cse.github.io/NewsInShorts/news.json) | Every story as JSON Feed 1.1 with sources, quotes, picture, video and YouTube link |
| [headlines.json](https://bibek-cse.github.io/NewsInShorts/headlines.json) | Headlines and links from the outlets we follow |
| [rss.xml](https://bibek-cse.github.io/NewsInShorts/rss.xml) | RSS |
| [sitemap.xml](https://bibek-cse.github.io/NewsInShorts/sitemap.xml) | Pages, pictures and videos for search engines |

`newsinshorts/pages.py` writes these files into `main`, so a bot commits there several times a day. Pull before you push.

**Your own pictures and clips:** put `gukesh.jpg` or `virat-kohli-2.mp4` in [my-media](my-media/README.md), and they are shown whenever a story mentions that name.

**Sharper footage (optional, free):** add a [Pexels API key](https://www.pexels.com/api/) as the repository secret `PEXELS_API_KEY`. Real moving HD clips from Pexels are then tried first. Without a key, the reviewed Wikimedia Commons photographs are used.

[Run the studio](docs/GUIDE.md) · [Video format](docs/EXPLAINER.md) · [YouTube settings](docs/YOUTUBE.md) · [Media credits](docs/MEDIA-CREDITS.md) · [Privacy](https://bibek-cse.github.io/NewsInShorts/privacy.html)

Footage search follows the approach of [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo); `PIXABAY_API_KEY` and `COVERR_API_KEY` also work. Sound effects are synthesised, ported from [cinematic-skill](https://github.com/Moh4696/cinematic-skill). Titles and opening lines are scored with the checkers from [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) by Jake Schincariol (MIT licence, copied into `newsinshorts/ytagent`).
