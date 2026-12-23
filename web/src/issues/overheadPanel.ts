// The properties panel and the layout of the exported HTML pages (strings, no DOM). Tested in tests/issues-overhead-panel.test.ts.
//
// One block shared by the table page (overheadSvg.ts) and the live map page (overheadGpsPage.ts):
//   - the layout bar in the page header: shows or hides the 2D plan, the 3D picture and the properties panel (at least one stays), and Reset;
//   - the layout: the plan, a divider, the 3D picture, a divider and the panel, in a row; stacked on a phone, where the panel is a bottom sheet;
//   - the panel: the selected issue's details in groups (<details>), Previous and Next in the table's order, collapsing to a thin edge tab.
// The selection is the one the page already has (a `.sel` pin of the plan), so a pin of the plan, a pin of the 3D picture and a table row all
// open the panel. The layout is kept in localStorage of the browser (in try/catch: the page works without it). No library, no network.
// The data the panel shows (privacy: overheadDetail.ts) is one JSON block, read with textContent only (never innerHTML).

import type { OverheadData } from './overheadModel';
import type { LayoutOptions } from './overheadDetail';
import type { ShotsData } from './overheadShotsPage';
import { CAPTION_JS } from './issueCaption';
import { mapContent, northArrow, styleFor, xml } from './overheadSvg';
import { lookNote, themeOf } from './overheadLook';
import { GPS_MATH_JS } from './overheadGps';
import { safeJson } from './overheadPayload';
import { metaText, ringLegend } from './overheadSincePage';
import { dispatchLegend, dispatchMeta } from './overheadDispatchPage';

export const PANEL_MIN = 240;
export const PANEL_MAX = 480;
export const PANEL_DEFAULT = 300;

