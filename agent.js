// The agent on the phone. It runs all-MiniLM-L6-v2 (open weights, Apache 2.0, about 23 MB, downloaded once) in a background worker.
// It never writes news. It compares headlines with the ones this reader finished, saved or shared, and can pick the page's own lines that tell a story best.
const CDN = 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1', MODEL = 'Xenova/all-MiniLM-L6-v2';
let model;
const ready = () => model ||= import(CDN).then(t => { t.env.allowLocalModels = false; return t.pipeline('feature-extraction', MODEL, {dtype: 'q8', device: 'wasm'}); });
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0), words = t => t.split(/\s+/).length;
// How close each headline is to the liked ones: the mean of its three best matches, against the average headline, so the numbers lie around 0.
export function closeness(likes, items) {
  const raw = items.map(v => { const best = likes.map(l => dot(l, v)).sort((a, b) => b - a).slice(0, 3); return best.reduce((a, x) => a + x, 0) / best.length; });
  const mean = raw.reduce((a, x) => a + x, 0) / raw.length;
  return raw.map(x => +Math.max(-.6, Math.min(.6, 1.5 * (x - mean))).toFixed(3));
}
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
if (typeof WorkerGlobalScope != 'undefined') onmessage = async ({data: {likes, items}}) => {
  try {
    const run = await ready(), embed = async ts => (await run(ts, {pooling: 'mean', normalize: true})).tolist(), rows = [];
    for (let i = 0; i < items.length; i += 8) rows.push(...await embed(items.slice(i, i + 8).map(x => x.title)));
    const near = closeness(await embed(likes), rows);
    postMessage({near: Object.fromEntries(items.map((x, i) => [x.id, near[i]]))});
  } catch (x) { model = null; postMessage({error: String(x).slice(0, 200)}); }
};
