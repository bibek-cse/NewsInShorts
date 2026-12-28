// For you: learns on this device which stories are watched, skipped, saved and shared. Nothing is sent anywhere.
// Old habits fade, one place in four stays with the editors' order, and watched stories move to the end.
(root => {
  const PLAIN = new Set(['world', 'trending', 'repos', 'ai']);
  const features = s => [...new Set([...s.topics.filter(t => !PLAIN.has(t)), '@' + s.domain, '#' + s.publisher])].slice(0, 8);
  root.createForYou = storage => {
    const key = 'nis.ai.foryou', fresh = () => ({n: 0, f: {}, seen: [], likes: [], near: {}});
    let m = fresh();
    try { const s = JSON.parse(storage.getItem(key)); if (s && s.f && Array.isArray(s.seen) && Array.isArray(s.likes) && s.near && s.n >= 0) m = s; } catch {}
    const keep = () => { try { storage.setItem(key, JSON.stringify(m)); } catch {} };
    const id = s => s.pair || s.id;
    function learn(s, reward) {
      for (const k in m.f) { m.f[k] = m.f[k].map(x => +(x * .985).toFixed(4)); if (m.f[k][0] < .05) delete m.f[k]; }
      for (const k of features(s)) { const [n, sum] = m.f[k] || [0, 0]; m.f[k] = [n + 1, sum + reward]; }
      m.n++;
      const name = s.refs?.[0]?.title;                 // the English headline of the source, for the language model
      if (reward >= 1 && name) m.likes = [...m.likes.filter(x => x !== name), name].slice(-12);
      keep();
    }
    // share: how much of it played. seconds: how long it was on screen; a story that only flew past says nothing.
    function left(s, share, seconds) {
      if (seconds < .8) return;
      m.seen = [...m.seen.filter(x => x !== id(s)), id(s)].slice(-300);
      learn(s, share >= .8 ? 1 : share >= .4 ? .4 : share < .15 ? -.6 : 0);
    }
    function score(s) {
      const got = features(s).map(k => m.f[k] || [0, 0]);
      return got.reduce((a, [n, sum]) => a + sum / (n + 2), 0) / got.length + .15 / Math.sqrt(1 + Math.min(...got.map(g => g[0]))) + (m.near[s.id] || 0);
    }
    function arrange(rows) {
      const seen = new Set(m.seen), out = [], rest = rows.map((s, i) => ({s, i, v: (m.n >= 5 ? 1.5 * score(s) : 0) - i * .04}));
      const todo = rest.filter(r => !seen.has(id(r.s))), done = rest.filter(r => seen.has(id(r.s)));
      while (todo.length) {
        let best = 0;                                  // places 1, 5, 9 …: the next story in the editors' order
        if (out.length % 4) {
          const last = out.slice(-2).map(s => features(s)[0]);
          const value = r => r.v - .5 * last.filter(t => t === features(r.s)[0]).length;
          todo.forEach((r, i) => { if (value(r) > value(todo[best])) best = i; });
        }
        out.push(todo.splice(best, 1)[0].s);
      }
      return [...out, ...done.map(r => r.s)];
    }
    // near: {id: closeness} from the language model, around 0.
    return {learn, left, score, arrange, near(x) { m.near = x; keep(); }, reset() { m = fresh(); try { storage.removeItem(key); } catch {} },
      get likes() { return m.likes; }, get count() { return m.n; }};
  };
})(typeof window === 'undefined' ? globalThis : window);
