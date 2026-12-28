# 30-day growth plan

Goal: 1,000 subscribers by 26 January 2027, from 94 on 27 December 2026. That is about 30 a day.

**Why the date matters.** To share ad revenue, a channel needs 1,000 subscribers **and** either 4,000 public watch hours in 12 months or 10 million Shorts views in 90 days. From 1 February 2027 the second part doubles for new channels: 8,000 hours or 20 million views. Shorts watched in the Shorts feed do not count as watch hours.

| Milestone | Needs | Realistic? |
|---|---|---|
| Fan funding (Super Thanks, memberships) | 500 subscribers, plus 3,000 hours or 3 million Shorts views in 90 days | The first target |
| 1,000 subscribers | 30 a day | Hard but possible, with one or two hits |
| Ad revenue | 1,000 subscribers, plus the hours or views above | Unlikely in 30 days |

4,000 hours is about 48,000 views of a long video watched for five minutes each. So two good long videos a week matter more than extra Shorts.

## What runs by itself

Five Shorts a day, in this mix ([growth.py](../newsinshorts/growth.py)):

| Lane | A day | Why |
|---|---|---|
| "How it works" lessons, how-to-use-AI, AI model rankings | 1 | People search for them for months |
| Trending GitHub tool | 1 | Useful, and few channels cover it |
| AI news, new models and research | 1 | The channel's subject |
| World news that people search for now | 2 | Reach on the day; it ages fast |

**How it finds viral news** ([viral.py](../newsinshorts/viral.py)). Each story gets a heat from 0 to 100: how many outlets report it, how fast, whether it is in Google Trends (India, US, UK), and for tech, its votes on Hacker News. The hottest goes first. Trending words only move a story up; they never enter a script, and every story still passes the source and fact checks.

**The channel manager** ([manager.py](../newsinshorts/manager.py)). A second, larger open model (Gemma 4 12B) thinks only about YouTube:

- **Which story.** It scores the day's candidates from 0 to 10 for viewers around the world. Its order and the measured heat count equally.
- **Which title.** It writes six and picks one. The spoken headline is a candidate too. Code refuses a title with a number, name, action or timing the story does not have, and hype words. A second reading checks the meaning, and a question is allowed only if the video answers it. If nothing passes, the older rules write the title.
- **What time.** It names the region that cares most, and the release goes to that region's next peak ([slots.py](../newsinshorts/slots.py)).
- **What it learns from.** It sees the channel's best and worst first days each time. The run's summary compares its titles with the earlier ones.

The repository variable `LLM_MANAGER` changes the model. Try a change first with Actions → *Try the channel manager*, which publishes nothing. In the first trial the smaller writer model called an unsigned bill a veto, so it does not write titles.

**One story, with its details** ([parts.py](../newsinshorts/parts.py)). Each Short tells one event in up to six lines: what happened, who, the key number, the reason, each side, what comes next. A label above the line says which question it answers, with the outlet beside it. The outlet's name is spoken once.

**How it learns** ([audience.py](../newsinshorts/audience.py)). After each run it compares first-day views by topic, inside one language and one lane. It uses the result only when it can predict the channel's own videos better than luck, and never with fewer than 30 results. Until then the run's summary says so and nothing changes. Later it nudges the order; the daily mix, the fact checks and big news stay in charge.

**How it stays different.** The same story waits two days, and another story about the same country waits one day. War and disaster stories do not follow each other when something else is available. Science, space, business and culture are now covered too. World stories older than two days no longer go to YouTube.

**How it runs.** It makes 5 to 7 stories a day, up to two and a half hours early, because GitHub often skips its timers. YouTube releases each one at its own set time.

- **One story, one upload.** Before, one story could take three of the five daily places, once per language. Now a translation goes up only when the first version passed 500 views on its first day. The English version goes first, so a Hindi upload no longer keeps a story from the rest of the world. Stories about India and lessons may start in Hindi, one a day. The app still gets every language.
- **Languages.** The repository variable `YT_LANGS` is `en,hi`. After two weeks, compare them in YouTube Studio and keep the stronger one: set `hi` or `en`. One language makes it easier for YouTube to find the right viewers.
- The daily run prints the subscriber count against the goal, and compares anime with real footage.

## What only you can do

| When | Task | Time |
|---|---|---|
| Today | Channel name, description, banner and links (below) | 10 min |
| Every day | One post from the app's Posts view, or a poll from the list below | 2 min |
| Once | Studio on a computer → Settings → Upload defaults → Advanced settings: check that *Allow automatic dubbing* is on. YouTube then dubs the English Shorts for other languages | 2 min |
| Every day | Answer every comment, and pin one question under the newest Short | 5 min |
| Tuesday and Saturday | A long video of 5 to 8 minutes in your own voice. Saturday is "Real or Fake?" ([WEEKLY.md](WEEKLY.md)); Tuesday can be one AI tool, tested on screen | 1 hour |
| Sunday | In Studio, open Shorts and sort by *Stayed to watch*. Make three more on the subject of the best one | 15 min |

YouTube has no open way to publish posts from a program yet; its Posts API is limited to selected partners until 2027.

## Channel text

**Description**

> AI and technology, explained in under a minute.
> 🤖 How AI works, in simple animation
> 🛠 New AI models and free GitHub tools
> 🌍 The world story that matters today, with its sources on screen
> 🔍 Every week: Real or Fake? We check a viral video.
> New Shorts every day in English and हिन्दी. Subscribe and learn one new thing a day.

**Keywords** (Studio → Settings → Channel): AI explained, how AI works, AI news, new AI models, ChatGPT tips, free AI tools, GitHub trending, open source AI, deepfake check, AI in Hindi, learn AI, technology explained

**Links.** Check the website link: its address contains your GitHub name, and it is visible to everyone on the channel page.

**Playlists** (exact names, so the daily run can fill them): `AI & Technology Explained | NewsInShorts`, `World Affairs | NewsInShorts`, `Trending on GitHub | NewsInShorts`. Add `Learn with Nibo` for the animated lessons.

## Polls to post

1. Which AI do you use most? ChatGPT / Gemini / Claude / None
2. AI की कौन सी चीज़ सबसे मुश्किल लगती है? Prompt लिखना / सही टूल चुनना / भरोसा करना / सब कुछ
3. Can you spot a deepfake? Always / Sometimes / Never
4. What should Nibo learn next? Why the sky is blue / How a rocket flies / How the internet travels / How a QR code works
5. Would you ride in a car with no driver? Yes / Only in the day / No
6. आप Shorts किस भाषा में देखना चाहेंगे? हिन्दी / English / दोनों
7. Should schools teach AI? From class 1 / From class 6 / Not at all

## Lessons for children

"Learn with Nibo" is made for curious learners of every age. If a video is made mainly for children, YouTube requires the *Made for kids* setting. That switches off comments, notifications and personalised ads, so it slows growth. Set it honestly, video by video. YouTube can also refuse to pay channels full of mass-produced children's videos, so each lesson needs its own idea and its own animation.

## Do not

- Buy subscribers or views, or trade "sub for sub". YouTube removes them and may close the channel.
- Post more than five Shorts a day while the channel is new.
- Use clips or music from TV channels, films or other creators.
