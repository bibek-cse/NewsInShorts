# Reel format

The [presentation reference](https://youtube.com/shorts/PAnT7ZaTcBs) opens with a comparison, introduces the development, explains its significance and ends with a viewer question. The transcript and timeline previews informed the structure. The generated films use their own scripts, music, visuals and voices.

## Story

1. Lead with a concrete result, an unexpected comparison or a practical change.
2. Name the model, lab or research question. Explain the setup in everyday language.
3. Show the baseline and the result when the source provides both. Keep units, uncertainty and limitations attached.
4. Close with a short question. The renderer adds it separately from the factual claims.

Each script line points to an original passage. A second model pass reviews the paraphrase against that passage. This can still miss errors. The player links to the source for independent reading. For arXiv, the writer only uses the abstract. Labels distinguish preprints and benchmark outcomes from clinical evidence.

## Picture and sound

All three sections use a split screen. The real source fills the top: the page with the quoted line marked, the whole page scrolling, a photo or a motion background with the subject. The picture changes every 2.4 seconds with a quick zoom and a short flash. Big captions on the dark panel below appear three words at a time, and the spoken word turns yellow. A coloured label names the section (gold for World affairs, purple for AI & technology, green for Trending on GitHub). Set `NIS_STYLE=classic` to render AI stories in the earlier full-screen style.

Up to three moving stock clips join the rotation: from NASA's video library and Wikimedia Commons with no key, and from Pexels, Pixabay or Coverr when a free `PEXELS_API_KEY`, `PIXABAY_API_KEY` or `COVERR_API_KEY` repository secret is set, found the way [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) finds them. Search terms come only from a fixed list of general settings (servers, a lab, storm clouds, a port), never from names, places or events. Each clip shows a "Stock footage" label with the filmmaker's name, and the credit goes into the end card and the YouTube description as general footage, not of this event.

Sound effects are synthesised in code with the method from [cinematic-skill](https://github.com/Moh4696/cinematic-skill): a whoosh on every picture cut, an impact under the hook and a soft pop when a number lands. The top picture also gets a soft vignette.

The writer offers five opening lines. The [youtube-agent-skill](https://github.com/Jakeschincariol/youtube-agent-skill) hook scorer picks the strongest English line whose numbers appear in the sources. Its title checker breaks ties between YouTube titles.

The master is vertical 1080 × 1920 at 30 fps. The website uses a smaller 720 × 1280 H.264 copy with AAC audio. Procedural motion alternates with marked page captures. One word at a time is highlighted on fitted white caption strips. The upper corner carries the channel mark and the lower corner identifies the source. Hindi narration uses the checked English caption line timed to each spoken sentence. Bengali uses its translated text.

Quick reads are a separate preview. They use captured page coordinates, timed excerpts and optional browser speech. When an MP4 becomes available for the same source, the video takes priority.
