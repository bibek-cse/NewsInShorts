'use strict';
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const stream = $('#stream'), dialog = $('dialog');
const repo = 'https://raw.githubusercontent.com/bibek-cse/NewsInShorts/';
const wireBase = repo + 'wire/';
// The production Pages site serves main. Videos and the feed are published separately.
const edition = repo + 'gh-pages/';
const hosted = location.hostname==='bibek-cse.github.io' && location.pathname.startsWith('/NewsInShorts/');
const site = 'https://bibek-cse.github.io/NewsInShorts/';
let media = (hosted ? edition : '')+'media/';
const paths = {
  home:'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
  clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
  bookmark:'M5 5q0-2 2-2h10q2 0 2 2v16l-7-5-7 5Z',
  model:'M12 2 3 7v10l9 5 9-5V7ZM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
  paper:'M14 2H6Q4 2 4 4v16q0 2 2 2h12q2 0 2-2V8ZM14 2v6h6M8 12h8m-8 5h6',
  lab:'M9 3H6m3 0v7L3 20q-.5 1 1 1h16q1.5 0 1-1l-6-10V3m0 0h3M9 3h6M7 14h10',
  medicine:'M2 12h5l3-8 4 16 3-8h5',
  chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
  research:'M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0m-2 6 6 6M7 11l3-3 3 2',
  spark:'M12 2q1 9 10 10-9 1-10 10Q11 13 2 12 11 11 12 2Z',
  anthropic:'M2 20 8 4h3l6 16M4 15h11M16 4l6 16',
  globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2Q3 12 12 22 21 12 12 2',
  youtube:'M2 12Q2 5 5 5h14q3 0 3 7t-3 7H5q-3 0-3-7ZM10 9l5 3-5 3Z',
  external:'M6 18 18 6M7 6h11v11',chevron:'M9 5l7 7-7 7',down:'M5 9l7 7 7-7',up:'M5 15l7-7 7 7',
  share:'M3 20q.5-11 11-12V3l8 8-8 8v-5q-7 0-11 6Z',
  book:'M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15',
  download:'M12 3v12m-5-5 5 5 5-5M3 16v5h18v-5',
  menu:'M3 6h18M3 12h14M3 18h18', close:'M6 6l12 12M6 18 18 6',
  muted:'M3 9h4l6-5v16l-6-5H3ZM17 10l5 5m0-5-5 5',sound:'M2 9h4l6-5v16l-6-5H2ZM16 9q3 3 0 6M19 5q6 7 0 14',
  repo:'M6 3h11a1 1 0 0 1 1 1v14H7a2 2 0 0 0 0 4h11M6 3a2 2 0 0 0-2 2v14m3-5h7',
  trophy:'M7 3h10v7a5 5 0 0 1-10 0ZM7 5H3q0 5 4 6M17 5h4q0 5-4 6M12 15v4m-4 2h8', flag:'M5 22V3h13l-3 5 3 5H5', bank:'M3 9l9-6 9 6ZM5 9v9m5-9v9m4-9v9m5-9v9M3 21h18',
  cloud:'M7 19a5 5 0 1 1 1-9.9 6 6 0 0 1 11.5 2A4 4 0 0 1 18 19Z', pin:'M12 22q7-8 7-13a7 7 0 1 0-14 0q0 5 7 13M12 12a3 3 0 1 0 0-6 3 3 0 1 0 0 6',
  bulb:'M9 18h6m-5 3h4M12 3a6 6 0 0 0-3 11v4h6v-4a6 6 0 0 0-3-11Z', bars:'M4 21V11m6 10V3m6 18v-8m5 8H2',
  grid:'M4 3h6v8H4zM14 3h6v5h-6zM14 12h6v9h-6zM4 15h6v6H4z', reel:'M5 3h14v18H5zM10 8.5v7l5.5-3.5Z',
  play:'M6 4v16l14-8Z',full:'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5'
};
const svg = name => '<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+paths[name]+'"/></svg>';
const icon = name => '<i>'+svg(name)+'</i>';
const esc = val => String(val ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Two parts: Global News and AI News. Everything else is a topic inside one of them.
const filters = {
  all:['For you','home'], latest:['Latest','clock'], saved:['Saved','bookmark'],
  World:['Global News','globe'], AI:['AI News','chip'],
  sports:['Sports','trophy'], conflict:['Conflict & peace','flag'], economy:['Economy & trade','bank'], climate:['Climate','cloud'],
  space:['Space','globe'], discovery:['Discoveries','bulb'], business:['Business','bars'], culture:['Culture & nature','spark'],
  usa:['USA','pin'], japan:['Japan','pin'], russia:['Russia','pin'], india:['India','pin'], uk:['UK','pin'], france:['France','pin'],
  learn:['How it works','bulb'], race:['AI race','trophy'], ranking:['Best AI models','bars'], chips:['Chips & Taiwan','chip'], around:['AI by country','globe'],
  use:['Using AI well','spark'], papers:['New papers','paper'], medicine:['AI in medicine','medicine'], Trending:['GitHub projects','repo']
};
const parts = {
  World:['World','sports','usa','india','japan','russia','uk','france','conflict','economy','business','climate','space','discovery','culture'],
  AI:['AI','learn','race','ranking','chips','around','use','papers','medicine','Trending']
};
const partOf = key => Object.keys(parts).find(p=>parts[p].includes(key));
const langs = {en:'English',hi:'हिन्दी',bn:'বাংলা'};
// The feed carries the current list. This copy is the fallback, and a test keeps it equal to config/sources.yaml.
let publishers = {"OpenAI": ["openai.com"], "Anthropic": ["anthropic.com"], "Google DeepMind": ["deepmind.google", "blog.google"], "Google Research": ["research.google"], "Hugging Face": ["huggingface.co"], "MIT News": ["news.mit.edu"], "arXiv": ["arxiv.org"], "BBC News": ["bbc.co.uk", "bbc.com", "bbci.co.uk"], "The Guardian": ["theguardian.com"], "TechCrunch": ["techcrunch.com"], "The Verge": ["theverge.com"], "Ars Technica": ["arstechnica.com"], "IEEE Spectrum": ["spectrum.ieee.org"], "MIT Technology Review": ["technologyreview.com"], "Wired": ["wired.com"], "The Register": ["theregister.com"], "The Decoder": ["the-decoder.com"], "CNBC": ["cnbc.com"], "Euronews": ["euronews.com"], "The Japan Times": ["japantimes.co.jp"], "Taipei Times": ["taipeitimes.com"], "The Korea Herald": ["koreaherald.com"], "The Straits Times": ["straitstimes.com"], "NVIDIA": ["nvidia.com"], "Wikipedia": ["en.wikipedia.org"], "Arena": ["huggingface.co"], "Claude Docs": ["docs.claude.com", "platform.claude.com"], "Google AI for Developers": ["ai.google.dev", "aistudio.google.com"], "ASML": ["asml.com"], "IBM": ["ibm.com"], "US Department of Energy": ["energy.gov"], "WHO": ["who.int"], "Al Jazeera": ["aljazeera.com"], "DW": ["dw.com"], "NPR": ["npr.org"], "France 24": ["france24.com"], "The Hindu": ["thehindu.com"], "NDTV": ["ndtv.com", "feeds.feedburner.com"], "CBS News": ["cbsnews.com"], "PBS News": ["pbs.org"], "Sky News": ["sky.com", "skynews.com"], "CNA": ["channelnewsasia.com"], "ABC News": ["abcnews.go.com", "abcnews.com"], "The Moscow Times": ["themoscowtimes.com"], "Hindustan Times": ["hindustantimes.com"], "RFI": ["rfi.fr"], "NASA": ["nasa.gov", "science.nasa.gov"], "Sky Sports": ["skysports.com"], "ChessBase": ["chessbase.com"], "FIDE": ["fide.com"], "GitHub": ["github.com", "api.github.com"]};
const sections = {World:'Global News', AI:'AI News', Trending:'GitHub project'};
function trusted(ref) {
  try {
    const u = new URL(ref.url);
    return u.protocol === 'https:' && !u.port && !u.username && !u.password &&
      publishers[ref.publisher]?.some(h => u.hostname === h || u.hostname.endsWith('.'+h));
  } catch {return false}
}
function read(key, fallback) {
  try {return JSON.parse(localStorage.getItem('nis.ai.'+key)) ?? fallback} catch {return fallback}
}
function write(key, value) {
  try {localStorage.setItem('nis.ai.'+key,JSON.stringify(value))} catch {notice('Storage is unavailable in this browser')}
}
let language = read('language','en'), auto = read('auto',true), saved = new Set(read('saved',[]));
// For you learns on this device (foryou.js). The small language model (agent.js) joins in the installed app, or when switched on.
const taste = createForYou(localStorageOrNothing()), installed = matchMedia('(display-mode: standalone)').matches || navigator.standalone;
let personal = read('personal',true), smart = read('smart',!!installed), shown = 0, agent;
function localStorageOrNothing() {try {return localStorage} catch {return {getItem(){},setItem(){},removeItem(){}}}}
let muted = true, filter = 'all', list = [], library = [], active = -1, stopped = false, pending = false;
let view = 'reels', toastTimer, tick, lastTick, desired = location.hash.slice(1);
const current = () => list[active];
const card = () => stream.children[active];
const picture = s => s.post ? media+s.id+'-post.jpg' : s.poster;
const page = s => s.brief ? site+'#'+s.id : site+'news/'+s.id+'.html';
const clock = n => Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
const stamp = n => new Date(n*1000).toLocaleDateString('en-IN',{day:'numeric',month:'short'});
const canonical = url => url.split(/[?#]/)[0].replace(/\/$/,'').replace(/(arxiv\.org\/abs\/\d+\.\d+)v\d+$/,'$1');
const title = s => s.hook || s.title;
const badge = ['ranking','learn','sports','chips','race','usa','india','japan','russia','uk','france','medicine'];
const category = s => s.preprint ? 'Preprint' : s.domain==='Trending' ? sections.Trending : (filters[badge.find(k=>s.topics.includes(k))]?.[0] || sections[s.domain]);
const inside = (s,key) => key===s.domain || key==='AI' && s.domain==='Trending' || s.topics.includes(key) && (partOf(key)==='World') === (s.domain==='World');
function notice(text) {
  $('#toast').textContent = text; $('#toast').className = 'show';
  clearTimeout(toastTimer); toastTimer = setTimeout(()=>$('#toast').className='',2200);
}
function normalize(data, brief) {
  const rows = [];
  for (const x of data || []) {
    const refs = brief ? [x] : x.sources;
    if (!sections[x.domain] || !/^[\w-]+$/.test(x.id) || x.paid || x.outlet || !refs?.length ||
        !refs.every(r => !r.outlet && trusted(r)) || !title(x)) continue;
    if (brief && (!x.lines?.length || !/^w-[a-z0-9]+\.webp$/.test(x.img) || !x.w || !x.h ||
        x.published < Date.now()/1000 - 7*86400)) continue;
    // The transition from the old archive only accepts AI-tagged stories or the original ChatGPT film.
    if (x.domain==='AI' && !x.topics?.length && !/chatgpt/i.test(refs[0].title)) continue;
    const lines = brief ? x.lines.slice(0,4) : [];
    rows.push({...x,added:Math.min(x.added,Date.now()/1000),brief,refs,lines,topics:x.topics?.length ? x.topics : ['models','technology'],
      pair:x.pair || x.id,publisher:refs[0].publisher,preprint:refs[0].publisher==='arXiv'||x.preprint,
      poster:brief ? wireBase+x.img : media+x.id+'.jpg',url:refs[0].url,
      seconds:brief ? lines.reduce((sum,l)=>sum+Math.max(5,l.t.split(/\s+/).length/2.7),4) : x.duration||0});
  }
  return rows;
}
function menu() {
  // A topic shows up once it has a story.
  const row = key => '<button data-filter="'+key+'">'+icon(filters[key][1])+filters[key][0]+'</button>';
  const topics = p => parts[p].filter((k,i)=>!i || k===filter || library.some(s=>inside(s,k))).map(row).join('');
  return ['all','latest','saved'].map(row).join('')+'<button data-action="posts">'+icon('grid')+'Picture posts</button>'+
    '<h3>Global</h3>'+topics('World')+'<h3>Artificial intelligence</h3>'+topics('AI');
}
function highlight() {
  $$('[data-filter]').forEach(b => {
    b.classList.toggle('active',b.dataset.filter===filter);
    b.setAttribute('aria-pressed',String(b.dataset.filter===filter));
  });
  // Phones: the part on top, its topics as chips below.
  const part = partOf(filter), chips = part ? parts[part].filter((k,i)=>!i || k===filter || library.some(s=>inside(s,k))) : [];
  $$('#tabs [data-filter]').forEach(b=>b.classList.toggle('active',b.dataset.filter===(part||filter)));
  $('#chips').innerHTML = chips.length>1 ? chips.map((k,i)=>'<button data-filter="'+k+'" class="'+(k===filter?'active':'')+'">'+(i?filters[k][0]:'All')+'</button>').join('') : '';
  document.documentElement.classList.toggle('chips',chips.length>1);
  const on = $('#chips .active');
  if (on) $('#chips').scrollLeft = on.offsetLeft-($('#chips').clientWidth-on.offsetWidth)/2;
  document.body.classList.toggle('posts',view==='posts');
  $('#posts').hidden = view!=='posts';
  $$('[data-action=posts]').forEach(b=>{
    b.classList.toggle('on',view==='posts'); b.setAttribute('aria-pressed',String(view==='posts'));
  });
  $('#lang').textContent = langs[language];
  $('#auto').setAttribute('aria-checked',String(auto));
}
function makeList() {
  const picks = new Map();
  const rank = s => s.id===desired ? 5 : s.brief ? 0 : s.lang===language ? 3 : s.lang==='en' ? 2 : 1;
  for (const s of library) {
    if (filter==='saved' ? !saved.has(s.pair) :
        !['all','latest'].includes(filter) && !inside(s,filter)) continue;
    const key = canonical(s.url);
    const old = picks.get(key);
    if (!old || rank(s)>rank(old)) picks.set(key,s);
  }
  const rows = [...picks.values()];
  if (filter==='latest') rows.sort((a,b)=>(b.published||b.added)-(a.published||a.added));
  return filter==='all' && personal ? taste.arrange(rows) : rows;
}
function markup(s) {
  const body = s.brief ? '<div class="reader"><small>'+esc(s.publisher)+' · '+(s.preprint?'Preprint':'Quick read')+'</small><div class="paper"><div></div></div><strong></strong></div>'
    : '<img class="wash" alt="" loading="lazy"><video playsinline preload="none" muted></video>';
  return '<article lang="'+esc(s.lang)+'" aria-label="'+esc(title(s))+'">'+
    '<div class="frame"><button class="screen" data-action="toggle" aria-label="Pause">'+body+'<i class="paused" hidden>'+svg('play')+'</i></button></div>'+
    '<div class="info"><div class="meta"><span>'+esc(s.publisher)+' · '+esc(category(s))+' · '+esc(langs[s.lang])+'</span><h1>'+esc(title(s))+'</h1></div>'+
    '<div class="seek"><input aria-label="Seek reel" type="range" min="0" max="1000" value="0"><span>'+clock(s.seconds)+'</span></div></div></article>';
}
// Every story of the open tab as a picture post. A tap opens the post with its text, sources and reel.
function posts() {
  $('#posts').innerHTML = '<div class="posts-head"><h2>'+esc(filters[filter][0])+' · Posts</h2><button data-action="posts">'+icon('reel')+'Watch reels</button></div>'+
    (list.length ? '<div class="grid">'+list.map((s,i)=>'<button class="post" data-post="'+i+'" lang="'+esc(s.lang)+'"><span class="cover'+(s.brief?' page':'')+'"><img loading="lazy" decoding="async" alt="" src="'+esc(picture(s))+'"></span>'+
      '<span class="category">'+esc(category(s))+'</span><strong>'+esc(title(s))+'</strong><span class="by">'+esc(s.publisher)+' · '+stamp(s.published||s.added)+'</span></button>').join('')+'</div>'
      : '<p class="muted">Nothing here yet.</p>');
  $('#posts').scrollTop = 0;
}
function openPost(n) {
  const s=list[n];
  if (s.brief) {actions.posts(s.id);return}
  sheet('Post','<img class="big" alt="'+esc(title(s))+'" src="'+esc(picture(s))+'"><button class="main" data-play="'+esc(s.id)+'">'+icon('play')+'Play the reel</button>'+
    '<div class="pair"><a href="'+esc(page(s))+'">'+icon('book')+'Full story</a><button data-share="'+n+'">'+icon('share')+'Share</button></div><p>'+esc(s.text)+'</p>'+
    s.refs.map(r=>'<a class="ref" target="_blank" rel="noopener noreferrer" href="'+esc(r.url)+'"><span><small>'+esc(r.publisher)+'</small>'+esc(r.title)+'</span>'+icon('external')+'</a>').join(''));
}
function display(keep) {
  noted(); halt(); active = -1; $('#menu').innerHTML=menu(); highlight(); list = makeList();
  stream.setAttribute('aria-busy','false');
  $('#tools').hidden = !list.length;
  if (view==='posts') {posts();return}
  if (!list.length) {
    const isSaved = filter==='saved';
    stream.innerHTML = '<div class="empty">'+icon(isSaved?'bookmark':'clock')+'<h2>'+
      (isSaved?'No saved reels yet':'No reels here yet')+'</h2><p class="muted">'+
      (isSaved?'Tap Save on a reel to find it here.':'Check back after the next news scan.')+
      '</p><button '+(filter==='all'?'data-action="retry">Try again':'data-filter="all">Browse all reels')+'</button></div>';
    queue(); return;
  }
  stream.innerHTML = list.map(markup).join('');
  const n = Math.max(0,list.findIndex(s=>s.id===desired || s.pair===keep));
  stream.scrollTop = n * stream.clientHeight;
  wanted(n);
  desired = '';
}
function queue() {
  const rest = list.slice(active+1,active+41);
  $('#suggestions').innerHTML = rest.map((s,i) => '<button class="suggestion" data-index="'+(active+1+i)+'">'+
    '<span class="thumb"><img loading="lazy" alt="" src="'+esc(s.poster)+'"><small>'+ (s.brief?'Read':clock(s.seconds))+'</small></span>'+
    '<span><span class="category">'+esc(category(s))+'</span><strong>'+esc(title(s))+'</strong>'+
    '<span class="by">'+esc(s.publisher)+' · '+stamp(s.published||s.added)+'</span></span></button>').join('') ||
    (list.length?'<p class="muted">You’re caught up.</p><button class="suggestion" data-index="0"><strong>Back to the first reel ↑</strong></button>':'');
  $('[data-action=prev]').disabled = active<=0;
  $('[data-action=next]').disabled = active>=list.length-1;
}
function controls() {
  $$('[data-action=mute]').forEach(b=>{
    b.querySelector('i').innerHTML=svg(muted?'muted':'sound'); b.setAttribute('aria-label',muted?'Unmute':'Mute');
  });
  if (!current()) return;
  const s=current(), b=$('[data-action=save]'), on=saved.has(s.pair);
  b.setAttribute('aria-pressed',String(on)); b.classList.toggle('on',on);
  b.querySelector('small').textContent=on?'Saved':'Save';
  $('#download').hidden=s.brief;
  $('#download').href=media+s.id+'.mp4';
  card().querySelector('.paused').hidden=!stopped;
  card().querySelector('.screen').setAttribute('aria-label',stopped?'Play':'Pause');
}
function go(n) {
  if (!list[n]) return;
  stream.scrollTo({top:n*stream.clientHeight,behavior:Math.abs(n-active)>1 || matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
}
function progress(seconds,total) {
  if (!total || !card()) return;
  const bar=card().querySelector('input');
  bar.value = seconds*1000/total;
  bar.style.setProperty('--played', bar.value/10+'%');
  bar.nextElementSibling.textContent=clock(Math.max(0,Math.ceil(total-seconds)));
}
function finished() {
  current().done=true;
  if (auto && active+1<list.length) go(active+1);
  else {stopped=true;halt();controls()}
}
function halt() {
  clearInterval(tick); window.speechSynthesis?.cancel();
  card()?.querySelector('video')?.pause();
}
function play() {
  const s=current();
  if (!s || stopped || document.hidden || dialog.open || view==='posts') return;
  if (s.brief) {
    clearInterval(tick);
    if ((s.time||0)>=s.seconds) s.time=0;
    lastTick=performance.now(); showLine(true);
    tick=setInterval(()=>{
      const now=performance.now();
      s.time=(s.time||0)+(now-lastTick)/1000; lastTick=now;
      showLine(); if (s.time>=s.seconds) finished();
    },100);
    return;
  }
  const v=card().querySelector('video');
  v.muted=muted;
  if (v.ended) v.currentTime=0;
  v.play().catch(err=>{
    if (s!==current() || err.name==='AbortError') return;
    if (!muted && err.name==='NotAllowedError') {muted=true;controls();play();return}
    stopped=true;controls();
    if (err.name==='NotSupportedError') notice('Can’t play this video. Open Source to read it.');
  });
}
// Each line points to the original page in CSS pixels. Keep the first line of the quote in view.
function showLine(force=false) {
  const s=current(), time=s.time||0;
  progress(time,s.seconds);
  let at=4, row=-1;
  for (let i=0;i<s.lines.length && time>=at;i++) {row=i;at+=Math.max(5,s.lines[i].t.split(/\s+/).length/2.7)}
  if (!force && s.row===row) return;
  s.row=row;
  const line=s.lines[row], text=line?.t || title(s), paper=card().querySelector('.paper>div');
  const caption=card().querySelector('.reader strong');
  caption.textContent=text;
  caption.style.fontSize='';
  let size=parseFloat(getComputedStyle(caption).fontSize);
  while (size>13 && caption.scrollHeight>caption.clientHeight+1) caption.style.fontSize=(--size)+'px';
  paper.innerHTML='<img alt="" src="'+esc(s.poster)+'">'+(line?.b||[]).map(([x,y,w,h])=>
    '<b style="left:'+x*100/s.w+'%;top:'+y*100/s.h+'%;width:'+w*100/s.w+'%;height:'+h*100/s.h+'%"></b>').join('');
  paper.style.aspectRatio=s.w+'/'+s.h;
  const y=Math.max(0,(line?.b?.[0]?.[1]||0)-18);
  paper.style.transform='translateY(-'+y*100/s.h+'%)';
  window.speechSynthesis?.cancel();
  if (!muted && !stopped && window.speechSynthesis) {
    const voice=new SpeechSynthesisUtterance(text);voice.lang='en-US';speechSynthesis.speak(voice);
  }
}
// What was just left behind: how much of it played, and for how long it was there.
function noted() {
  const s=current(), v=card()?.querySelector('video');
  if (!s || !personal || !shown) return;
  const at=s.brief ? s.time||0 : v?.currentTime||0, all=s.brief ? s.seconds : v?.duration||s.seconds;
  taste.left(s, s.done ? 1 : all ? at/all : 0, (performance.now()-shown)/1000);
  shown=0;
}
// Compares the headlines with the liked ones in the background. The new order shows the next time the list opens.
function think() {
  if (!smart || !personal || agent || taste.likes.length<3 || !navigator.onLine || navigator.connection?.saveData) return;
  const items=library.filter(s=>s.refs[0].title).map(s=>({id:s.id,title:s.refs[0].title})).slice(0,160);
  if (!items.length) return;
  try {agent=new Worker('agent.js',{type:'module'})} catch {return}
  agent.onmessage=e=>{if (e.data.near) taste.near(e.data.near);agent.terminate()};
  agent.onerror=()=>agent.terminate();
  agent.postMessage({likes:taste.likes,items});
}
function wanted(n) {
  if (!list[n] || active===n) return;
  noted();
  halt(); active=n; stopped=false; shown=performance.now();
  const s=current(), node=card();
  [...stream.children].forEach((el,i)=>{
    const v=el.querySelector('video');
    el.inert=i!==n;
    if (!v) return;
    if (Math.abs(n-i)<=1) {
      v.poster=list[i].poster;
      el.querySelector('.wash').src=v.poster;
    } else if (v.hasAttribute('src')) {
      v.removeAttribute('src'); v.load();
    }
  });
  const v=node.querySelector('video');
  if (v) {
    if (!v.hasAttribute('src')) v.src=media+s.id+'.mp4';
    v.ontimeupdate=v.onloadedmetadata=()=>{if (s===current()) progress(v.currentTime,v.duration)};
    v.onended=()=>{if (s===current()) finished()};
  }
  history.replaceState(null,'','#'+s.id);
  document.title=title(s)+' • NewsInShorts';
  queue(); controls(); play();
}
stream.addEventListener('scroll',()=>{
  if (!pending) requestAnimationFrame(()=>{pending=false;wanted(Math.round(stream.scrollTop/stream.clientHeight))});
  pending=true;
},{passive:true});
stream.addEventListener('input', e=>{
  const v=card().querySelector('video'), s=current();
  if (v && v.duration) v.currentTime=e.target.value*v.duration/1000;
  else if (s.brief) {s.time=e.target.value*s.seconds/1000;showLine(true)}
});
function sheet(heading, body) {
  halt();
  $('#heading').textContent=heading; $('#sheet').innerHTML=body;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
}
function source() {
  const s=current();
  let html='<h3>'+esc(title(s))+'</h3>';
  if (s.preprint) html+='<p>This is an arXiv preprint. Peer review has not been verified.</p>';
  if (!s.brief) {
    html+='<p>'+esc(s.text)+'</p><p>'+(s.narrator&&s.narrator!=='Diya'&&s.lang!=='bn'?'Voice by '+esc(s.narrator):'Narrated by an AI voice')+(s.music?'<br>Music: “'+esc(s.music.title)+'” by '+esc(s.music.artist)+', '+esc(s.music.licence):'')+'</p>';
    for (const photo of s.photos||[]) {
      if (photo.credit) html+='<p>'+esc(photo.credit)+'</p>';
    }
  }
  s.refs.forEach((r,i)=>{
    const quotes=s.brief?s.lines.map(l=>l.t):(s.proof||[]).filter(p=>p.source===i).map(p=>p.quote);
    html+='<a class="link" target="_blank" rel="noopener noreferrer" href="'+esc(r.url)+'">Read on '+esc(r.publisher)+icon('external')+'</a>'+
      '<strong>'+esc(r.title)+'</strong><p>'+esc(r.date||stamp(s.published||s.added))+'</p>'+
      [...new Set(quotes)].map(q=>'<blockquote>'+esc(q)+'</blockquote>').join('');
  });
  sheet('Original source',html);
}
// Download cross-origin videos as a local blob so mobile browsers keep the file name.
$('#download').addEventListener('click',async e=>{
  const link=e.currentTarget;
  if (link.origin===location.origin) return;
  e.preventDefault();
  if (link.hasAttribute('aria-busy')) return;
  const url=link.href, name=current().id+'.mp4';
  link.setAttribute('aria-busy','true');
  notice('Preparing MP4…');
  try {
    const response=await fetch(url);
    if (!response.ok) throw Error('Download unavailable');
    const file=URL.createObjectURL(await response.blob());
    const save=document.createElement('a');
    save.href=file;save.download=name;
    document.body.appendChild(save);save.click();save.remove();
    setTimeout(()=>URL.revokeObjectURL(file),60000);
    notice('MP4 ready');
  } catch {notice('Download unavailable. Please try again.')}
  finally {link.removeAttribute('aria-busy')}
});
async function share(s=current()) {
  const url=page(s);
  try {
    if (navigator.share) await navigator.share({title:title(s),url});
    else {await navigator.clipboard.writeText(url);notice('Story link copied')}
    if (personal) taste.learn(s,1.5);
  } catch (e) {
    if (e.name!=='AbortError') {
      sheet('Share this reel','<input class="url" aria-label="Story link" readonly value="'+esc(url)+'">');
      $('.url').select();
    }
  }
}
const actions={
  browse() {
    sheet('Browse sections','<div class="options">'+menu()+'<h3>Settings</h3><button data-action="language">'+icon('globe')+langs[language]+
      '</button><button data-action="auto">'+icon('play')+'Autoplay · '+(auto?'On':'Off')+'</button>'+
      '<button data-action="personal">'+icon('home')+'For you learns here · '+(personal?'On':'Off')+'</button>'+
      (personal?'<button data-action="smart">'+icon('chip')+'Compare headlines with AI · '+(smart?'On':'Off')+'</button>':'')+
      (taste.count?'<button data-action="forget">'+icon('close')+'Forget what it learned</button>':'')+
      '<a href="https://www.youtube.com/@ainewsinshorts" rel="noopener" target="_blank">'+icon('youtube')+'YouTube'+icon('external')+'</a></div>');
    highlight();
  },
  language() {
    sheet('Audio language','<div class="options">'+Object.entries(langs).map(([id,label])=>
      '<button data-language="'+id+'" class="'+(id===language?'active':'')+'">'+label+'</button>').join('')+
      '</div><p>When a translation isn’t available, the English reel plays. Quick reads use your browser’s voice.</p>');
  },
  save() {
    const key=current().pair;
    saved.has(key)?saved.delete(key):saved.add(key);
    if (personal) taste.learn(current(),saved.has(key)?2:-1);
    write('saved',[...saved]); notice(saved.has(key)?'Saved to this device':'Removed from Saved');
    if (filter==='saved') display(); else controls();
  },
  mute() {
    muted=!muted; controls();
    if (!current()) return;
    if (current().brief) {
      if (!window.speechSynthesis && !muted) notice('Speech unavailable in this browser');
      showLine(true);
    } else card().querySelector('video').muted=muted;
  },
  toggle(){stopped=!stopped;controls();stopped?halt():play()},
  prev(){go(active-1)},next(){go(active+1)},
  auto(){auto=!auto;write('auto',auto);highlight();if(dialog.open)actions.browse()},
  async full(){try{if(document.fullscreenElement) await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{notice('Full screen unavailable')}},
  posts(id) {
    const keep=current()?.pair;
    view=id?'reels':view==='posts'?'reels':'posts';
    if (id) desired=id;
    if (dialog.open) dialog.close();
    display(keep);
  },
  personal(){personal=!personal;write('personal',personal);actions.browse();notice(personal?'For you learns on this device':'For you shows the editors’ order')},
  smart(){smart=!smart;write('smart',smart);actions.browse();if(smart){notice('A 45 MB model loads once, on this device');think()}},
  forget(){taste.reset();actions.browse();notice('Forgotten')},
  close(){dialog.close()},retry(){location.reload()},share(){share()},source
};
document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if (!b) {if(e.target===dialog)dialog.close();return}
  const d=b.dataset;
  if (d.action) actions[d.action]();
  else if (d.post) openPost(Number(d.post));
  else if (d.play) actions.posts(d.play);
  else if (d.share) share(list[d.share]);
  else if (d.index) go(Number(d.index));
  else if (d.filter) {filter=d.filter;dialog.close();display()}
  else if (d.language) {language=d.language;write('language',language);dialog.close();display(current()?.pair)}
});
document.addEventListener('keydown',e=>{
  if (dialog.open || view==='posts' || !current() || e.target.matches('input') || e.altKey || e.metaKey || e.ctrlKey) return;
  const action={ArrowDown:'next',ArrowUp:'prev',k:'toggle',m:'mute',' ':'toggle'}[e.key];
  if (!action || (e.key===' ' && e.target.closest('button'))) return;
  e.preventDefault();actions[action]();
});
dialog.addEventListener('close',play);
document.addEventListener('visibilitychange',()=>{
  if (document.hidden) {noted();halt()} else {shown=performance.now();play()}
});
window.addEventListener('resize',()=>{if(current())stream.scrollTop=active*stream.clientHeight});
// A link can open a reel (#id) or a section (#World).
function route() {
  desired=location.hash.slice(1);
  filter=Object.hasOwn(filters,desired)?desired:'all';
}
window.addEventListener('hashchange',()=>{route();view='reels';display()});
async function getJSON(url) {
  const response=await fetch(url,{cache:'no-cache',signal:AbortSignal.timeout(9500)});
  if (!response.ok) throw Error(response.status);
  return response.json();
}
async function start() {
  route();$('#menu').innerHTML=menu();highlight();
  $$('[data-icon]').forEach(el=>el.innerHTML=svg(el.dataset.icon));
  const wire=getJSON(wireBase+'wire.json').catch(()=>({}));
  try {
    let f;
    if (hosted) f=await getJSON(edition+'feed.json');
    else {
      try {f=await getJSON('feed.json')}
      catch {media=edition+'media/';f=await getJSON(edition+'feed.json')}
    }
    if (f.publishers) publishers=f.publishers;
    library=normalize(f.shorts,false);
  } catch {library=[]}
  const wait=!library.length || desired.startsWith('w-');
  if (!wait) display();
  const more=normalize((await wire).items,true);
  if (!more.length && !wait) return;
  library.push(...more);
  if (wait || view==='posts' || !current()) {display();return}
  // Append new briefs without interrupting a film that is already playing.
  const before=new Set(list.map(x=>canonical(x.url)));
  const extra=makeList().filter(x=>!before.has(canonical(x.url)));
  if (extra.length) {
    list.push(...extra);stream.insertAdjacentHTML('beforeend',extra.map(markup).join(''));
    for (let i=list.length-extra.length;i<list.length;i++) stream.children[i].inert=true;
    queue();
  }
}
start().then(()=>setTimeout(think,8000));
if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(()=>{});
