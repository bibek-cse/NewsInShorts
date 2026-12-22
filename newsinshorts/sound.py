"""Original score and transition sounds, synthesised here so nothing needs a licence."""
import numpy as np
SR = 48000


def _lowpass(x, hz):
    f = np.fft.rfft(x, axis=-1)
    fr = np.fft.rfftfreq(x.shape[-1], 1 / SR)
    return np.fft.irfft(f / (1 + (fr / hz) ** 4), x.shape[-1], axis=-1)


STYLE = {"ai": "uplift", "tech": "uplift", "news": "uplift", "explore": "uplift", "shop": "uplift", "investigate": "uplift"}     # Uplifting for every kind of story, as chosen


def score(dur, cuts, seed=7, root=55.0, mood="tech"):
    """The bed for each kind of story; the older gentle pad stays for anything else."""
    if mood in STYLE:
        return styled(dur, cuts, STYLE[mood], seed)
    return pad_score(dur, cuts, seed, root, mood)


def pad_score(dur, cuts, seed=7, root=55.0, mood="tech"):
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


def styled(dur, cuts, style, seed=7):
    """Five news beds in the manner of high-view news Shorts, all synthesised here."""
    n = int(dur * SR); t = np.arange(n) / SR; rng = np.random.default_rng(seed)
    out = np.zeros((2, n))
    def add(sig, at, gain, pan=0.0):
        if sig.ndim == 1: sig = np.stack([sig * (1 - pan) , sig * (1 + pan)])
        a = int(at * SR); m = min(sig.shape[1], n - a)
        if m > 0 and a >= 0: out[:, a:a + m] += sig[:, :m] * gain
    def seg(s): return np.arange(int(s * SR)) / SR
    def kick(): x = seg(.35); return np.sin(2*np.pi*(45*x + 9*(1-np.exp(-x*28)))) * np.exp(-x*9)
    def hat(dec=60): x = seg(.08); w = rng.normal(size=len(x)); w = w - _lowpass(w[None], 7000)[0]; return w * np.exp(-x*dec)
    def tick(): x = seg(.03); return np.sin(2*np.pi*3200*x) * np.exp(-x*220)
    def piano(hz, ln=2.5): x = seg(ln); e = (1-np.exp(-x*300)) * np.exp(-x*1.6); return e * sum(np.sin(2*np.pi*hz*k*(1+.0004*k*k)*x)/k**1.4 for k in range(1,7))
    def pluck(hz, ln=.6): x = seg(ln); e = (1-np.exp(-x*400)) * np.exp(-x*7); return e * (np.sin(2*np.pi*hz*x) + .5*np.sin(4*np.pi*hz*x)*np.exp(-x*6) + .2*np.sin(6*np.pi*hz*x)*np.exp(-x*10))
    def saw(hz, ln, k=12): x = seg(ln); return sum(np.sin(2*np.pi*hz*j*x)/j for j in range(1,k))
    def pad(freqs, at, ln, gain, hz=1600):
        x = seg(ln); e = np.sin(np.pi*np.clip(x/ln,0,1))**1.5
        s = sum(np.stack([saw(f*.997, ln, 6), saw(f*1.003, ln, 6)]) for f in freqs) * e
        add(_lowpass(s, hz), at, gain)
    def boom(at, g=.5): x = seg(2.5); add(np.sin(2*np.pi*(32*x + 5*(1-np.exp(-x*10))))*np.exp(-x*1.8) + .3*_lowpass(rng.normal(size=(2,len(x))),600)[0]*np.exp(-x*4), at, g)
    def riser(at, ln=1.2, g=.1): x = seg(ln); w = rng.normal(size=(2,len(x))); r = (x/ln)**2; add((_lowpass(w, 700)*(1-r) + _lowpass(w, 6000)*r)*r, at-ln, g)
    A = 55.0
    if style == "breaking":                      # urgent: ticking clock, driving bass eighths, minor stabs (TV news)
        bpm = 124; b = 60 / bpm
        prog = [(0, 3, 7), (-4, 0, 3), (-2, 2, 5), (-5, -1, 2)]
        for i, at in enumerate(np.arange(0, dur, b / 4)):
            add(tick(), at, .16 if i % 4 == 0 else .07, .3)
        for i, at in enumerate(np.arange(0, dur, b / 2)):
            root = A * 2 ** (prog[int(at / (4*b)) % 4][0] / 12)
            add(_lowpass(saw(root, b/2*.9)[None], 500)[0] * np.exp(-seg(b/2*.9)*5), at, .32)
        for i, at in enumerate(np.arange(0, dur, 4*b)):
            ch = prog[i % 4]; pad([A*4*2**(c/12) for c in ch], at, 4*b, .028, 2200)
            add(kick(), at, .55); add(kick(), at + 2.5*b, .35)
        for at in np.arange(2*b, dur, 4*b): add(hat(25), at, .18)
        boom(0, .55)
    elif style == "investigate":                  # dark documentary: drone, low hits, sparse minor piano, slow build
        add(_lowpass(np.stack([saw(A*.999, dur, 8), saw(A*1.001, dur, 8)]), 260) * np.clip(t/3, 0, 1), 0, .16)
        notes = [0, 3, 7, 3, 10, 7, 3, 2]
        for i, at in enumerate(np.arange(1.0, dur, 1.25)):
            add(piano(A*8*2**(notes[i % 8]/12), 3), at, .11, -.2 if i % 2 else .2)
        for at in np.arange(0, dur, 5.0): boom(at, .45)
        for at in np.arange(2.5, dur, 5.0): add(tick(), at, .1)
        pad([A*2, A*2*2**(3/12), A*3], 0, dur, .018 , 900)
        riser(dur - .2, 3, .08)
    elif style == "explainer":                    # light modern explainer: marimba plucks, soft kick, clap, major-minor
        bpm = 104; b = 60 / bpm
        prog = [(0, 4, 7), (-3, 0, 4), (-7, -3, 0), (-5, -1, 2)]
        for i, at in enumerate(np.arange(0, dur, b / 2)):
            ch = prog[int(at / (4*b)) % 4]; note = ch[(0, 1, 2, 1, 2, 0, 1, 2)[i % 8]]
            add(pluck(A*8*2**((note+3)/12)), at, .2, (.25 if i % 2 else -.25))
        for at in np.arange(0, dur, b): add(kick(), at, .34 if int(at/b) % 2 == 0 else .0)
        for at in np.arange(b, dur, 2*b): add(hat(30), at, .2)
        for at in np.arange(b/2, dur, b): add(hat(90), at, .05)
        for i, at in enumerate(np.arange(0, dur, 4*b)):
            pad([A*2*2**((c+3)/12) for c in prog[i % 4]], at, 4*b, .02, 1200)
    elif style == "pulse":                        # tech: sixteenth-note synth arpeggio, sidechained pad, crisp hats
        bpm = 118; b = 60 / bpm
        prog = [(0, 7, 12, 15), (-4, 3, 8, 12), (-7, 0, 5, 9), (-5, 2, 7, 10)]
        duck = 1 - .7 * np.exp(-(t % b) * 9)
        for i, at in enumerate(np.arange(0, dur, b / 4)):
            ch = prog[int(at / (4*b)) % 4]; hz = A*4*2**(ch[i % 4]/12)
            x = seg(b/4*.95); add(_lowpass(saw(hz, b/4*.95, 8)[None], 2600)[0]*np.exp(-x*14), at, .075, .4*np.sin(i))
        before = out.copy()
        for i, at in enumerate(np.arange(0, dur, 4*b)): pad([A*2*2**(c/12) for c in prog[i % 4][:3]], at, 4*b, .045, 1400)
        out[:] = before + (out - before) * duck
        for at in np.arange(0, dur, b): add(kick(), at, .45)
        for at in np.arange(b/2, dur, b): add(hat(45), at, .12)
        riser(8*b, 1.5, .06)
    elif style == "uplift":                       # positive stories: warm piano chords, string swells, gentle pulse
        # Each story gets its own key, tempo and chord order, so no two shorts share one music bed
        A *= 2 ** ([-3, -2, 0, 2, 3, 5][seed % 6] / 12)
        bpm = [84, 88, 90, 94, 96][seed // 6 % 5]; b = 60 / bpm
        I, V5, vi, IV = (0, 4, 7, 12), (7, 11, 14, 19), (9, 12, 16, 21), (5, 9, 12, 17)
        prog = [[I, V5, vi, IV], [vi, IV, I, V5], [I, IV, vi, V5], [IV, I, V5, vi]][seed // 30 % 4]
        for i, at in enumerate(np.arange(0, dur, 2*b)):
            ch = prog[int(at / (4*b)) % 4]
            for j, c in enumerate(ch): add(piano(A*4*2**((c-2)/12), 3.2), at + j*.012, .07)
        for i, at in enumerate(np.arange(0, dur, 4*b)): pad([A*2*2**((c-2)/12) for c in prog[i % 4]], at, 4*b, .03, 1800)
        for at in np.arange(0, dur, b): add(kick(), at, .18)
        for at in np.arange(b/2, dur, b): add(hat(70), at, .05)
    whoosh = seg(.7)
    for c in cuts:
        add(_lowpass(rng.normal(size=(2, len(whoosh))), 1400) * np.sin(np.pi*whoosh/.7)**3, c - .35, .05)
    fade = np.clip(t / .3, 0, 1) * np.clip((dur - t) / 1.5, 0, 1)
    out = out / max(1e-6, np.percentile(np.abs(out), 99.7)) * .55
    out = np.tanh(out * 1.2) * fade
    return (out * (.085 / max(1e-6, np.sqrt((out ** 2).mean())))).T.astype(np.float32)      # same loudness under the voice for every style
