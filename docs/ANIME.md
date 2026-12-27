# Anime reels

Some reels show their background footage as modern, realistic anime. It happens by itself in the daily run. The script, the fact checks, the voice, the captions and the upload are the same as for every other reel.

## Which stories are drawn

| `NIS_ANIME` | Result |
|---|---|
| `auto` (default) | About every second calm AI and Trending story. World news stays with real pictures. |
| `all` | Every calm story, World news too. |
| `off` | None. |

To change it: **Settings → Secrets and variables → Actions → Variables → New repository variable**, name `NIS_ANIME`. For one run only, use the *anime* box in **Actions → New shorts → Run workflow**.

These always keep real pictures, whatever the setting: war, attacks, deaths, disasters, crime, courts, protests and elections. The word list is `REAL` in [anime.py](../newsinshorts/anime.py). Pictures from `my-media` are never redrawn, because they show named people. Source pages are never redrawn.

## What viewers are told

The video shows only the footage credit, such as *Footage: NASA*. The YouTube description says that the backgrounds are real footage redrawn in an anime style. Keep that line: the CC BY licences ask for changes to be mentioned.

## Is it working?

The feed marks each reel with `anime`. The YouTube step of the daily run prints one line that compares the first-day views of both looks. Wait for at least five reels of each.

## How it is drawn

[anime.py](../newsinshorts/anime.py) uses plain OpenCV: soft brush strokes, stepped light, thin lines and a small glow, ten drawings a second. There is no AI model in it, so no model licence applies, and it needs no GPU. AnimeGANv2 and v3 were not used because their licences do not allow commercial use without written permission.