export const LAYOUT_CSS = `.xo-hd{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 8px;font-size:13px}
.xo-hd b{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--mu);font-weight:600;margin-right:2px}
.xo-hd button,.xo-pp button{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:4px 10px;min-height:32px;cursor:pointer}
.xo-hd button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xo-hd button:disabled{opacity:.55;cursor:default}
.xo-hd button:focus-visible,.xo-pp button:focus-visible,.xo-pp summary:focus-visible,.xo-dv:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
:is(main,main.xg):has(#xo-lay){max-width:1920px}
.xo-pane{display:flex;align-items:stretch;height:max(480px,calc(100vh - 88px))}
.xo-cell{min-width:0;min-height:0;display:flex;flex-direction:column}
.xo-cell>.plan,.xo-cell>.xo-shot,.xo-cell>.xg-map{flex:1 1 0;min-height:0}
.xo-pane .xg-map{height:auto}
.plan.xo-planp{display:flex;flex-direction:column;padding:0;overflow:hidden}
.xo-strip{flex:none;padding:6px 10px;border-bottom:1px solid var(--bd);font-size:12px;line-height:1.5;color:var(--mu)}
.xo-strip b{font-size:13px;color:var(--tx);margin-right:10px}
.xo-strip span{display:inline-block;margin-right:12px}
.xo-strip span i{font-style:normal;font-size:10px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu);margin-right:4px}
.xo-strip div{display:flex;flex-wrap:wrap;gap:2px 12px;margin-top:2px}
.xo-strip div span{margin:0}
.xo-strip div u{display:inline-block;width:10px;height:10px;border-radius:50%;border:1px solid #10151c;margin-right:5px;vertical-align:-1px}
.xo-pmap{position:relative;flex:1 1 0;min-height:0}
#xo-pcaps{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.xg-cap{position:absolute;z-index:1;font:600 11px system-ui,sans-serif;line-height:1.3;color:#1c2430;white-space:nowrap;padding:0 3px;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 2px #fff}
.xo-psvg{position:absolute;inset:0;width:100%;height:100%;display:block}
.xo-psvg .xo-u{transform:scale(var(--u,1))}
.xo-psb{position:absolute;left:10px;bottom:10px;min-width:30px;width:var(--sw,60px);padding:2px 0 0;border:1.5px solid #27303b;border-top:0;font:11px system-ui,sans-serif;color:#27303b;background:rgba(255,255,255,.85);box-sizing:content-box;white-space:nowrap}
.xo-pn{position:absolute;right:10px;top:10px}
.xo-cell[hidden],.xo-dv[hidden]{display:none}
.xo-c-plan{flex:var(--fp,1) 1 0}
.xo-c-3d{flex:var(--f3,1) 1 0}
.xo-dv{flex:none;width:10px;align-self:stretch;cursor:col-resize;touch-action:none;position:relative}
.xo-dv::after{content:"";position:absolute;left:4px;top:0;bottom:0;width:2px;border-radius:1px;background:var(--bs)}
.xo-dv:hover::after,.xo-dv.drag::after{background:var(--ac)}
.xo-pp{flex:none;width:28px;align-self:stretch;display:flex;margin-left:8px;min-height:0}
.xo-pp .xo-tab{align-self:flex-start}
.xo-pp.open{width:var(--pw,${PANEL_DEFAULT}px)}
.xo-pp.open .xo-tab,.xo-pp:not(.open) .xo-pb{display:none}
.xo-tab{writing-mode:vertical-rl;padding:10px 4px;min-height:96px;width:28px}
.xo-pb{display:flex;flex-direction:column;min-height:0;width:100%;background:var(--sf);border:1px solid var(--bd);border-radius:6px;overflow:hidden}
.xo-ph{display:flex;gap:4px;align-items:center;padding:6px;border-bottom:1px solid var(--bd)}
.xo-ph strong{flex:1;min-width:0;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xo-pb{touch-action:pan-y}
.xo-ph button{padding:2px 8px;min-height:28px;font-size:12px}
.xo-pc{overflow:auto;padding:2px 10px 10px;min-height:0}
.xo-pnb{padding:6px 10px;border-bottom:1px solid var(--bd);font-size:13px;font-weight:600;color:var(--ac);font-variant-numeric:tabular-nums}
.xo-pnb[hidden]{display:none}
.xo-g{border-bottom:1px solid var(--bd)}
.xo-g>summary{cursor:pointer;padding:8px 0 6px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu)}
.xo-g dl{display:grid;grid-template-columns:minmax(64px,36%) 1fr;gap:3px 8px;margin:0 0 8px;font-size:12.5px}
.xo-g dt{color:var(--mu)}
.xo-g dd{margin:0;overflow-wrap:anywhere}
.xo-lk{display:flex;flex-direction:column;gap:3px;margin:0 0 8px;font-size:12.5px;overflow-wrap:anywhere}
.xo-lk-k{color:var(--mu);font-size:10px;text-transform:uppercase;letter-spacing:.04em}
.xo-lk a{color:var(--ac)}
.xo-g p{margin:0 0 8px;font-size:12.5px;white-space:pre-wrap;overflow-wrap:anywhere}
.xo-g img{display:block;width:100%;height:auto;margin:0 0 8px;border-radius:4px}
.xo-th{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 8px}
.xo-g .xo-tb{padding:0;border:1px solid var(--bd);background:var(--sf);border-radius:4px;width:72px;height:72px;overflow:hidden;cursor:zoom-in}
.xo-g .xo-tb img{width:100%;height:100%;object-fit:cover;margin:0;border-radius:0}
.xo-big{position:fixed;inset:0;z-index:60;background:rgba(10,14,20,.92);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;padding:12px}
.xo-big img{max-width:100%;max-height:calc(100% - 96px);object-fit:contain}
.xo-big .xo-bc{margin:0;color:#e8edf3;font-size:13px;text-align:center}
.xo-big .xo-bb{display:flex;gap:8px}
.xo-big button{min-height:40px;padding:6px 16px;font-size:14px}
.xo-nbx{border-bottom:1px solid var(--bd);padding:6px 0 8px;font-size:12.5px}
.xo-nbx h4{margin:0 0 6px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu)}
.xo-nbx .xo-nbl{margin:0 0 6px;font-weight:600;color:var(--ac);overflow-wrap:anywhere}
.xo-nbx .xo-nbr{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 6px}
.xo-nbx button{font:inherit;min-height:32px}
.xo-nbx button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xo-nbx .xo-nbw{display:block;width:100%;margin:2px 0 6px;font-weight:600}
.xo-nbx ol{list-style:none;margin:0 0 6px;padding:0}
.xo-nbx li{margin:0 0 4px}
.xo-nbx li button{display:flex;gap:8px;width:100%;text-align:left;align-items:baseline;min-height:36px}
.xo-nbx li button span:first-child{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xo-nbx li button span:last-child{flex:none;font-variant-numeric:tabular-nums;color:var(--ac)}
.xo-nbx li button[aria-current=true]{border-color:#e5322d;box-shadow:inset 0 0 0 1px #e5322d}
.xo-nbx li button[aria-current=true] span:last-child{color:inherit}
.xo-nbc{margin:0 0 6px;font-weight:600;font-variant-numeric:tabular-nums}
.xo-empty{margin:12px 2px;color:var(--mu);font-size:13px}
@media (max-width:700px){
body{padding-bottom:48px}
.xo-pane{flex-direction:column;align-items:stretch;height:auto}
.xo-c-plan,.xo-c-3d{flex:none;width:100%}
.xo-pmap{flex:none;height:62vh}
.xo-3d{flex:none;min-height:0;aspect-ratio:8/5}
.xo-pane .xg-map{height:62vh}
.xo-cell>.plan,.xo-cell>.xo-shot,.xo-cell>.xg-map{flex:none}
.xo-c-3d{margin-top:10px}
.xo-dv{display:none}
.xo-pp,.xo-pp.open{position:fixed;left:0;right:0;bottom:0;top:auto;width:auto;margin:0;z-index:20;max-height:58vh;height:auto}
.xo-pp.open .xo-pb{border-radius:12px 12px 0 0;box-shadow:0 -3px 14px rgba(0,0,0,.28)}
.xo-pp:not(.open){max-height:none}
.xo-tab{writing-mode:horizontal-tb;width:100%;min-height:44px;border-radius:0;border-width:1px 0 0}
.xo-ph button{min-height:44px;min-width:56px;padding:4px 10px;font-size:14px}
.xo-nbx button{min-height:44px}
.xo-nbx li button{min-height:48px}
}
@media print{.xo-hd,.xo-pp,.xo-dv{display:none}}`;

