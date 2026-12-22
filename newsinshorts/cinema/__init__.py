"""Synthesised sound effects, ported from cinematic-skill by exploraX (MIT, see LICENSE).

Every sound is built from noise and partials with numpy, so there is nothing to license:
a whoosh on each picture cut, a soft pop when a caption group lands, an impact under the hook."""
import numpy as np

SR = 48000
BLOCK, HOP = 4096, 2048


def n_of(sec):
    return int(sec * SR)


def envelope(points, n):
    return np.interp(np.linspace(0.0, 1.0, n), [p[0] for p in points], [p[1] for p in points])


def sweep(a, b, n, curve=1.0):
    return a + (b - a) * np.linspace(0.0, 1.0, n) ** curve


def _band_mask(freqs, lo, hi, tilt):
    mask = np.zeros_like(freqs)
    mask[(freqs >= lo) & (freqs <= hi)] = 1.0
    lower = (freqs < lo) & (freqs > lo / 2)
    if lower.any():
        mask[lower] = 0.5 - 0.5 * np.cos(np.pi * (freqs[lower] - lo / 2) / (lo / 2))
    upper = (freqs > hi) & (freqs < hi * 2)
    if upper.any():
        mask[upper] = 0.5 + 0.5 * np.cos(np.pi * (freqs[upper] - hi) / hi)
    if tilt:
        with np.errstate(divide="ignore"):
            mask *= np.where(freqs > 0, (np.maximum(freqs, 1.0) / 1000.0) ** tilt, 0.0)
    return mask


def band_noise(n, lo, hi, amp, seed, tilt=0.0):
    rng = np.random.default_rng(seed)
    source = rng.standard_normal(n + BLOCK)
    out = np.zeros(n + BLOCK)
    window = np.hanning(BLOCK)
    freqs = np.fft.rfftfreq(BLOCK, 1.0 / SR)
    lo_arr = np.full(n, lo, np.float64) if np.isscalar(lo) else np.asarray(lo, np.float64)
    hi_arr = np.full(n, hi, np.float64) if np.isscalar(hi) else np.asarray(hi, np.float64)
    for start in range(0, n, HOP):
        c = min(start + HOP, n - 1)
        spec = np.fft.rfft(source[start:start + BLOCK] * window)
        spec *= _band_mask(freqs, max(lo_arr[c], 1.0), max(hi_arr[c], 2.0), tilt)
        out[start:start + BLOCK] += np.fft.irfft(spec, BLOCK)
    out = out[:n]
    peak = np.max(np.abs(out))
    return (out / peak if peak > 0 else out) * amp


def hit(n, lo, hi, decay, seed):
    return band_noise(n, lo, hi, np.exp(-(np.arange(n) / SR) / decay), seed=seed)


def fade(x, a=.02, b=.02):
    out = x.copy()
    na, nb = min(int(a * SR), len(out)), min(int(b * SR), len(out))
    if na > 0:
        out[:na] *= np.linspace(0, 1, na)
    if nb > 0:
        out[-nb:] *= np.linspace(1, 0, nb)
    return out


def whoosh(seed):
    n = n_of(.55)
    return band_noise(n, sweep(300, 1400, n), sweep(1800, 6000, n), envelope([(0, 0), (.45, 1), (1, 0)], n) ** 1.5, seed=seed, tilt=-.4)


def pop(seed):
    n = n_of(.18); t = np.arange(n) / SR
    return np.sin(2 * np.pi * sweep(260, 150, n) * t) * np.exp(-t / .035) * .8 + hit(n, 1200, 5000, .01, seed) * .25


def impact(seed):
    n = n_of(1.2); t = np.arange(n) / SR
    return np.sin(2 * np.pi * sweep(90, 42, n, .6) * t) * np.exp(-t / .35) + band_noise(n, 200, 2500, np.exp(-t / .12), seed=seed) * .35


SOUNDS = {"whoosh": (whoosh, .32, .3), "pop": (pop, .14, .0), "impact": (impact, .55, .0)}   # kind: (make, gain, lead-in seconds)


def track(cues, total, seed=0):
    """A mono effects track: cues are (time, kind). The whoosh peaks on the cut, so it starts a little before."""
    out = np.zeros(int(total * SR) + 1, np.float32)
    cache = {}
    for i, (t, kind) in enumerate(sorted(cues)):
        make, gain, lead = SOUNDS[kind]
        key = (kind, i % 4)
        if key not in cache:
            cache[key] = fade(make(seed * 7 + i % 4)).astype(np.float32)
        sig = cache[key]
        s = max(0, int((t - lead) * SR))
        e = min(len(out), s + len(sig))
        if e > s:
            out[s:e] += sig[:e - s] * gain
    return out
