# NewsInShorts • World affairs, AI and trending tech

[Watch the reels](https://bibek-cse.github.io/NewsInShorts/) · [Hindi example](https://bibek-cse.github.io/NewsInShorts/#gpt-ada-cosmic-expansion-hi) · [YouTube](https://www.youtube.com/@ainewsinshorts)

Swipe through short explainers in three sections. Each reel links to its original sources.

- **World affairs**: the WHO and major news agencies (BBC, Al Jazeera, DW, NPR, The Guardian, France 24). A story from news outlets needs at least two different outlets that report the same event.
- **AI & technology**: labs, research blogs and new arXiv papers. Filter by OpenAI, Anthropic, models, papers, medicine, science, technology or research.
- **Trending on GitHub**: new AI agents, models and developer tools from the last 14 days, picked by stars. Each reel is based on the project's README.

[![Reel player showing the GPT-Ada explainer and the next four stories](docs/img/ai-feed.jpg)](https://bibek-cse.github.io/NewsInShorts/)

## Watch

Swipe up for the next reel. Tap the picture to pause or play. Use **Source** to read the quoted passages and open the publisher’s page. **Save** remembers a story on your device. **Share** copies or shares a direct link. The MP4 button downloads a rendered video. Use the menu to change your preferred language.

On desktop, the arrow keys move between stories. Space or K toggles playback and M controls sound. Autoplay starts muted. The player loads the active video and keeps nearby posters ready.

## How the feed updates

- Every 30 minutes, the scanner checks the [source registry](config/sources.yaml) for world, AI and GitHub stories. News agencies only feed full videos; quick reads use official pages and READMEs. Timed quick reads use the publisher’s page and selected excerpts.
- The edition planner selects three to seven daily production windows in Indian time and rotates through the three sections. The writer drafts a short script and checks claims against the source. The renderer adds narration, animated illustrations, marked source captures, timed captions and a closing question. Failed checks skip that story. Translations have their own checks.
- The website uses MP4s in preference to quick reads of the same article. The language selector falls back to English. New research submissions carry an arXiv preprint label.
- YouTube has a separate upload schedule and channel settings. Preparing a reel for the website does not guarantee an upload.

[Run the studio](docs/GUIDE.md) · [Video format](docs/EXPLAINER.md) · [YouTube settings](docs/YOUTUBE.md) · [Media credits](docs/MEDIA-CREDITS.md) · [Privacy](https://bibek-cse.github.io/NewsInShorts/privacy.html)

Optional moving stock footage (NASA and Wikimedia Commons with no key; Pexels, Pixabay or Coverr with a free key, searched as in [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)) and synthesised sound effects from [cinematic-skill](https://github.com/Moh4696/cinematic-skill) are added to every reel. Titles and opening lines are scored with the hook and title checkers from [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) by Jake Schincariol (MIT licence, copied into `newsinshorts/ytagent`).