/** The panel's script, plain ES5. PANEL_SCRIPT reads the public block (`XP`, overheadPayload.ts), the photo bytes in the JSON block `xo-pp-data` and the layout attributes of `#xo-lay`. */
export const PANEL_SCRIPT = `(function(){
var L=document.getElementById('xo-lay');if(!L)return;
function $(i){return document.getElementById(i)}
var P=$('xo-pp'),cp=$('xo-c-plan'),c3=$('xo-c-3d'),d1=$('xo-dv1'),d2=$('xo-dv2'),tb=document.querySelector('#xo-table tbody'),B=$('xo-pp-data'),
PH={},DC={},has3=!!c3,hasP=!!P,pa=L.getAttribute('data-panes'),
S={pl:pa==='3d'&&has3?0:1,d3:has3&&pa!=='plan'?1:0,pp:hasP&&L.getAttribute('data-panel')==='open'?1:0,w:${PANEL_DEFAULT},r:.5,g:{}},
NBD=null,NB={on:false,r:25,same:false,touched:false,anchor:null,list:[],all:false,dist:{}},S0=JSON.stringify(S),key='xo-layout/'+pa+'/'+L.getAttribute('data-panel')+'/'+(has3?3:2),cur=null,SH=null;
try{PH=B?JSON.parse(B.textContent).pins||{}:{}}catch(e){}
var hasNb=XP.list.length>0&&typeof XG!=='undefined'&&!window.XO_GPS;
if(hasNb){NBD={sc:Number(L.getAttribute('data-sc'))||1,north:Number(L.getAttribute('data-north'))||0,pins:{}};XP.list.forEach(function(i){NBD.pins[i.n]=[i.position.x,i.position.y,XG.prank(i.priority||''),i.level||'',i.title,i.type]})}
function cut(s,n){s=String(s);return s.length>n?s.slice(0,n-1)+'\\u2026':s}
function r2(v){return String(Math.round(v*100)/100)}
function tx(v){return v===true?'Yes':v===false?'No':cut(v,300)}
function det(n){var i=XP.by[n],o,p,g,k,pi=0;if(!i)return null;if(DC[n])return DC[n];p=i.position;
o={ti:i.title,ty:i.type,st:i.status,pr:i.priority,sg:i.stage,lv:i.level,ar:i.area,md:i.model,rl:i.role?(i.role==='task'?'Task':'If time, '+(i.distance!==undefined?r2(i.distance)+' m ':'')+'from #'+i.nearTask)+(i.walkStep?', stop '+i.walkStep:'')+(i.beyondBudget?', beyond budget':''):'',pos:'x '+r2(p.x)+'  y '+r2(p.y)+'  z '+r2(p.z)+' m',de:i.description,du:i.due,cr:i.created,mo:i.modified,as:i.assignee,cb:i.createdBy,mb:i.modifiedBy,ps:[],lk:(i.links||[]).map(function(l){return[l.label,l.kind,l.url]}),ph:[]};
g=Object.create(null);(i.properties||[]).forEach(function(q){var s=g[q.set];if(!s){s=g[q.set]=[cut(q.set,120),[]];o.ps.push(s)}s[1].push([cut(q.name,120),tx(q.value)])});
(i.images||[]).forEach(function(m){var x;if(m.kind!=='photo')return;x=PH[n]&&PH[n].ph&&PH[n].ph[pi];pi++;if(!x)return;o.ph.push({s:x.s,c:m.caption,t:m.takenAt?m.takenAt.slice(0,10)+' '+m.takenAt.slice(11,16)+' UTC':'',g:m.lat!==undefined&&m.lon!==undefined?[m.lat,m.lon]:undefined})});
return DC[n]=o}
function cl(v,a,b,f){v=Number(v);return isFinite(v)?Math.min(b,Math.max(a,v)):f}
try{var j=JSON.parse(localStorage.getItem(key));if(j&&typeof j==='object'){S.pl=j.pl?1:0;S.d3=has3&&j.d3?1:0;S.pp=hasP&&j.pp?1:0;S.w=cl(j.w,${PANEL_MIN},${PANEL_MAX},S.w);S.r=cl(j.r,.2,.8,.5);if(j.g&&typeof j.g==='object')S.g=j.g;if(!S.pl&&!S.d3&&!S.pp)S.pl=1}}catch(e){}
function save(){try{localStorage.setItem(key,JSON.stringify(S))}catch(e){}}
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function apply(){var both=S.pl&&S.d3,n=S.pl+S.d3+S.pp;
cp.hidden=!S.pl;if(c3)c3.hidden=!S.d3;
L.style.setProperty('--fp',both?S.r:1);L.style.setProperty('--f3',both?1-S.r:1);L.style.setProperty('--pw',S.w+'px');
if(d1){d1.hidden=!both;d1.setAttribute('aria-valuenow',Math.round(S.r*100))}
if(d2){d2.hidden=!(S.pp&&(S.pl||S.d3));d2.setAttribute('aria-valuenow',S.w)}
if(P){P.classList[S.pp?'add':'remove']('open');var t=$('xo-pp-tab');if(t)t.setAttribute('aria-expanded',String(!!S.pp))}
[['xo-t-plan',S.pl],['xo-t-3d',S.d3],['xo-t-pp',S.pp]].forEach(function(a){var b=$(a[0]);if(!b)return;b.setAttribute('aria-pressed',String(!!a[1]));b.disabled=!!a[1]&&n<2})}
function sel(){var p=document.querySelector('.xo-pin.sel');return p?Number(p.getAttribute('data-n')):null}
function shot(n){if(SH===null){SH={};try{SH=JSON.parse($('xo-shots').textContent).shots||{}}catch(e){}}return SH[n]}
function group(c,name,rows,id){var r=rows.filter(function(x){return x[1]!==undefined&&x[1]!==''});if(!r.length)return;
var d=el('details','xo-g'),s=el('summary','',name),l=el('dl');d.open=!S.g[id||name];d.appendChild(s);
r.forEach(function(x){l.appendChild(el('dt','',x[0]));l.appendChild(el('dd','',x[1]))});d.appendChild(l);c.appendChild(d);
d.addEventListener('toggle',function(){if(d.open)delete S.g[id||name];else S.g[id||name]=1;save()})}
function big(l,i){var o=$('xo-big');if(o)o.remove();o=el('div','xo-big');o.id='xo-big';o.setAttribute('role','dialog');o.setAttribute('aria-label','Photo');
var im=el('img'),cp=el('p','xo-bc'),cl=el('button','xo-bx','Close'),pv=el('button','xo-bn','Prev'),nx=el('button','xo-bn','Next'),bar=el('div','xo-bb');
function show(k){i=(k+l.length)%l.length;var x=l[i],a=[];im.setAttribute('src',x.s);im.alt=x.c||'Photo';if(x.c)a.push(x.c);if(x.t)a.push(x.t);if(x.g)a.push(x.g[0].toFixed(5)+', '+x.g[1].toFixed(5));cp.textContent=a.join(' \u00b7 ')+(l.length>1?'  ('+(i+1)+' of '+l.length+')':'')}
function end(){o.remove();document.removeEventListener('keydown',key,true)}
function key(e){if(e.key==='Escape'){e.preventDefault();e.stopPropagation();end()}else if(e.key==='ArrowLeft'){e.stopPropagation();show(i-1)}else if(e.key==='ArrowRight'){e.stopPropagation();show(i+1)}}
cl.type=pv.type=nx.type='button';cl.addEventListener('click',end);pv.addEventListener('click',function(){show(i-1)});nx.addEventListener('click',function(){show(i+1)});o.addEventListener('click',function(e){if(e.target===o)end()});
document.addEventListener('keydown',key,true);o.appendChild(im);o.appendChild(cp);if(l.length<2){pv.hidden=true;nx.hidden=true}bar.appendChild(pv);bar.appendChild(nx);bar.appendChild(cl);o.appendChild(bar);document.body.appendChild(o);show(i);cl.focus()}
function nbMark(){window.XO_NBA=NB.on?NB.anchor:null;if(window.XO_SHOTMARK)window.XO_SHOTMARK()}
function nbCalc(){var a=NBD.pins[NB.anchor],items=[],n,q,v;NB.list=[];NB.dist={};if(!a)return;
for(n in NBD.pins){q=NBD.pins[n];v=XG.vecToEnu({rot:NBD.north,sc:NBD.sc},q[0]-a[0],q[1]-a[1]);NB.dist[n]={d:Math.hypot(v[0],v[1]),b:XG.bearing(v[0],v[1])};items.push({n:Number(n),d:NB.dist[n].d,p:q[2],lv:q[3]})}
NB.list=XG.nbList(items,{r:NB.r,same:NB.same,lv:a[3]||'',ex:NB.anchor,prev:null,hyst:0}).map(function(x){return x.n})}
function nbRing(){var ps=document.querySelector('#xo-pmap svg.xo-psvg'),o=$('xo-nbg'),a=NB.on?NBD.pins[NB.anchor]:null,g,c,k,u,t;if(o)o.parentNode.removeChild(o);if(!ps||!a)return;
var NBS=ps.namespaceURI;function mk(tag,at,par){var e=document.createElementNS(NBS,tag),i;for(i in at)e.setAttribute(i,at[i]);par.appendChild(e);return e}
g=mk('g',{id:'xo-nbg','pointer-events':'none'},ps);
mk('circle',{cx:a[0],cy:-a[1],r:NB.r/NBD.sc,fill:'rgba(26,115,232,.07)',stroke:'#1a73e8','stroke-width':1.6,'stroke-dasharray':'7 5','vector-effect':'non-scaling-stroke'},g);
t=mk('g',{transform:'translate('+a[0]+' '+(-a[1])+')'},g);u=mk('g',{'class':'xo-u'},t);
mk('circle',{r:19,fill:'none',stroke:'#1a73e8','stroke-width':2.4,'stroke-dasharray':'4 3'},u);mk('circle',{r:26,fill:'none',stroke:'#1a73e8','stroke-width':1.4},u);mk('path',{d:'M-5 -34h10l-5 7z',fill:'#1a73e8'},u)}
function nbOn(n){if(!hasNb||!NBD.pins[n])return;NB.on=true;NB.anchor=n;NB.all=false;if(!NB.touched)NB.same=XG.nbSameDefault('this',NBD.pins[n][3]||'');nbCalc();nbRing();nbMark();render()}
function nbOff(){NB.on=false;NB.anchor=null;nbRing();nbMark();render()}
function pick(n){var r=$('xo-r'+n);if(r&&sel()!==n)r.click()}
function nbGroup(c){if(window.XO_GPS&&window.XO_NB&&window.XO_NB.here&&cur!==null){var gb=el('button','',"What's nearby");gb.type='button';gb.id='xo-nb-go';gb.className='xo-nbw';gb.title='The issues around this one, nearest first';gb.addEventListener('click',function(){window.XO_NB.here(cur)});var gd=el('div','xo-nbx');gd.appendChild(gb);c.appendChild(gd);return}
if(!hasNb||cur===null||!NBD.pins[cur])return;
var g=el('div','xo-nbx'),h=el('h4','','Nearby'),b,i,q;g.id='xo-nbx';g.appendChild(h);c.appendChild(g);
if(!NB.on){b=el('button','',"What's nearby");b.type='button';b.id='xo-nb-go';b.title='The issues around this one, nearest first (plan distance)';b.addEventListener('click',function(){nbOn(cur)});g.appendChild(b);return}
var a=NBD.pins[NB.anchor],lab=el('div','xo-nbl','Near #'+NB.anchor+' '+a[4]);lab.id='xo-nb-anchor';g.appendChild(lab);
var chips=el('div','xo-nbr');chips.setAttribute('role','group');chips.setAttribute('aria-label','Radius');
[10,25,50,100].forEach(function(r){var x=el('button','',r+' m');x.type='button';x.setAttribute('data-r',r);x.setAttribute('aria-pressed',String(NB.r===r));x.addEventListener('click',function(){NB.r=r;NB.all=false;nbCalc();nbRing();render()});chips.appendChild(x)});
var sm=el('button','','Same level');sm.type='button';sm.id='xo-nb-same';sm.disabled=!a[3];sm.setAttribute('aria-pressed',String(!!a[3]&&NB.same));sm.addEventListener('click',function(){NB.same=!NB.same;NB.touched=true;nbCalc();render()});chips.appendChild(sm);
var off=el('button','','Stop');off.type='button';off.id='xo-nb-off';off.addEventListener('click',nbOff);chips.appendChild(off);g.appendChild(chips);
var n1=NB.list.length,at=NB.list.indexOf(cur),cn=el('div','xo-nbc',XG.nbCount(n1,NB.r)+(at>=0?' · '+(at+1)+' of '+n1:''));cn.id='xo-nb-count';g.appendChild(cn);
if(cur!==NB.anchor&&at<0){b=el('button','xo-nbw','Re-centre here (#'+cur+')');b.type='button';b.id='xo-nb-recentre';b.title='Make this issue the anchor. A plain tap on a pin never moves the anchor.';b.addEventListener('click',function(){NB.anchor=cur;NB.all=false;if(!NB.touched)NB.same=XG.nbSameDefault('this',NBD.pins[cur][3]||'');nbCalc();nbRing();nbMark();render()});g.appendChild(b)}
var ol=el('ol'),rows=NB.all?NB.list:NB.list.slice(0,5);ol.id='xo-nb-rows';
rows.forEach(function(n){q=NBD.pins[n];var li=el('li'),x=el('button'),s1=el('span','','#'+n+' '+q[4]+(q[5]?' · '+q[5]:'')),s2=el('span','',XG.nbDir(NB.dist[n].d,NB.dist[n].b));x.type='button';x.setAttribute('data-n',n);if(n===cur)x.setAttribute('aria-current','true');
x.appendChild(s1);x.appendChild(s2);x.addEventListener('click',function(){pick(n)});li.appendChild(x);ol.appendChild(li)});
g.appendChild(ol);
if(!n1)g.appendChild(el('p','','Nothing within '+NB.r+' m. Try a bigger radius.'));
else if(n1>5){b=el('button','xo-nbw',NB.all?'Show the nearest 5':'Show all '+n1+' within '+NB.r+' m');b.type='button';b.id='xo-nb-all';b.addEventListener('click',function(){NB.all=!NB.all;render()});g.appendChild(b)}}
function lnk(h,t){var U=URL,u,a;try{u=new U(h)}catch(e){return null}if(!/^(https?|mailto):$/.test(u.protocol))return null;
a=document.createElement('a');a.setAttribute('href',u.href);a.setAttribute('target','_blank');a.setAttribute('rel','noopener noreferrer');a.setAttribute('referrerpolicy','no-referrer');a.textContent=t;return a}
function render(){var c=$('xo-pp-c'),h=$('xo-pp-h'),p=cur===null?null:det(cur);c.textContent='';if(window.XO_UPD)window.XO_UPD.clear();
if(!p){h.textContent='Properties';c.appendChild(el('p','xo-empty','Select an issue to see its properties: click a pin on the plan or on the 3D picture, or a row of the table. The left and right arrow keys, or [ and ], go to the previous or next issue; Escape closes this panel.'));return}
h.textContent='#'+cur+' '+p.ti;
if(window.XO_UPD)window.XO_UPD.panel(c,cur);
var rk=(p.lk||[]).filter(function(x){return x[1]==='record'})[0],ra=rk&&lnk(rk[2],rk[0]),rb;if(ra){if(rk[0].slice(0,ra.hostname.length)===ra.hostname&&ra.hostname)ra.textContent='Open in '+ra.hostname;else ra.textContent=rk[0].replace(/^Record in /,'Open in ');rb=el('p','xo-rec');rb.appendChild(ra);c.appendChild(rb)}
group(c,'Issue',[['Number','#'+cur],['Title',p.ti],['Type',p.ty],['Status',p.st],['Priority',p.pr],['Stage',p.sg],['Dispatch',p.rl]]);
nbGroup(c);
group(c,'Place',[['Level',p.lv],['Area',p.ar],['Model',p.md],['Position',p.pos]]);
if(p.de){var d=el('details','xo-g');d.open=!S.g.Description;d.appendChild(el('summary','','Description'));d.appendChild(el('p','',p.de));c.appendChild(d);d.addEventListener('toggle',function(){if(d.open)delete S.g.Description;else S.g.Description=1;save()})}
group(c,'Dates',[['Due',p.du],['Created',p.cr],['Changed',p.mo]]);
group(c,'People',[['Assigned to',p.as],['Created by',p.cb],['Changed by',p.mb]]);
(p.ps||[]).forEach(function(s){group(c,s[0],s[1],'set:'+s[0])});
(function(){var L=p.lk||[],g,w,n=0;if(!L.length)return;g=el('details','xo-g');g.open=!S.g.Links;g.appendChild(el('summary','','Links'));w=el('div','xo-lk');
L.forEach(function(x){var a,r;if(ra&&x===rk)return;a=lnk(x[2],x[0]);if(!a)return;
r=el('div','xo-lr');r.appendChild(el('span','xo-lk-k',x[1]+' '));r.appendChild(a);w.appendChild(r);n++});
if(!n)return;g.appendChild(w);c.appendChild(g);g.addEventListener('toggle',function(){if(g.open)delete S.g.Links;else S.g.Links=1;save()})})();
var sh=has3?shot(cur):null,ph=p.ph||[];if(sh||ph.length){var g=el('details','xo-g'),im;g.open=!S.g.Picture;g.appendChild(el('summary','','Picture'));
if(sh){im=el('img');im.setAttribute('src',window.XO_IMG?window.XO_IMG(cur):sh.src);im.setAttribute('data-issue',String(cur));im.setAttribute('data-image-kind','shot');im.alt='3D picture of issue #'+cur;g.appendChild(im)}
if(ph.length){var row=el('div','xo-th');ph.forEach(function(x,i){var b=el('button','xo-tb'),t=el('img');b.type='button';b.setAttribute('aria-label','Open photo '+(i+1)+(x.c?': '+x.c:''));t.setAttribute('src',x.s);t.setAttribute('data-issue',String(cur));t.setAttribute('data-image-kind','photo');t.alt=x.c||('Photo '+(i+1)+' of issue #'+cur);b.appendChild(t);b.addEventListener('click',function(){big(ph,i)});row.appendChild(b)});g.appendChild(row)}
c.appendChild(g);g.addEventListener('toggle',function(){if(g.open)delete S.g.Picture;else S.g.Picture=1;save()})}
c.scrollTop=0}
function sync(){var n=sel();if(n===cur)return;cur=n;if(n!==null&&hasP&&!S.pp){S.pp=1;apply();save()}if(hasP)render()}
function step(d){if(window.XO_NB&&window.XO_NB.on()){window.XO_NB.step(d);return}if(hasNb&&NB.on&&NB.list.length){var to=NB.list[XG.nbStep(NB.list.length,NB.list.indexOf(cur),d)];if(to!==cur)pick(to);return}if(!tb||!tb.rows.length)return;var r=tb.rows,i,at=-1;for(i=0;i<r.length;i++)if(Number(r[i].getAttribute('data-n'))===cur)at=i;
var to=at<0?(d>0?0:r.length-1):(at+d+r.length)%r.length;if(Number(r[to].getAttribute('data-n'))!==cur)r[to].click()}
function toggle(k){var o={pl:'pl',d3:'d3',pp:'pp'};S[o[k]]=S[o[k]]?0:1;if(!S.pl+!S.d3+!S.pp>2)S[o[k]]=1;apply();save()}
function bind(i,f){var b=$(i);if(b)b.addEventListener('click',f)}
bind('xo-t-plan',function(){toggle('pl')});bind('xo-t-3d',function(){toggle('d3')});bind('xo-t-pp',function(){toggle('pp')});
bind('xo-t-reset',function(){S=JSON.parse(S0);try{localStorage.removeItem(key)}catch(e){}apply();render()});
bind('xo-pp-tab',function(){S.pp=1;apply();save();var x=$('xo-pp-x');if(x)x.focus()});
bind('xo-pp-x',function(){close()});bind('xo-pp-prev',function(){step(-1)});bind('xo-pp-next',function(){step(1)});
function close(){if(!S.pp)return;S.pp=0;if(!S.pl&&!S.d3)S.pl=1;apply();save();var t=$('xo-pp-tab');if(t)t.focus()}
function drag(dv,f){if(!dv)return;dv.addEventListener('pointerdown',function(e){if(e.button)return;e.preventDefault();dv.classList.add('drag');if(dv.setPointerCapture)dv.setPointerCapture(e.pointerId);
function mv(v){f(v.clientX)}function up(){dv.classList.remove('drag');dv.removeEventListener('pointermove',mv);dv.removeEventListener('pointerup',up);dv.removeEventListener('pointercancel',up);save()}
dv.addEventListener('pointermove',mv);dv.addEventListener('pointerup',up);dv.addEventListener('pointercancel',up)})}
drag(d1,function(x){var a=cp.getBoundingClientRect(),b=c3.getBoundingClientRect(),w=d1.offsetWidth;S.r=cl((x-w/2-a.left)/Math.max(1,b.right-a.left-w),.2,.8,.5);apply()});
drag(d2,function(x){S.w=Math.round(cl(P.getBoundingClientRect().right-x-d2.offsetWidth/2,${PANEL_MIN},${PANEL_MAX},S.w));apply()});
function nudge(dv,f){if(dv)dv.addEventListener('keydown',function(e){var s=e.key==='ArrowLeft'?-1:e.key==='ArrowRight'?1:0;if(!s)return;e.preventDefault();e.stopPropagation();f(s);apply();save()})}
nudge(d1,function(s){S.r=cl(S.r+s*.02,.2,.8,.5)});nudge(d2,function(s){S.w=cl(S.w-s*16,${PANEL_MIN},${PANEL_MAX},S.w)});
document.addEventListener('keydown',function(e){if(e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey||!hasP)return;var t=e.target,g=t&&t.tagName;
if(g==='INPUT'||g==='TEXTAREA'||g==='SELECT'||(t&&t.isContentEditable)||!S.pp)return;
if(e.key==='Escape'){e.preventDefault();close()}else if(e.key==='ArrowLeft'||e.key==='['){e.preventDefault();step(-1)}else if(e.key==='ArrowRight'||e.key===']'){e.preventDefault();step(1)}});
if(hasP&&!window.XO_GPS)Array.prototype.forEach.call(document.querySelectorAll('.xo-pin'),function(p){p.addEventListener('click',function(){var n=Number(p.getAttribute('data-n')),r=$('xo-r'+n);if(r&&sel()!==n)r.click()})});
var pm=$('xo-pmap'),ps=pm&&pm.querySelector('svg'),sb=$('xo-psb');
function caps(w,h,u){var box=$('xo-pcaps');if(!box||typeof XCAP==='undefined')return;var cx=Number(pm.getAttribute('data-cx')),cy=Number(pm.getAttribute('data-cy')),els=ps.querySelectorAll('.xo-pin[data-cap]'),items=[],all=[],pos={},i,e,x,y,n,r,sp;
for(i=0;i<els.length;i++){e=els[i];n=Number(e.getAttribute('data-n'));x=w/2+(Number(e.getAttribute('data-x'))-cx)/u;y=h/2+(-Number(e.getAttribute('data-y'))-cy)/u;pos[n]=[x,y];all.push({x:x,y:y});
items.push({id:n,x:x,y:y,w:XCAP.width(e.getAttribute('data-cap').length),h:XCAP.height(),priority:(e.classList.contains('sel')?1e6:0)+Number(e.getAttribute('data-cr'))})}
r=XCAP.layout(items,{pinR:11,width:w,height:h,obstacles:all});box.textContent='';
function mk(n,px,py,hv){var q=ps.querySelector('.xo-pin[data-n="'+n+'"]');sp=document.createElement('span');sp.className='xg-cap'+(hv?' hov':'');sp.textContent=q.getAttribute('data-cap');sp.style.left=Math.round(px)+'px';sp.style.top=Math.round(py)+'px';box.appendChild(sp)}
for(i=0;i<r.placed.length;i++)mk(r.placed[i].id,r.placed[i].x,r.placed[i].y,false);
box.setAttribute('data-shown',String(r.placed.length));box.setAttribute('data-hidden',String(r.hidden.length))}
function fit(){if(!pm)return;var w=pm.clientWidth,h=pm.clientHeight;if(!w||!h)return;var u=Math.max(Number(pm.getAttribute('data-bw'))/w,Number(pm.getAttribute('data-bh'))/h),t=u*120,p=Math.pow(10,Math.floor(Math.log(t)/Math.LN10)),b=p,k=[1,2,5,10],i;
for(i=0;i<4;i++)if(Math.abs(k[i]*p-t)<Math.abs(b-t))b=k[i]*p;ps.style.setProperty('--u',u);caps(w,h,u);sb.textContent=b>=1000?b/1000+' km':b>=1?b+' m':Math.round(b*100)+' cm';sb.style.setProperty('--sw',Math.round(b/u)+'px')}
if(pm){fit();if(window.ResizeObserver)new ResizeObserver(fit).observe(pm);else window.addEventListener('resize',fit)}
var mo=new MutationObserver(sync);Array.prototype.forEach.call(document.querySelectorAll('.xo-pin'),function(p){mo.observe(p,{attributes:true,attributeFilter:['class']})});
apply();sync();if(hasP&&cur===null)render();
})();`;

