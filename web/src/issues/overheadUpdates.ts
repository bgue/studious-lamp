// "Status sync back" in an exported overhead page (the `updates` export parameter, default false): in the properties panel a crew marks an
// issue Done, Blocked or Needs info with a short note. The marks show on the pin and the row, stay in the page's localStorage (in try/catch:
// the page works without it) and leave only as a `<page>-updates.json` the person saves (format xray-issue-updates/1, src/issues/updates.ts).
// The page makes no network request. The file has no name of a person and no position of the device; all text is set with textContent.

import { RELEASE } from '../whatsnew/release';
import { safeJson } from './overheadPayload';
import { UPDATES_FORMAT, UPDATE_LIMITS } from './updates';

export interface PageUpdates {
  /** Page id: the key of the marks in localStorage. */
  id: string;
  /** The stem of the file the page saves: `<name>-updates.json`. */
  name: string;
}

export const UPDATES_CSS = `.xu-sec{border-bottom:1px solid var(--bd);padding:8px 0;font-size:13px}
.xu-sec h4{margin:0 0 6px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu)}
.xu-row{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.xu-sec button,.xu-bar button{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:6px 10px;min-height:44px;cursor:pointer}
.xu-sec button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xu-sec button:disabled,.xu-bar button:disabled{opacity:.5;cursor:default}
.xu-sec textarea{display:block;width:100%;box-sizing:border-box;font:inherit;font-size:16px;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:6px 8px;min-height:56px;resize:vertical;margin:0 0 6px}
.xu-msg{margin:0;font-size:12px;color:var(--mu)}
#xf-sheet:is(.xf-strip,.xf-none) .xu-sec{display:none}
#xf-sheet .xu-sec{flex:none}
.xu-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:14px 0 0;font-size:13px;color:var(--mu)}
.xo-pin .xu-badge{pointer-events:none}
.xo-pin .xu-badge circle,.xo-pin.sel .xu-badge circle,.xo-pin.hl .xu-badge circle{stroke:#fff;stroke-width:1.2}
.xu-badge path{fill:none;stroke:#fff;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
.xu-rb{display:inline-block;width:15px;height:15px;border-radius:50%;margin-left:5px;font:700 11px/15px system-ui,sans-serif;text-align:center;color:#fff;vertical-align:-2px}
.xu-rb[data-s=done]{background:#1a7f37}.xu-rb[data-s=done]::after{content:"\\2713"}
.xu-rb[data-s=blocked]{background:#c62828}.xu-rb[data-s=blocked]::after{content:"\\25A0"}
.xu-rb[data-s=info]{background:#8a5a00}.xu-rb[data-s=info]::after{content:"?"}`;

/** The bar under the panes: the count and the save button. */
export const UPDATES_MARKUP = `<div class="xu-bar" id="xu-bar" role="region" aria-label="Field updates"><button type="button" id="xu-save" disabled>Save updates</button><span id="xu-count" role="status" aria-live="polite">No issue marked yet</span></div>`;

