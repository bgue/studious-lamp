// Field progress in an exported overhead page (the `progress` export parameter, default false). With it on, the page carries the activities of
// the 4D plan and, for each pin, the few activities whose elements stand nearest to it. Selecting a pin lets the person on site mark one of
// them Started, Installed or N % with today's date and a note. The records live in the page's localStorage (this file's origin), work offline,
// and leave the page only as a `.progress.json` the person saves; the viewer reads that file (src/schedule/progress.ts, manual 27b).
//
// Level of the records: ACTIVITY. The page does not pick single elements; it offers the activities near the selected pin (nearest linked
// elements first) and a search over all of them. An element-level record would need the elements in the page, and a pin is an issue, not an element.
//
// Privacy. The page makes no network request. The file holds activity codes, states, dates, notes and the page's model and schedule names: no pin
// number, no position of the device, no name of a person. The distances that choose the nearby activities are worked out here, at export, from
// the model; the page never reads the device position for this.

import type { FourDPlan } from '../schedule/types';
import type { SceneModel } from '../types';
import { KEEP_JS } from './overheadKeep';
import type { OverheadPin } from './overheadModel';

export interface PageAct { c: string; n: string; s: string; e: string }
export interface PageProgress {
  /** Page id: the key of the records in localStorage. */
  id: string;
  model: string;
  project?: string;
  hash?: string;
  /** The schedule's data date. */
  dd?: string;
  acts: PageAct[];
  /** Pin number -> indexes into `acts`, nearest first. */
  pin: Record<number, number[]>;
}