/** The bar in the page header: one toggle per pane that the page has, and Reset. */
export function layoutBar(has3d: boolean, hasPanel: boolean): string {
  const b = (id: string, label: string, title: string): string => `<button type="button" id="${id}" aria-pressed="true" aria-label="${xml(title)}" title="${xml(title)}">${xml(label)}</button>`;
  return `<div class="xo-hd" id="xo-hd" role="toolbar" aria-label="Page layout"><b>Layout</b>${b('xo-t-plan', '2D plan', 'Show or hide the 2D plan')}${has3d ? b('xo-t-3d', '3D picture', 'Show or hide the 3D picture') : ''}${hasPanel ? b('xo-t-pp', 'Properties', 'Show or hide the properties panel') : ''}<button type="button" id="xo-t-reset" aria-label="Reset the layout to how the page started" title="Reset the layout to how the page started">Reset</button></div>`;
}

/** The panel: the edge tab, the header with Previous, Next and Close, and the content the script fills. */
export function panelMarkup(open: boolean): string {
  return `<aside class="xo-pp${open ? ' open' : ''}" id="xo-pp" aria-label="Issue properties"><button type="button" class="xo-tab" id="xo-pp-tab" aria-controls="xo-pp-body" aria-expanded="${open}" aria-label="Open the properties panel" title="Open the properties panel">Properties</button>`
    + `<div class="xo-pb" id="xo-pp-body"><div class="xo-ph"><strong id="xo-pp-h">Properties</strong><button type="button" id="xo-pp-prev" aria-label="Previous issue in the table order" title="Previous issue in the table order (left arrow or [)">Prev</button><button type="button" id="xo-pp-next" aria-label="Next issue in the table order" title="Next issue in the table order (right arrow or ])">Next</button><button type="button" id="xo-pp-x" aria-label="Collapse the properties panel to its edge tab" title="Collapse the panel (Escape)">Close</button></div>`
    + `<div class="xo-pnb" id="xo-pp-nb" hidden></div><div class="xo-pc" id="xo-pp-c" aria-live="polite"></div></div></aside>`;
}

