"""Read events.db, collapse cross-source duplicates, emit a self-contained
events.html with client-side filtering (date / genre tags / source / search)."""
import json
from collections import defaultdict

import config
import models

SOURCE_LABEL = {"ra": "Resident Advisor", "viralagenda": "Viral Agenda", "songkick": "Songkick", "xlr8r": "XLR8R", "curated": "✦ Curated", "instagram": "Instagram", "shotgun": "Shotgun", "arroz": "Arroz Estúdios"}

# Where each adapter actually gets its data, for the credit footer.
SOURCE_URL = {
    "ra": "https://ra.co/events/pt/lisbon",
    "shotgun": "https://shotgun.live/en/cities/lisbon",
    "songkick": "https://www.songkick.com/metro-areas/29228-portugal-lisbon",
    "viralagenda": "https://www.viralagenda.com/pt/lisboa",
    "arroz": "https://www.arrozestudios.pt/",
    "curated": "",
    "instagram": "https://www.instagram.com/",
    "xlr8r": "https://xlr8r.com/",
}


def _merge():
    conn = models.connect()
    models.init_db(conn)
    rows = models.fetch_all(conn)
    conn.close()

    groups = defaultdict(list)
    for r in rows:
        groups[r["dedup_key"]].append(r)

    merged = []
    for _, evs in groups.items():
        evs.sort(key=lambda e: 0 if e["source"] == "ra" else 1)
        primary = evs[0]
        sources = sorted({e["source"] for e in evs})
        tags, seen = [], set()
        for e in evs:
            for t in e["tags"]:
                if t not in seen:
                    seen.add(t); tags.append(t)
        tags.sort(key=lambda t: config.PRIMARY_TAGS.index(t)
                  if t in config.PRIMARY_TAGS else 999)
        image = next((e["image"] for e in evs if e["image"]), None)
        # Rank-1 links, unioned across whichever source supplied them.
        music, mseen = [], set()
        for e in evs:
            for m in e.get("music") or []:
                if m.get("url") and m["url"] not in mseen:
                    mseen.add(m["url"]); music.append(m)
        merged.append({
            "id": primary["dedup_key"],
            "music": music,
            "title": primary["title"],
            "date": primary["start_date"],
            "time": primary["start_time"] or "",
            "end": primary["end_date"] or "",
            "venue": primary["venue"] or "",
            "category": primary["category"] or "",
            "artists": primary["artists"] or "",
            "url": primary["url"] or "",
            "image": image or "",
            "price": primary["price"] or "",
            "attending": primary["attending"] or 0,
            "sources": sources,
            "tags": tags,
        })
    merged.sort(key=lambda e: (e["date"], e["time"]))
    return merged


def _sources_html(events):
    """Credit every site the data came from, with how much each contributed.
    Counts are real, so a source that is switched on but produces nothing
    (Instagram, Curated) says so rather than implying coverage it has not got."""
    counts = defaultdict(int)
    for e in events:
        for s in e["sources"]:
            counts[s] += 1

    out = []
    for key, label in SOURCE_LABEL.items():
        n = counts.get(key, 0)
        url = SOURCE_URL.get(key, "")
        clean = label.replace("✦ ", "")
        if n:
            tally = f"{n:,} events"
        elif key in ("curated",):
            tally = "hand-added, none yet"
        else:
            tally = "nothing — adapter off"
        name = (f"<a href='{url}' target='_blank' rel='noopener'>{clean}</a>"
                if url else clean)
        out.append(f"<span class='src1{'' if n else ' off'}'>{name}"
                   f"<em>{tally}</em></span>")
    return "".join(out)