/** The key of a page's marks in localStorage: the model and the schedule file, so a page exported again keeps them. */
export function progressPageId(model: string, hash?: string): string {
  let h = 2166136261;
  for (const ch of `${model}|${hash ?? ''}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  return h.toString(16);
}

export const MAX_PAGE_ACTS = 600;
export const NEAR_PER_PIN = 6;
const SAMPLE_PER_ACT = 200;

const day = (ms: number): string => new Date(ms).toISOString().slice(0, 10);

/** The element centres (plan frame, metres) by GlobalId. */
function centres(scene: SceneModel, want: ReadonlySet<string>): Map<string, [number, number]> {
  const out = new Map<string, [number, number]>();
  const s = scene.originShift ?? [0, 0, 0];
  for (const e of scene.elements) {
    if (!want.has(e.globalId)) continue;
    const b = e.bounds;
    if (!b || !Number.isFinite(b[0]! + b[1]! + b[2]! + b[3]! + b[4]! + b[5]!)) continue;
    out.set(e.globalId, [(b[0]! + b[3]!) / 2 + s[0]!, -(b[2]! + b[5]!) / 2 + s[1]!]);
  }
  return out;
}

/** The page data from a 4D plan, the scene (for where the elements are) and the pins. Null when the plan has no activity. */
export function pageProgressFrom(plan: FourDPlan, scene: SceneModel | null, pins: readonly OverheadPin[], id: string, model: string): PageProgress | null {
  const tasks = plan.tasks.filter((t) => !t.milestone).sort((a, b) => a.start - b.start || (a.code < b.code ? -1 : 1));
  if (!tasks.length) return null;
  // the elements of each activity (the plan names the activity of each interval)
  const members = new Map<string, string[]>();
  const want = new Set<string>();
  if (scene) {
    for (const tl of plan.elements) {
      const iv = tl.intervals.find((x) => x.state === 'active' && x.task) ?? tl.intervals.find((x) => x.task);
      if (!iv?.task) continue;
      (members.get(iv.task) ?? members.set(iv.task, []).get(iv.task)!).push(tl.globalId);
      want.add(tl.globalId);
    }
  }
  const at = scene ? centres(scene, want) : new Map<string, [number, number]>();
  const where = new Map<string, Array<[number, number]>>();
  for (const [code, gids] of members) {
    const pts = gids.map((g) => at.get(g)).filter((p): p is [number, number] => !!p);
    if (!pts.length) continue;
    const step = Math.max(1, Math.ceil(pts.length / SAMPLE_PER_ACT));
    where.set(code, pts.filter((_p, i) => i % step === 0));
  }
  // the pins: the nearest few located activities each; the list holds those, then the others by start date
  const near: Record<number, string[]> = {};
  const used = new Set<string>();
  for (const p of pins) {
    const d: Array<[number, string]> = [];
    for (const [code, pts] of where) {
      let best = Infinity;
      for (const q of pts) { const dd = (q[0] - p.x) ** 2 + (q[1] - p.y) ** 2; if (dd < best) best = dd; }
      d.push([best, code]);
    }
    d.sort((a, b) => a[0] - b[0] || (a[1] < b[1] ? -1 : 1));
    const pick = d.slice(0, NEAR_PER_PIN).map((x) => x[1]);
    if (pick.length) { near[p.n] = pick; for (const c of pick) used.add(c); }
  }
  const listed: string[] = [...used];
  for (const t of tasks) if (listed.length < MAX_PAGE_ACTS && !used.has(t.code)) { listed.push(t.code); used.add(t.code); }
  const byCode = new Map(tasks.map((t) => [t.code, t]));
  const ordered = listed.map((c) => byCode.get(c)!).filter(Boolean).sort((a, b) => a.start - b.start || (a.code < b.code ? -1 : 1));
  const index = new Map(ordered.map((t, i) => [t.code, i]));
  const pin: Record<number, number[]> = {};
  for (const [n, codes] of Object.entries(near)) pin[Number(n)] = codes.map((c) => index.get(c)!).filter((i) => i !== undefined);
  return {
    id, model,
    ...(plan.schedule.project ? { project: plan.schedule.project } : {}),
    ...(plan.schedule.sourceHash ? { hash: plan.schedule.sourceHash } : {}),
    ...(plan.schedule.dataDate ? { dd: plan.schedule.dataDate } : {}),
    acts: ordered.map((t) => ({ c: t.code, n: t.name, s: day(t.start), e: day(t.end) })),
    pin,
  };
}

/** The JSON of the page data, safe inside a script block. */
export function progressJson(p: PageProgress): string {
  return JSON.stringify(p).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}

export const PROGRESS_CSS = `.xp{margin:14px 0;padding:10px 12px;background:var(--sf);border:1px solid var(--bd);border-radius:6px;color:var(--tx);font-size:14px}
.xp h2{margin:0 0 6px;font-size:16px}
.xp p{margin:4px 0}.xp .xp-dim{color:var(--mu);font-size:12px}
.xp button,.xp input,.xp select{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:8px 10px;min-height:44px;box-sizing:border-box}
.xp button{cursor:pointer}.xp button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xp button:disabled{opacity:.5;cursor:default}
.xp button:focus-visible,.xp input:focus-visible,.xp select:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.xp .xp-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.xp .xp-near{display:flex;flex-direction:column;gap:6px;margin:6px 0}
.xp .xp-near button{text-align:left}
.xp input[type=number]{width:84px}.xp input[type=search],.xp input.xp-note{flex:1 1 200px;min-width:0}
.xp ul{list-style:none;margin:6px 0;padding:0}.xp li{display:flex;gap:8px;align-items:center;justify-content:space-between;padding:4px 0;border-bottom:1px solid var(--bd)}
.xp li span{min-width:0;overflow-wrap:anywhere}
.xp .xp-msg{min-height:1.2em;font-size:13px;color:var(--ac)}
.xp .xp-msg.err{color:var(--et)}`;

export const PROGRESS_MARKUP = (): string => `<section class="xp" id="xo-prog" aria-label="Site progress"><h2>Site progress</h2>
<p class="xp-dim" id="xp-hint">Select a pin to see the activities near it, then mark the work done there. Nothing is sent: your marks stay in this page until you save the progress file.</p>
<div class="xp-near" id="xp-near" role="group" aria-label="Activities near the selected pin"></div>
<details><summary>Any other activity</summary><div class="xp-row"><input type="search" id="xp-q" placeholder="Search by code or name" aria-label="Search activities"><select id="xp-all" aria-label="Activity" size="5"></select></div></details>
<p>Marking: <b id="xp-cur">none chosen</b></p>
<div class="xp-row"><button type="button" data-s="started" disabled>Started</button><button type="button" data-s="installed" disabled>Installed</button><input type="number" id="xp-pct" min="0" max="100" step="5" placeholder="%" aria-label="Percent complete"><button type="button" data-s="percent" disabled>Set %</button></div>
<div class="xp-row"><label>Date <input type="date" id="xp-date"></label><input type="text" id="xp-note" class="xp-note" maxlength="200" placeholder="Note (optional)" aria-label="Note"></div>
<p class="xp-msg" id="xp-msg" role="status" aria-live="polite"></p>
<ul id="xp-list" aria-label="Your marks"></ul>
<div class="xp-row"><button type="button" id="xp-save" disabled>Save progress file</button><span class="xp-dim" id="xp-count"></span></div>
<p class="xp-dim">The file holds activity codes, states, dates and your notes. It holds no position of this device and no name. Send it to the office; the viewer reads it (4D tab, Site progress).</p></section>`;

/** The file the page writes, plain JavaScript (ES5); tests/issues-overhead-progress.test.ts evaluates this text and holds it to src/schedule/progress.ts. */
export const PROGRESS_FILE_JS = `function xpFile(recs,P,now){var out=[],i,r,o;for(i=0;i<recs.length;i++){r=recs[i];o={id:r.id,target:{kind:'activity',id:r.c},state:r.st,date:r.d,recordedAt:r.t,origin:'field'};if(r.st==='percent')o.percent=r.p;if(r.note)o.note=r.note;if(r.l)o.label=r.l;out.push(o)}
var f={schema:'xray-progress/1',model:{name:P.model},created:now,records:out};if(P.project||P.hash){f.schedule={};if(P.project)f.schedule.project=P.project;if(P.hash)f.schedule.sourceHash=P.hash;if(P.dd)f.schedule.dataDate=P.dd}
return JSON.stringify(f,null,2)+'\\n'}`;

export const PROGRESS_SCRIPT = `(function(){
'use strict';
var raw=document.getElementById('xo-prog-data');if(!raw)return;
${PROGRESS_FILE_JS}
${KEEP_JS}
var P=JSON.parse(raw.textContent),K=xoKeep('xo-prog:'+P.id),gone={},recs=Array.isArray(K.v)?K.v:[],cur=null,pinN=null;
function $(i){return document.getElementById(i)}
function p2(n){return(n<10?'0':'')+n}
function today(){var d=new Date();return d.getFullYear()+'-'+p2(d.getMonth()+1)+'-'+p2(d.getDate())}
function save(){K.put(recs,function(){say('')});return K.ok}
function say(t,err){var m=$('xp-msg');m.textContent=t||'';m.className='xp-msg'+(err?' err':'')}
function act(c){for(var i=0;i<P.acts.length;i++)if(P.acts[i].c===c)return P.acts[i];return null}
function lab(a){return a.c+' '+a.n}
function sel(){var p=document.querySelector('.xo-pin.sel');return p?Number(p.getAttribute('data-n')):null}
function choose(c){cur=c;var a=act(c);$('xp-cur').textContent=a?lab(a):'none chosen';var bs=document.querySelectorAll('#xo-prog [data-s]'),i;for(i=0;i<bs.length;i++)bs[i].disabled=!a;
var nb=$('xp-near').querySelectorAll('button');for(i=0;i<nb.length;i++)nb[i].setAttribute('aria-pressed',String(nb[i].getAttribute('data-c')===c))}
function near(){var box=$('xp-near'),n=sel(),idx=n!==null?P.pin[n]:null,i,b,a;box.textContent='';pinN=n;
if(n===null){$('xp-hint').style.display='';return}
$('xp-hint').style.display='none';
if(!idx||!idx.length){var q=document.createElement('p');q.className='xp-dim';q.textContent='No activity has elements near this pin. Search below.';box.appendChild(q);return}
for(i=0;i<idx.length;i++){a=P.acts[idx[i]];b=document.createElement('button');b.type='button';b.setAttribute('data-c',a.c);b.setAttribute('aria-pressed','false');b.textContent=lab(a)+' (planned '+a.s+' to '+a.e+')';b.addEventListener('click',function(){choose(this.getAttribute('data-c'))});box.appendChild(b)}
choose(cur&&idx.some(function(k){return P.acts[k].c===cur})?cur:P.acts[idx[0]].c)}
function fill(q){var s=$('xp-all'),i,a,t=(q||'').toLowerCase(),o;s.textContent='';for(i=0;i<P.acts.length&&s.options.length<80;i++){a=P.acts[i];if(t&&lab(a).toLowerCase().indexOf(t)<0)continue;o=document.createElement('option');o.value=a.c;o.textContent=lab(a);s.appendChild(o)}}
function status(r){return r.st==='installed'?'Installed':r.st==='percent'?r.p+' %':'Started'}
function list(){var ul=$('xp-list'),i,r,li,sp,bt;ul.textContent='';for(i=recs.length-1;i>=0;i--){r=recs[i];li=document.createElement('li');sp=document.createElement('span');sp.textContent=r.c+' '+(r.l||'')+': '+status(r)+', '+r.d+(r.note?' - '+r.note:'');bt=document.createElement('button');bt.type='button';bt.textContent='Remove';bt.setAttribute('aria-label','Remove the mark of '+r.c);bt.setAttribute('data-id',r.id);bt.addEventListener('click',function(){var id=this.getAttribute('data-id');gone[id]=1;recs=recs.filter(function(x){return x.id!==id});save();list()});li.appendChild(sp);li.appendChild(bt);ul.appendChild(li)}
$('xp-save').disabled=!recs.length;$('xp-count').textContent=recs.length?recs.length+' mark'+(recs.length===1?'':'s')+' kept in this page':'No marks yet'}
function mark(st){var a=act(cur);if(!a)return;var p=null,d=$('xp-date').value||today();
if(st==='percent'){p=Number($('xp-pct').value);if($('xp-pct').value===''||!isFinite(p)||p<0||p>100){say('Type a percent from 0 to 100.',true);return}p=Math.round(p);if(p>=100){st='installed';p=null}}
var r={id:'f-'+Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,8),c:a.c,l:a.n,st:st,d:d,t:new Date().toISOString()};if(p!==null)r.p=p;var n=$('xp-note').value.replace(/^\\s+|\\s+$/g,'');if(n)r.note=n.slice(0,200);
recs.push(r);if(!save())say('This browser would not keep the marks here: save the file now.',true);else say('Marked '+a.c+': '+status(r)+', '+d+'.');$('xp-note').value='';list()}
function download(){var text=xpFile(recs,P,new Date().toISOString()),b=new Blob([text],{type:'application/json'}),u=URL.createObjectURL(b),a=document.createElement('a'),m=P.model.replace(/\\.[A-Za-z0-9]+$/,'').replace(/[^\\w.-]+/g,'-').replace(/^-+|-+$/g,'')||'model';
a.href=u;a.download=m+'-site-progress-'+today()+'.progress.json';a.style.display='none';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(u)},10000);say('Saved the progress file. Send it to the office.')}
$('xp-date').value=today();
var bs=document.querySelectorAll('#xo-prog [data-s]'),i;for(i=0;i<bs.length;i++)bs[i].addEventListener('click',function(){mark(this.getAttribute('data-s'))});
$('xp-save').addEventListener('click',download);
$('xp-q').addEventListener('input',function(){fill(this.value)});
$('xp-all').addEventListener('change',function(){if(this.value)choose(this.value)});
$('xp-all').addEventListener('click',function(){if(this.value)choose(this.value)});
fill('');list();near();
// the second copy is newer: this one was lost or old. What was marked or removed since the page opened stays so
K.late(function(v){if(!Array.isArray(v))return;var have={};v=v.filter(function(r){have[r.id]=1;return !gone[r.id]});recs=v.concat(recs.filter(function(r){return !have[r.id]}));save();list()});
var mo=new MutationObserver(function(){if(sel()!==pinN)near()});mo.observe(document.body,{attributes:true,attributeFilter:['class'],subtree:true});
window.XO_PROG={marks:function(){return recs.slice()},choose:choose};
})();`;

/** The block and the data of a page that carries progress, or '' for a page that does not. `at`: 'block' (before the table) or 'script' (end of the page). */
export function progressPart(p: PageProgress | undefined, at: 'css' | 'block' | 'script'): string {
  if (!p) return '';
  if (at === 'css') return `\n${PROGRESS_CSS}`;
  if (at === 'block') return `${PROGRESS_MARKUP()}\n`;
  return `<script type="application/json" id="xo-prog-data">${progressJson(p)}</script><script>${PROGRESS_SCRIPT}</script>`;
}