/**
 * The JSON of the panel's photos: for each pin with photos the picture bytes (`#xo-pp-data/pins/<n>/ph/<i>/s`, where the public block's image entries point).
 * Everything else the panel shows is in the public block (overheadPayload.ts; overheadDetail.ts says what may be in it); empty when no pin has a photo.
 */
export function panelJson(d: OverheadData): string {
  const pins: Record<number, { ph: Array<{ s: string }> }> = {};
  for (const p of d.pins) {
    const ph = d.details?.[p.n]?.ph;
    if (ph?.length) pins[p.n] = { ph: ph.map((x) => ({ s: x.s })) };
  }
  return Object.keys(pins).length ? safeJson({ pins }) : '';
}

const f2 = (n: number): string => String(Math.round(n * 100) / 100);

/**
 * The plan for a page with the layout: a compact strip (title, region, filter, date, count, legend) as page text above the plan, which is
 * drawn at the size of its pane (pins and labels keep their pixel size, the script sets --u and the scale bar) instead of one picture that
 * is scaled down with its header. Crisp text, and the plan uses all of the pane's height.
 */
export function planPaneHtml(d: OverheadData): string {
  const th = themeOf(d.look ?? 'solid');
  const look = d.look ?? 'solid';
  const bw = Math.max(1e-6, d.bounds[2] - d.bounds[0]);
  const bh = Math.max(1e-6, d.bounds[3] - d.bounds[1]);
  const upx = Math.max(bw / 600, bh / 450);
  const sp = (k: string, v: string): string => `<span><i>${xml(k)}</i>${xml(v)}</span>`;
  const note = lookNote(look, d.cutZ ?? null);
  const count = `${d.pins.length} issue${d.pins.length === 1 ? '' : 's'} on the plan${d.noPin ? `, ${d.noPin} without a pin not shown` : ''}`;
  const strip = `<div class="xo-strip"><b>${xml(d.title ?? `${d.modelName} · issues overhead view`)}</b>${sp('Region', d.regionLabel)}${sp('Filter', d.filtered ? d.filterText : 'Not applied')}${d.subsetText ? sp('Subset', d.subsetText) : ''}${sp('Date', d.date.toISOString().slice(0, 10))}${sp('Count', count)}${note ? sp('Look', note) : ''}${d.since ? `<span>${xml(metaText(d))}</span>` : ''}${dispatchMeta(d).map(([k, v]) => sp(k, v)).join('')}`
    + `<div aria-label="Pins by ${xml(d.legendBy)}">${d.legend.map((e) => `<span><u style="background:${e.colour}"></u>${xml(`${e.label} ${e.count}`)}</span>`).join('')}${ringLegend(d)}${dispatchLegend(d)}</div>${d.droppedProps.length ? `<div><span>Properties left out (private or not on any issue): ${xml(d.droppedProps.join(', '))}</span></div>` : ''}</div>`;
  const vb = `${f2(d.bounds[0])} ${f2(-d.bounds[3])} ${f2(bw)} ${f2(bh)}`;
  const svg = `<svg class="xo-psvg" viewBox="${vb}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${xml(`Overhead view of ${d.pins.length} issues, ${d.regionLabel}`)}" style="--u:${Number(upx.toPrecision(4))}"><title>${xml(d.title ?? `${d.modelName}: issues, ${d.regionLabel}`)}</title><style>${styleFor(look)}</style>${mapContent(d, upx, true)}</svg>`;
  return `<div class="plan xo-planp">${strip}<div class="xo-pmap" id="xo-pmap" data-bw="${f2(bw)}" data-bh="${f2(bh)}" data-cx="${f2((d.bounds[0] + d.bounds[2]) / 2)}" data-cy="${f2(-(d.bounds[1] + d.bounds[3]) / 2)}">${svg}${d.pins.some((p) => p.caption) ? '<div id="xo-pcaps" aria-hidden="true"></div>' : ''}<div class="xo-psb" id="xo-psb" aria-hidden="true"></div><svg class="xo-pn" width="46" height="46" viewBox="-23 -23 46 46" aria-hidden="true"><circle r="23" fill="${th.northBg}" opacity=".85"/>${northArrow(d.northDeg, th.north)}</svg></div></div>`;
}

