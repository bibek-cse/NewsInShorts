# Running NewsInShorts

## Public app

The live GitHub Pages app serves the root of main. The gh-pages branch contains videos, posters and the production feed. Edit the player under web/site and copy the same files to the repository root. The design workflow updates the deployed shell. It keeps the existing video feed and media.

The scanner checks three sections. AI: OpenAI, Anthropic, Google DeepMind, Google Research, Hugging Face, MIT News and five arXiv feeds. World: UN News, the WHO, BBC News, Al Jazeera, DW, NPR, The Guardian and France 24. Trending: the GitHub search API for repositories created in the last 14 days with at least 300 stars (forks, awesome-lists and crypto or jailbreak projects are skipped). Approved hosts and source types live in config/sources.yaml. An AI article needs an AI subject, a World article a public-affairs topic (sport and celebrity news are skipped), and a repository an AI, agent or developer-tool subject. A World story from news agencies is only made when two different outlets cover the same event, and every line needs a quote from both. The viewer verifies the publisher and domain before displaying an item. Keep its publisher list synchronized with the registry.

| Job | Schedule | Output |
| --- | --- | --- |
| Scan for new posts | At minutes 13 and 43 of each hour and when scanner sources change | Page captures and quick reads on the wire branch |
| New shorts | Hourly check with 3–7 production windows per day, 07:00–22:00 IST | Checked MP4 editions, posters and feed.json on gh-pages |
| Update the app design | Changes to web/site on main | Updated player files |
| Tests | Push or pull request | Fast regression suite |

GitHub can delay scheduled jobs. The scanner looks back five days, excludes replacements and deduplicates cross-listed submissions. Quick reads expire after seven days. The MP4 feed retains up to 100 language editions. If a source blocks the capture, another item can take its place. A run can finish with no publication if nothing passes. Inspect the Actions job summary for rejected drafts.

Use **Actions → New shorts → Run workflow** to run an edition outside its time slot. This uses the repository’s configured publication and YouTube settings. For local testing, use an isolated output directory with no channel credentials.

## Your own studio

Install Python 3.11 or newer, FFmpeg with ffprobe, espeak-ng and Ollama. Start Ollama before opening the studio.

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
ollama pull gemma4:e4b
ollama pull translategemma:12b
export LLM_BASE_URL=http://localhost:11434/v1
export LLM_MODEL=gemma4:e4b LLM_NO_THINK=1 LLM_TRANSLATOR=translategemma:12b
export LLM_SOURCE_CHARS=5000
python -m newsinshorts serve
```

Open [the local studio](http://127.0.0.1:8000). Select **Find stories** or paste a supported article URL. With no writer configured, local extracts require a manual rewrite. The scheduled edition uses an OpenAI-compatible endpoint if configured, otherwise it starts Ollama on the runner. The initial offline narration setup downloads model weights. Set NIS_CHROMIUM to use an existing compatible browser.

```bash
python -m newsinshorts check
python -m newsinshorts watch --site data/briefs
python -m newsinshorts make https://arxiv.org/abs/2612.29955
NIS_RELEASE_NOW=1 python -m newsinshorts publish --limit 1 --site data/preview
python -m pytest -q
python -m pytest -q -m slow
```

Set NIS_HINDI=0 or NIS_BANGLA=0 to disable those editions. For the public app, edit config/removed.txt to take an item out of the next generated feed. Include each language ID. Existing YouTube posts are managed separately.

## Channel

See [the channel guide](YOUTUBE.md). The manual uploader, automatic channel trial and website renderer have independent controls. Keep sign-in information in repository secrets.