export const UPDATES_SCRIPT = `(function(){
'use strict';
var raw=document.getElementById('xo-upd-data');if(!raw||typeof XP==='undefined'||!XP.page)return;
var D=JSON.parse(raw.textContent),KEY='xo-upd:'+D.id,M=Object.create(null),DR=Object.create(null),kept=true,shown=null,
NS='http://www.w3.org/2000/svg',LAB={done:'Done',blocked:'Blocked',info:'Needs info'},COL={done:'#1a7f37',blocked:'#c62828',info:'#8a5a00'},
ICON={done:'M-3.2 0l2.4 2.6L3.4-2.4',blocked:'M-2.6-2.6h5.2v5.2h-5.2z',info:'M-2.2-1.8a2.2 2 0 1 1 2.6 2v1M.4 3.4v.2'};
function $(i){return document.getElementById(i)}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
try{var s=JSON.parse(localStorage.getItem(KEY));if(s&&typeof s==='object')Object.keys(s).forEach(function(k){var v=s[k];if(v&&LAB.hasOwnProperty(v.status)&&v.key===k&&typeof v.guid==='string'&&typeof v.at==='string')M[k]=v})}catch(e){kept=false}
function save(){try{localStorage.setItem(KEY,JSON.stringify(M));kept=true}catch(e){kept=false}}
function entry(i,st,note){var o={key:i.key};if(i.source)o.source=i.source;if(i.externalId)o.externalId=i.externalId;o.guid=i.guid;o.n=i.n;o.status=st;var t=String(note||'').replace(/[\\u0000-\\u0008\\u000b\\u000c\\u000e-\\u001f\\u007f]/g,'').trim().slice(0,${UPDATE_LIMITS.noteChars});if(t)o.note=t;o.at=new Date().toISOString();return o}
function badge(i){var m=M[i.key],p=$('xo-p'+i.n),r=$('xo-r'+i.n),old,c,g,o,b,x,y,td;
if(p){old=p.querySelector('.xu-badge');if(old)old.parentNode.removeChild(old);c=p.querySelector('circle');if(m&&c){x=Number(c.getAttribute('cx')||0)+Number(c.getAttribute('r')||8)*.85;y=Number(c.getAttribute('cy')||0)-Number(c.getAttribute('r')||8)*.85;
g=document.createElementNS(NS,'g');g.setAttribute('class','xu-badge');g.setAttribute('data-s',m.status);g.setAttribute('transform','translate('+x+' '+y+')');o=document.createElementNS(NS,'circle');o.setAttribute('r','6.5');o.setAttribute('fill',COL[m.status]);b=document.createElementNS(NS,'path');b.setAttribute('d',ICON[m.status]);g.appendChild(o);g.appendChild(b);c.parentNode.appendChild(g)}}
if(r){old=r.querySelector('.xu-rb');if(old)old.parentNode.removeChild(old);td=r.cells[0];if(m&&td){b=el('span','xu-rb');b.setAttribute('data-s',m.status);b.setAttribute('role','img');b.setAttribute('aria-label',LAB[m.status]);b.title=LAB[m.status];td.appendChild(b)}}}
function count(){var n=Object.keys(M).length,b=$('xu-save'),c=$('xu-count'),t=n?n+' issue'+(n===1?'':'s')+' marked':'No issue marked yet';if(n&&!kept)t+='. This browser does not keep the marks: save the file before you close the page';
if(b){b.disabled=!n;b.textContent=n?'Save updates ('+n+')':'Save updates'}if(c)c.textContent=t;
var pb=$('xu-psave');if(pb){pb.disabled=!n;pb.textContent=n?'Save updates ('+n+')':'Save updates'}}
function download(){var keys=Object.keys(M),now=new Date(),P=XP.page,f,u,a;if(!keys.length)return;
f={format:'${UPDATES_FORMAT}',page:{title:String(P.page.title).slice(0,${UPDATE_LIMITS.textChars}),made:P.made,model:String(P.model.name).slice(0,${UPDATE_LIMITS.textChars}),release:D.release},made:now.toISOString(),updates:keys.map(function(k){return M[k]}).sort(function(x,y){return x.n-y.n})};
u=URL.createObjectURL(new Blob([JSON.stringify(f,null,2)+'\\n'],{type:'application/json'}));a=document.createElement('a');a.href=u;a.download=D.name+'-updates.json';a.style.display='none';document.body.appendChild(a);a.click();a.parentNode.removeChild(a);setTimeout(function(){URL.revokeObjectURL(u)},10000);
var c=$('xu-count');if(c)c.textContent='Saved '+keys.length+' update'+(keys.length===1?'':'s')+'. Send the file to the office.'}
function panel(box,n){var i=XP.by[n];if(!i)return;shown=i.key;
var s=el('section','xu-sec'),row=el('div','xu-row'),ta=el('textarea'),msg=el('p','xu-msg'),btns={},m=M[i.key];
s.id='xu-sec';s.setAttribute('aria-label','Field update');s.appendChild(el('h4','','Field update'));
ta.maxLength=${UPDATE_LIMITS.noteChars};ta.id='xu-note';ta.placeholder='Note (optional)';ta.setAttribute('aria-label','Note');ta.value=DR[i.key]!==undefined?DR[i.key]:m&&m.note||'';
function draw(){var v=M[i.key],k;for(k in btns)btns[k].setAttribute('aria-pressed',String(!!v&&v.status===k));cl.disabled=!v;msg.textContent=v?'Marked '+LAB[v.status]+'. Save the file to send it.':'Not marked.'}
function after(){save();badge(i);count();draw()}
['done','blocked','info'].forEach(function(k){var b=el('button','',LAB[k]);b.type='button';b.setAttribute('data-xu',k);b.addEventListener('click',function(){M[i.key]=entry(i,k,ta.value);after()});btns[k]=b;row.appendChild(b)});
var cl=el('button','','Clear');cl.type='button';cl.setAttribute('data-xu','clear');cl.addEventListener('click',function(){delete M[i.key];delete DR[i.key];ta.value='';after()});row.appendChild(cl);
ta.addEventListener('input',function(){DR[i.key]=ta.value;var v=M[i.key];if(v){M[i.key]=entry(i,v.status,ta.value);save();count()}});
ta.addEventListener('keydown',function(e){e.stopPropagation()});
var sv=el('button','','Save updates');sv.type='button';sv.id='xu-psave';sv.addEventListener('click',download);
s.appendChild(row);s.appendChild(ta);s.appendChild(sv);s.appendChild(msg);
// the live map page shows the panel's groups behind a closed "Details": the buttons go in its card, above them
var det=$('xf-details');if(det)det.parentNode.insertBefore(s,det);else box.appendChild(s);draw();count()}
function clear(){var o=$('xu-sec');if(o)o.parentNode.removeChild(o);shown=null}
window.XO_UPD={panel:panel,clear:clear,marks:function(){return Object.keys(M).map(function(k){return M[k]})},shown:function(){return shown}};
var b=$('xu-save');if(b)b.addEventListener('click',download);
XP.list.forEach(badge);count();
})();`;

/** The parts of a page that carries updates, or '' for a page that does not. */
export function updatesPart(u: PageUpdates | undefined, at: 'css' | 'block' | 'script'): string {
  if (!u) return '';
  if (at === 'css') return `\n${UPDATES_CSS}`;
  if (at === 'block') return `${UPDATES_MARKUP}\n`;
  return `<script type="application/json" id="xo-upd-data">${safeJson({ id: u.id, name: u.name, release: RELEASE })}</script><script>${UPDATES_SCRIPT}</script>`;
}