/** Does a page with this data, layout and picture get the layout (and so the pane form of the plan)? */
export const layoutWanted = (d: OverheadData, layout: LayoutOptions, hasFigure: boolean): boolean => (layout.panel !== 'none' && !!d.details) || hasFigure;

export interface PageLayout {
  /** Style, bar, the layout block around `planHtml` (and the picture), the JSON and the script. */
  css: string;
  bar: string;
  body: string;
  data: string;
  script: string;
  /** The page has the properties panel (its details are in the public block; `data` is only its photos). */
  hasPanel: boolean;
}

/**
 * The layout of a page, or null when the page keeps its plain form: no 3D picture and no panel (no details in the data, or panel = none).
 * `planHtml` is the plan (the SVG card, or the live map); `figure` the 3D picture markup of overheadShotsPage.ts when the page has shots.
 */
export function pageLayout(d: OverheadData, layout: LayoutOptions, planHtml: string, figure: string | null, math = true): PageLayout | null {
  const hasPanel = layout.panel !== 'none' && !!d.details;
  if (!hasPanel && !figure) return null;
  // a 3D start without a picture falls back to the plan
  const panes = figure ? layout.panes : 'plan';
  const showPlan = panes !== '3d';
  const show3 = !!figure && panes !== 'plan';
  const both = showPlan && show3;
  return {
    css: LAYOUT_CSS,
    bar: layoutBar(!!figure, hasPanel),
    body: `<div class="xo-pane" id="xo-lay" data-panes="${panes}" data-panel="${hasPanel ? layout.panel : 'none'}" data-north="${d.northDeg}" data-sc="${d.geo?.scale ?? 1}"><div class="xo-cell xo-c-plan" id="xo-c-plan"${showPlan ? '' : ' hidden'}>${planHtml}</div>`
      + (figure ? `<div class="xo-dv" id="xo-dv1" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize the plan and the 3D picture (left and right arrow keys)" aria-valuemin="20" aria-valuemax="80" aria-valuenow="50"${both ? '' : ' hidden'}></div><div class="xo-cell xo-c-3d" id="xo-c-3d"${show3 ? '' : ' hidden'}>${figure}</div>` : '')
      + (hasPanel ? `<div class="xo-dv" id="xo-dv2" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize the properties panel (left and right arrow keys)" aria-valuemin="${PANEL_MIN}" aria-valuemax="${PANEL_MAX}" aria-valuenow="${PANEL_DEFAULT}"${layout.panel === 'open' ? '' : ' hidden'}></div>${panelMarkup(layout.panel === 'open')}` : '')
      + '</div>',
    data: hasPanel && panelJson(d) ? `<script type="application/json" id="xo-pp-data">${panelJson(d)}</script>` : '',
    hasPanel,
    // the table pages run the Nearby maths of the live page (GPS_MATH_JS); the live page has it already
    script: `${math && hasPanel ? `<script>${GPS_MATH_JS}</script>` : ''}${d.pins.some((p) => p.caption) ? `<script>${CAPTION_JS}</script>` : ''}<script>${PANEL_SCRIPT}</script>`,
  };
}

export type { ShotsData };
