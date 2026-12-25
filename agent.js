// The agent on the phone. It runs all-MiniLM-L6-v2 (open weights, Apache 2.0, about 23 MB, downloaded once) in a background worker.
// It never writes news. It reads every new post, finds channels that report the same event, and picks the page's own lines that tell the story best.
const CDN = 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1', MODEL = 'Xenova/all-MiniLM-L6-v2';
let model;
const ready = () => model ||= import(CDN).then(t => { t.env.allowLocalModels = false; return t.pipeline('feature-extraction', MODEL, {dtype: 'q8', device: 'wasm'}); });
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0), words = t => t.split(/\s+/).length;
export function choose(title, lines, texts, n = 5) {      // close to the headline, but different from each other
  const left = lines.map((v, i) => i), out = [];
  while (left.length && out.length < n) {
    const score = i => .7 * dot(title, lines[i]) - .45 * Math.max(0, ...out.map(j => dot(lines[i], lines[j]))) + (i < 2 ? .08 : 0) - Math.max(0, words(texts[i]) - 22) * .012 + (/\d/.test(texts[i]) ? .04 : 0);
    const best = left.reduce((a, b) => score(b) > score(a) ? b : a);
    if (out.length && Math.max(...out.map(j => dot(lines[best], lines[j]))) > .9) { left.splice(left.indexOf(best), 1); continue; }
    out.push(best); left.splice(left.indexOf(best), 1);
  }
  return out.sort((a, b) => a - b);
}
if (typeof WorkerGlobalScope != 'undefined') onmessage = async e => {
  try {
    const run = await ready(), embed = async ts => (await run(ts, {pooling: 'mean', normalize: true})).tolist(), titles = [], items = e.data;
    postMessage({ready: true});
    for (const it of items) {
      const v = await embed([it.title, ...it.lines]);
      titles.push(v[0]);
      const also = items.slice(0, titles.length - 1).filter((o, k) => o.publisher != it.publisher && dot(titles[k], v[0]) > .72).map(o => o.id);
      postMessage({id: it.id, picks: it.lines.length > 2 ? choose(v[0], v.slice(1), it.lines) : it.lines.map((_, i) => i), also});
    }
    postMessage({done: items.length});
  } catch (x) { model = null; postMessage({error: String(x).slice(0, 200)}); }
};