def build():
    events = _merge()
    present = [t for t in config.PRIMARY_TAGS
               if any(t in e["tags"] for e in events)]
    from datetime import datetime
    html = (TEMPLATE
            .replace("__EVENTS_JSON__", json.dumps(events, ensure_ascii=False))
            .replace("__TAGS_JSON__", json.dumps(present))
            .replace("__SOURCELABEL_JSON__", json.dumps(SOURCE_LABEL))
            .replace("__DATE_FROM__", config.DATE_FROM.isoformat())
            .replace("__DATE_TO__", config.DATE_TO.isoformat())
            .replace("__SOURCES_HTML__", _sources_html(events))
            .replace("__GENERATED__", datetime.now().strftime("%Y-%m-%d %H:%M"))
            .replace("__COUNT__", str(len(events))))
    with open(config.VIEWER_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {config.VIEWER_PATH} with {len(events)} de-duplicated events")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lisbon Underground — events</title>
<style>
  :root{
    --bg:#0d0e12; --panel:#16181f; --panel2:#1d2029; --line:#2a2e3a;
    --ink:#e9ecf3; --mut:#8b91a3; --acc:#ff5c5c; --acc2:#5cc8ff; --chip:#242833;
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--ink);
    font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
  header{padding:22px 20px 10px;border-bottom:1px solid var(--line);position:sticky;top:0;
    background:linear-gradient(180deg,#0d0e12 70%,rgba(13,14,18,.92));z-index:5;backdrop-filter:blur(6px)}
  h1{margin:0;font-size:21px;letter-spacing:.3px}
  h1 span{color:var(--acc)}
  .sub{color:var(--mut);font-size:12.5px;margin-top:3px}
  .controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:14px}
  input[type=text],input[type=date]{background:var(--panel2);border:1px solid var(--line);
    color:var(--ink);border-radius:8px;padding:8px 10px;font-size:13.5px}
  input[type=text]{min-width:220px;flex:1}
  label.src{display:inline-flex;gap:6px;align-items:center;color:var(--mut);font-size:13px;
    background:var(--panel2);border:1px solid var(--line);padding:6px 10px;border-radius:8px;cursor:pointer}
  .chips{display:flex;flex-wrap:wrap;gap:7px;padding:12px 20px 4px}
  .chip{background:var(--chip);border:1px solid var(--line);color:var(--mut);border-radius:999px;
    padding:5px 12px;font-size:12.5px;cursor:pointer;user-select:none;text-transform:capitalize}
  .chip.on{background:var(--acc);border-color:var(--acc);color:#1a0606;font-weight:600}
  .chip.timechip.on{background:var(--acc2);border-color:var(--acc2);color:#050f18;font-weight:600}
  .bar{display:flex;justify-content:space-between;align-items:center;padding:8px 20px;color:var(--mut);font-size:12.5px}
  .bar a{color:var(--acc2);cursor:pointer;text-decoration:none}
  main{padding:4px 16px 60px;max-width:1100px;margin:0 auto}
  .day{margin:22px 4px 8px;font-size:13px;color:var(--acc2);font-weight:600;
    border-bottom:1px solid var(--line);padding-bottom:5px;text-transform:uppercase;letter-spacing:.6px}
  #sources{border-top:1px solid var(--line);margin-top:40px;padding:22px 20px 48px}
  .sheading{color:var(--mut);font-size:11px;text-transform:uppercase;
            letter-spacing:.1em;margin-bottom:12px}
  .slist{display:flex;flex-wrap:wrap;gap:8px}
  .src1{background:var(--card);border:1px solid var(--line);border-radius:8px;
        padding:8px 12px;font-size:13px;display:flex;flex-direction:column;gap:2px}
  .src1 a{color:var(--ink);text-decoration:none}
  .src1 a:hover{color:var(--acc2);text-decoration:underline}
  .src1 em{color:var(--mut);font-style:normal;font-size:11px}
  .src1.off{opacity:.45}
  .snote{color:var(--mut);font-size:11px;margin-top:14px;line-height:1.6}
  .musicrow{margin-top:7px;display:flex;flex-wrap:wrap;gap:5px}
  .mlink{background:#143a2a;border:1px solid #1d5740;color:#5cd6a0;
         border-radius:999px;padding:2px 10px;font-size:11px;text-decoration:none}
  .mlink:hover{background:#1d5740;color:#8ff0c2}
  .pickbox{width:17px;height:17px;accent-color:var(--acc);cursor:pointer;margin-top:3px}
  .card.picked{border-color:var(--acc)!important;background:#201a1d}
  #selbar{position:sticky;top:0;z-index:30;display:none;align-items:center;gap:12px;
          background:var(--acc);color:#1a0606;padding:10px 20px;font-weight:600;font-size:13px}
  #selbar.on{display:flex}
  #selbar button{background:#1a0606;color:#fff;border:none;border-radius:6px;
                 padding:6px 13px;font:inherit;font-weight:600;cursor:pointer}
  #selbar button:hover{background:#000}
  #selbar button.ghost{background:transparent;color:#1a0606;border:1px solid #1a0606}
  #selhint{font-weight:400;opacity:.85}
  .card{display:grid;grid-template-columns:26px 64px 1fr auto;gap:14px;align-items:start;
    background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:9px 0}
  .card:hover{border-color:#39405a}
  .datebox{text-align:center;background:var(--panel2);border-radius:9px;padding:7px 4px}
  .datebox .d{font-size:20px;font-weight:700;line-height:1}
  .datebox .m{font-size:10.5px;color:var(--mut);text-transform:uppercase;letter-spacing:.5px}
  .datebox .t{font-size:11px;color:var(--acc2);margin-top:4px}
  .mid .title{font-size:15.5px;font-weight:600;margin:0 0 3px}
  .mid .title a{color:var(--ink);text-decoration:none}
  .mid .title a:hover{color:var(--acc)}
  .meta{color:var(--mut);font-size:12.8px;margin-bottom:6px}
  .meta b{color:#c3c8d6;font-weight:600}
  .tagrow{display:flex;flex-wrap:wrap;gap:5px}
  .tag{background:#21252f;border:1px solid var(--line);color:#aeb6c8;border-radius:6px;
    padding:2px 7px;font-size:11px;text-transform:capitalize}
  .right{display:flex;flex-direction:column;align-items:flex-end;gap:6px}
  .srcpill{font-size:10.5px;padding:3px 8px;border-radius:999px;white-space:nowrap}
  .src-ra{background:#10222e;color:#5cc8ff;border:1px solid #1d4256}
  .src-viralagenda{background:#2a1530;color:#e08cff;border:1px solid #4a2356}
  .src-songkick{background:#1e1a10;color:#ffcc44;border:1px solid #4a3f10}
  .src-curated{background:#1a2e1a;color:#7dcc7d;border:1px solid #2d5c2d}
  .src-instagram{background:#2a1520;color:#f77fbe;border:1px solid #5a2540}
  .src-shotgun{background:#2e1a0a;color:#ff9d4d;border:1px solid #5c3315}
  .src-arroz{background:#1a2a24;color:#6fcf9e;border:1px solid #2d5c48}
  .go{font-size:12px;color:var(--acc);text-decoration:none;border:1px solid var(--line);
    padding:5px 10px;border-radius:8px;white-space:nowrap}
  .go:hover{background:var(--acc);color:#1a0606}
  .empty{text-align:center;color:var(--mut);padding:60px 20px}
  .att{font-size:11px;color:var(--mut)}
</style>
</head>
<body>
<header>
  <h1>Lisbon <span>Underground</span></h1>
  <div class="sub">__COUNT__ events · RA + Viral Agenda + Songkick + Shotgun + Arroz Estúdios · generated __GENERATED__</div>
  <div class="controls">
    <input type="text" id="q" placeholder="search title, venue, artist…">
    <input type="date" id="from">
    <span style="color:var(--mut)">→</span>
    <input type="date" id="to">
    <a id="resetDates" style="color:var(--mut);font-size:11px;text-decoration:underline;cursor:pointer">today →</a>
    <button type="button" id="weekendBtn" class="chip" style="cursor:pointer;border:none;font:inherit">This Weekend</button>
    <label class="src"><input type="checkbox" class="srcbox" value="ra" checked> RA</label>
    <label class="src"><input type="checkbox" class="srcbox" value="viralagenda" checked> Viral Agenda</label>
    <label class="src"><input type="checkbox" class="srcbox" value="songkick" checked> Songkick</label>
    <label class="src"><input type="checkbox" class="srcbox" value="curated" checked> ✦ Curated</label>
    <label class="src"><input type="checkbox" class="srcbox" value="instagram" checked> Instagram</label>
    <label class="src"><input type="checkbox" class="srcbox" value="shotgun" checked> Shotgun</label>
    <label class="src"><input type="checkbox" class="srcbox" value="arroz" checked> Arroz Estúdios</label>
  </div>
</header>
<div class="chips" id="timechips">
  <span style="color:var(--mut);font-size:12px;align-self:center;padding-left:4px">Time:</span>
  <span class="chip timechip" data-tod="afternoon">Afternoon 12–18</span>
  <span class="chip timechip" data-tod="evening">Evening 18–22</span>
  <span class="chip timechip" data-tod="night">Night 22+</span>
</div>
<div class="chips" id="chips"></div>
<div class="bar">
  <span id="status"></span>
  <a id="clear">clear filters</a>
</div>
<div id="selbar">
  <span id="selcount">0 selected</span>
  <button type="button" id="findMusic">♪ Find music for selected</button>
  <button type="button" class="ghost" id="clearSel">clear selection</button>
  <span id="selhint">saves gig-selection.json &mdash; then ask Claude "find music"</span>
</div>
<main id="list"></main>

<script>
const EVENTS = __EVENTS_JSON__;
const TAGS = __TAGS_JSON__;
const SRC = __SOURCELABEL_JSON__;
const MONTHS=["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"];
let active = new Set();
let activeTimes = new Set();

// --- event selection (tick boxes) ------------------------------------------
// Survives reopening the file, but is per-browser and never leaves this machine.
function loadPicked(){
  try{return new Set(JSON.parse(localStorage.getItem('gigPicked')||'[]'));}
  catch(err){return new Set();}
}
function savePicked(){
  try{localStorage.setItem('gigPicked',JSON.stringify([...picked]));}catch(err){}
}
let picked = loadPicked();

// Data was scraped on __GENERATED__, but this static file may be opened days
// or weeks later — default the date range to TODAY, not the scrape date, so
// stale-looking "0 events" empty states don't greet a reopened file.
function defaultDates(){
  const today=new Date(); today.setHours(0,0,0,0);
  const plus=new Date(today); plus.setDate(today.getDate()+7);
  const iso=d=>d.toISOString().slice(0,10);
  document.getElementById('from').value=iso(today);
  document.getElementById('to').value=iso(plus);
}
defaultDates();
document.getElementById('resetDates').onclick=()=>{defaultDates();render();};

const chipsEl=document.getElementById('chips');
TAGS.forEach(t=>{
  const c=document.createElement('span');c.className='chip';c.textContent=t;c.dataset.tag=t;
  c.onclick=()=>{c.classList.toggle('on');active.has(t)?active.delete(t):active.add(t);render();};
  chipsEl.appendChild(c);
});

document.querySelectorAll('.timechip').forEach(c=>{
  const tod=c.dataset.tod;
  c.onclick=()=>{c.classList.toggle('on');activeTimes.has(tod)?activeTimes.delete(tod):activeTimes.add(tod);render();};
});

function timeOfDay(t){
  if(!t) return null;
  const h=parseInt(t.split(':')[0],10);
  if(h>=12&&h<18) return 'afternoon';
  if(h>=18&&h<22) return 'evening';
  return 'night';
}

function fmtDay(iso){
  const d=new Date(iso+'T00:00:00');
  return d.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long'});
}
function srcPill(s){return `<span class="srcpill src-${s}">${SRC[s]||s}</span>`;}

function passes(e){
  const q=document.getElementById('q').value.toLowerCase().trim();
  const from=document.getElementById('from').value, to=document.getElementById('to').value;
  if(from && e.date<from) return false;
  if(to && e.date>to) return false;
  const srcs=[...document.querySelectorAll('.srcbox:checked')].map(b=>b.value);
  if(!e.sources.some(s=>srcs.includes(s))) return false;
  if(active.size && !e.tags.some(t=>active.has(t))) return false;
  if(activeTimes.size){const tod=timeOfDay(e.time);if(tod&&!activeTimes.has(tod))return false;}
  if(q){
    const hay=(e.title+' '+e.venue+' '+e.artists+' '+e.category).toLowerCase();
    if(!hay.includes(q)) return false;
  }
  return true;
}

function render(){
  const list=document.getElementById('list');
  const shown=EVENTS.filter(passes);
  document.getElementById('status').textContent=
    `${shown.length} of ${EVENTS.length} events`+(active.size?` · ${[...active].join(', ')}`:'');
  if(!shown.length){list.innerHTML='<div class="empty">No events match these filters.</div>';return;}
  let html='', curDay='';
  for(const e of shown){
    if(e.date!==curDay){curDay=e.date;html+=`<div class="day">${fmtDay(e.date)}</div>`;}
    const d=new Date(e.date+'T00:00:00');
    const tags=e.tags.map(t=>`<span class="tag">${t}</span>`).join('');
    const artists=e.artists?` · ${e.artists}`:'';
    const att=e.attending?`<span class="att">${e.attending} going</span>`:'';
    const end=(e.end&&e.end!==e.date)?` → ${e.end}`:'';
    html+=`<div class="card${picked.has(e.id)?' picked':''}" data-id="${esc(e.id)}">
      <div><input type="checkbox" class="pickbox" data-id="${esc(e.id)}"${picked.has(e.id)?' checked':''}></div>
      <div class="datebox"><div class="d">${d.getDate()}</div>
        <div class="m">${MONTHS[d.getMonth()]}</div>
        ${e.time?`<div class="t">${e.time}</div>`:''}</div>
      <div class="mid">
        <div class="title">${e.url?`<a href="${e.url}" target="_blank" rel="noopener">${esc(e.title)}</a>`:esc(e.title)}</div>
        <div class="meta">${e.venue?`<b>${esc(e.venue)}</b>`:''}${end}${artists?esc(artists):''}${e.category&&!e.artists?' · '+esc(e.category):''}</div>
        <div class="tagrow">${tags}</div>
        ${musicRow(e)}
      </div>
      <div class="right">${e.sources.map(srcPill).join('')}${att}
        ${e.url?`<a class="go" href="${e.url}" target="_blank" rel="noopener">open ↗</a>`:''}</div>
    </div>`;
  }
  list.innerHTML=html;
}
function esc(s){return (s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}

// Rank-1 links captured at scrape time: the promoter's own, straight from the
// source. No searching, no guessing about which account is which.
function musicRow(e){
  const m = e.music || [];
  if(!m.length) return '';
  const seen = new Set();
  const out = m.map(x=>{
    const host = x.url.includes('bandcamp') ? 'Bandcamp'
               : x.url.includes('mixcloud') ? 'Mixcloud' : 'SoundCloud';
    const key = x.name+'|'+host;
    if(seen.has(key)) return ''; seen.add(key);
    const where = x.where ? ` · ${esc(x.where)}` : '';
    return `<a class="mlink" href="${esc(x.url)}" target="_blank" rel="noopener"
             title="${esc(x.via||'')}${where}">&#9834; ${esc(x.name)}</a>`;
  }).join('');
  return `<div class="musicrow">${out}</div>`;
}

// --- selection bar ---------------------------------------------------------
function updateSelBar(){
  const bar=document.getElementById('selbar');
  bar.classList.toggle('on', picked.size>0);
  document.getElementById('selcount').textContent =
    picked.size+' selected';
}
document.getElementById('list').addEventListener('change',ev=>{
  const box=ev.target.closest('.pickbox'); if(!box) return;
  const id=box.dataset.id;
  box.checked?picked.add(id):picked.delete(id);
  box.closest('.card').classList.toggle('picked',box.checked);
  savePicked(); updateSelBar();
});
document.getElementById('clearSel').onclick=()=>{
  picked.clear(); savePicked(); updateSelBar(); render();
};
document.getElementById('findMusic').onclick=()=>{
  const chosen=EVENTS.filter(e=>picked.has(e.id));
  if(!chosen.length) return;
  const payload={
    exported: new Date().toISOString(),
    count: chosen.length,
    events: chosen.map(e=>({
      title:e.title, date:e.date, time:e.time, venue:e.venue,
      artists:e.artists, genres:e.category, price:e.price,
      url:e.url, sources:e.sources, image:e.image
    }))
  };
  const text=JSON.stringify(payload,null,2);
  // 1. download it so a script can pick it up
  const blob=new Blob([text],{type:'application/json'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);
  a.download='gig-selection.json';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),2000);
  // 2. clipboard too, so it can just be pasted into chat
  try{ navigator.clipboard.writeText(text); }catch(err){}
  const hint=document.getElementById('selhint');
  hint.textContent='saved + copied to clipboard — now run findmusic.bat, or paste into Claude';
  setTimeout(()=>{hint.innerHTML='saves gig-selection.json &mdash; then ask Claude "find music"';},6000);
};

document.getElementById('q').oninput=render;
document.getElementById('from').onchange=render;
document.getElementById('to').onchange=render;
document.getElementById('weekendBtn').onclick=()=>{
  const today=new Date(); today.setHours(0,0,0,0);
  const dow=today.getDay(); // Sun=0..Sat=6
  let toFri;
  if(dow===5) toFri=0; else if(dow===6) toFri=-1; else if(dow===0) toFri=-2; else toFri=5-dow;
  const fri=new Date(today); fri.setDate(today.getDate()+toFri);
  const sun=new Date(fri); sun.setDate(fri.getDate()+2);
  const iso=d=>d.toISOString().slice(0,10);
  document.getElementById('from').value=iso(fri);
  document.getElementById('to').value=iso(sun);
  render();
};
document.querySelectorAll('.srcbox').forEach(b=>b.onchange=render);
document.getElementById('clear').onclick=()=>{
  document.getElementById('q').value='';
  document.querySelectorAll('.srcbox').forEach(b=>b.checked=true);
  document.querySelectorAll('.chip.on').forEach(c=>c.classList.remove('on'));
  active.clear();activeTimes.clear();defaultDates();render();
};
render();
updateSelBar();
</script>
<footer id="sources">
  <div class="sheading">Where this comes from</div>
  <div class="slist">__SOURCES_HTML__</div>
  <div class="snote">Scraped __GENERATED__. Each listing links back to its
    original source. Event data belongs to the sites above.</div>
</footer>
</body>
</html>
"""

if __name__ == "__main__":
    build()
