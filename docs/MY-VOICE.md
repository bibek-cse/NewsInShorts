# My voice

Some Shorts can be read in the channel owner's own voice, alone or sharing the lines with Diya. It is on for English since 1 January 2027. Hindi and Bengali are read by Diya.

## Set it up

1. **Add the sample.** Settings → Secrets and variables → Actions → **New repository secret**. Name: `VOICE_REFERENCE`. Value: the whole text of `VOICE_REFERENCE.txt`. Then delete that file.
2. **Listen.** Actions → **My voice test** → Run workflow. It makes three clips: English, Hindi and a mix with Diya. A language that is not in `languages` is read by Diya there too. Nothing is published.
3. **Switch it on or off.** Set `mode` to `auto` or `"off"` in [my_voice.yaml](../config/my_voice.yaml). To override the file, add an Actions variable `NIS_MY_VOICE` with `auto`, `solo`, `mix` or `off`.

`solo` and `mix` in that file decide how many Shorts get each way. In a mix he reads the first and last line, and the middle changes hands every two lines. Bengali stays with Diya, because the model does not speak it.

## How the voice is protected

- **This repository is public, so the sample is never in it.** It is only in the secret, which GitHub encrypts and never shows again. Runs started from a fork do not get it. Anyone you give write access to could use it, so give that to nobody you would not trust with your voice.
- The sample itself carries a [Perth](https://github.com/resemble-ai/Perth) watermark. The model refuses a sample without one.
- Every line it makes carries two watermarks: Perth, and [AudioSeal](https://github.com/facebookresearch/audioseal) with the channel's number, `0xA15E`.
- The model runs in its own environment. It gets the sentences and the sample, and none of the YouTube or GitHub keys.

A watermark shows that a recording came from here. It does not stop someone from cloning your voice from a published Short, and a determined person can weaken it.

## How a bad line is stopped

Every line is compared with the sample, and a speech recogniser writes down what it hears. A line that is unlike you, says something else or runs on is made again, up to three times. After that Diya reads it. One line takes about a minute, and each Short gets at most 14 minutes; lines left over also go to Diya. If the model fails completely, Diya reads the whole Short. The credit always names who really read it.

## Good to know

- A Short with your voice says "Voice by NewsInShorts", or "Voice by Diya and NewsInShorts" for a mix, and never "AI voice" or "synthetic narration": not in the video, the app, the story page or the YouTube description. Shorts read only by Diya keep that wording.
- The altered-content setting on YouTube stays on for every upload. YouTube does not ask for it when you [clone your own voice](https://support.google.com/youtube/answer/14328491), but India's IT Rules of February 2026 count a voice clone as synthetic content that the uploader declares.
- To add Hindi later, put `hi` in `languages`. The sample was spoken in English, so record a clear 15-second Hindi sample first.
- To remove the voice: delete the secret. Shorts already published keep theirs.

The cloning model is [Chatterbox Multilingual V3](https://github.com/resemble-ai/chatterbox) (MIT).
