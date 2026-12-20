"""Original score and transition sounds, synthesised here so nothing needs a licence."""
import numpy as np
SR = 48000


def _lowpass(x, hz):
    f = np.fft.rfft(x, axis=-1)
    fr = np.fft.rfftfreq(x.shape[-1], 1 / SR)
    return np.fft.irfft(f / (1 + (fr / hz) ** 4), x.shape[-1], axis=-1)


def score(dur, cuts, seed=7, root=55.0, mood="tech"):
    """Slow minor pad + soft pulse, an impact on the hook and an air whoosh on each cut."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    rng = np.random.default_rng(seed)
    out = np.zeros((2, n))
    chords = [(1, 1.5, 2.4, 3), (0.8, 1.6, 2.4, 3.2), (1.2, 1.5, 2.4, 3.6), (0.9, 1.35, 2.25, 2.7)]
    bar, step, hit = 6.0, 1.0, .16
    if mood == "explore":            # warm major chords, wide and slow, almost no pulse
        root, bar, hit = 49.0, 7.5, .05
        chords = [(1, 1.5, 2.5, 3.75), (4 / 3, 2, 2.5, 10 / 3), (5 / 6, 1.25, 2.5, 3), (1.5, 1.875, 2.25, 3)]
    elif mood == "news":             # tighter, with a quiet clock
        bar, step, hit = 4.0, .5, .12
    for i in range(int(dur / bar) + 2):
        env = np.clip(1 - np.abs(t - i * bar) / bar, 0, 1) ** 1.2
        if not env.any():
            continue
        for j, r in enumerate(chords[i % 4]):
            for ch, det in ((0, 0.9985), (1, 1.0015)):
                w = 2 * np.pi * root * 2 * r * det * t
                out[ch] += env * (np.sin(w) + 0.35 * np.sin(2 * w + j) + 0.12 * np.sin(3 * w)) * 0.05 / (1 + 0.25 * j)
    out += np.sin(2 * np.pi * root * t) * 0.07                       # drone
    beat = (t % step)                                                 # soft heartbeat pulse
    pulse = np.sin(2 * np.pi * (48 + 40 * np.exp(-beat * 30)) * beat) * np.exp(-beat * 9) * hit
    out += .28 * pulse * np.clip((t - 2.0) / 3, 0, 1)

    def add(sig, at, gain):
        a = int(at * SR)
        if a < 0:
            sig, a = sig[:, -a:], 0
        m = min(sig.shape[1], n - a)
        if m > 0:
            out[:, a:a + m] += sig[:, :m] * gain

    ti = np.arange(int(2.6 * SR)) / SR
    # Soft, sparse high notes anchor the melody above the low pad.
    for j, at in enumerate(np.arange(.25, dur, bar / 2)):
        chord = chords[(j // 2) % len(chords)]
        hz = root * 4 * chord[(0, 2, 1, 3, 2, 1)[j % 6]]
        env = (1 - np.exp(-ti * 18)) * np.exp(-ti * 1.65) * np.minimum(1, (2.6 - ti) * 8)
        note = env * (np.sin(2*np.pi*hz*ti) + .12*np.sin(4*np.pi*hz*ti))
        add(np.stack([note, note]), at, .055)
    boom = np.sin(2 * np.pi * (36 * ti + 6 * (1 - np.exp(-ti * 12)))) * np.exp(-ti * 2.0)
    air = _lowpass(rng.normal(size=(2, len(ti))), 900) * np.exp(-ti * 5)
    add(np.stack([boom, boom]) + air * 0.8, 0.0, 0.10)
    tw = np.arange(int(0.7 * SR)) / SR
    for c in cuts:
        wh = _lowpass(rng.normal(size=(2, len(tw))), 1400) * np.sin(np.pi * tw / 0.7) ** 3
        add(wh, c - 0.35, 0.045)
    fade = np.clip(t / 0.45, 0, 1) * np.clip((dur - t) / 1.6, 0, 1)
    return (np.tanh(out * 1.1) * fade).T.astype(np.float32)
