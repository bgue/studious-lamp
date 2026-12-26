// Overhead HTML with a live map: the model seen from above that pans, zooms and turns, and the walk to an issue: "You are here" with the
// direction you are walking and a trail, a compass rose that follows the device heading, "Heading up", a direction funnel on the dot that turns green when it is on the selected issue,
// pins that merge into a count bubble where they overlap, directions in the phone's maps app, and a calibration for a model whose place is a
// little off. One file, built as a string (no DOM). The script is plain JavaScript. Tested in tests/issues-overhead-gps.test.ts and
// tests/issues-overhead-map.test.ts (strings and maths) and bench/smoke-overhead-gps.mjs (a browser with a mocked position).
//
// Privacy. The device position is read in the page and used in the page: it is drawn, measured, and (as a calibration offset only)
// kept in localStorage of this file's origin. The course and the trail of the last positions live in memory only and are gone when the page
// closes. The page makes no network request at all: no script here calls fetch, XMLHttpRequest, a beacon or a socket, there are no map tiles or
// other images, fonts or scripts from outside, and the CSP of the file (default-src 'none') would stop one. The Directions links carry the
// issue's place, never yours, and only go anywhere when tapped.

import { INSIDE_JS, INSIDE_TEXT, OFF_CSS, OFF_HTML, OFF_JS } from '../field/inside';
import { sunTags } from './overheadSun';
import { metaText, ringLegend, sincePart } from './overheadSincePage';
import { dispatchCss, dispatchLegend, dispatchMeta } from './overheadDispatchPage';
import { niceScale, mapContent, tableParts, xml, HTML_CSS, TABLE_SCRIPT, styleFor, lookPageCss } from './overheadSvg';
import { themeOf } from './overheadLook';
import { GPS_MATH_JS, contentSecurityPolicy } from './overheadGps';
import { NEARBY_DEFAULT, nearbyRadii, parseNearby } from './overheadNearby';
import type { OverheadData } from './overheadModel';
import { SHOTS_CSS, SHOTS_SCRIPT, hasShots, shotsJson, shotsMarkup } from './overheadShotsPage';
import type { ShotsData } from './overheadShotsPage';
import { DEFAULT_LAYOUT } from './overheadDetail';
import type { LayoutOptions } from './overheadDetail';
import { pageLayout } from './overheadPanel';
import { progressPart } from './overheadProgress';
import { updatesPart } from './overheadUpdates';
import { payloadScript, readerScript } from './overheadPayload';
import { CAPTION_JS } from './issueCaption';
import { FIELD_RUNTIME_JS } from '../field/runtime.gen';
import { FIELD_CSS } from '../field/css';

const CSS = `
main.xg{max-width:1280px;margin:0 auto;padding:12px}
.xg h1{font-size:18px;margin:0 0 4px}
.xg-meta{margin:0 0 8px;color:var(--mu);font-size:13px}
.xg-meta b{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--mu);font-weight:600;margin-right:6px}
.xg-meta span{display:inline-block;margin-right:14px}
.xg-legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin:0 0 10px;font-size:12px}
.xg-legend span{display:inline-flex;gap:6px;align-items:center}
.xg-legend i{width:11px;height:11px;border-radius:50%;border:1px solid #10151c}
.xg-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.xg-bar button,.xg-nav button{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:8px 12px;min-height:44px;cursor:pointer}
.xg-bar button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xg-bar button:disabled,.xg-nav button:disabled{opacity:.5;cursor:default}
.xg-bar button:focus-visible,.xg-nav button:focus-visible,.xg-nav a:focus-visible,.xg-cl button:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
ul.xg-msg{list-style:none;margin:0 0 8px;padding:0;font-size:13px}
ul.xg-msg li{padding:6px 10px;margin:0 0 4px;border-radius:6px;background:var(--wb);border:1px solid var(--bs)}
ul.xg-msg li.err{background:var(--eb);border-color:var(--bs)}
ul.xg-msg li.ok{background:var(--ob);border-color:var(--bs)}
.xg-map{position:relative;height:min(72vh,720px);min-height:300px;background:#f3f4f6;border:1px solid #d3d8df;border-radius:6px;overflow:hidden;touch-action:none;cursor:grab;user-select:none}
.xg-map svg.xo-svg{position:absolute;inset:0;width:100%;height:100%;display:block}
.xg-map .xo-u{transform:scale(var(--u,1)) rotate(var(--ur,0deg))}
.xo-pin.cl{display:none}
.xo-cluster{cursor:pointer}
.xo-cluster text{font:700 11px system-ui,sans-serif;text-anchor:middle;fill:#10151c;pointer-events:none}
.xg-sb,.xg-nr{position:absolute;color:#27303b;font:11px system-ui,sans-serif;background:rgba(255,255,255,.94);border-radius:4px}
.xg-sb{left:10px;bottom:10px;padding:4px 8px 3px;pointer-events:none}
.xg-nr{right:10px;top:10px;width:64px;height:64px;border-radius:50%;padding:0;border:1px solid #c9ced6;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.18)}
.xg-nr svg{display:block}
.xg-cl{position:absolute;left:10px;right:10px;bottom:46px;max-height:46%;overflow:auto;background:var(--sf);border:1px solid var(--bs);border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.25);padding:6px;z-index:2;cursor:auto}
.xg-cl[hidden]{display:none}
.xg-cl h3{font-size:12px;margin:2px 6px 6px;color:var(--mu);font-weight:600}
.xg-cl button{display:flex;gap:8px;align-items:center;width:100%;text-align:left;font:inherit;background:none;border:0;border-radius:6px;padding:8px 6px;min-height:40px;cursor:pointer}
.xg-cl button:hover{background:var(--hv)}
.xg-cl i{flex:none;width:12px;height:12px;border-radius:50%;border:1px solid #10151c}
.xg-nav{margin:8px 0 0;padding:10px 12px;background:var(--sf);border:1px solid var(--bd);border-radius:6px;display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.xg-nav .xg-sel{font-weight:600;flex:1 1 220px;min-width:0}
.xg-nav .xg-go{font-size:20px;font-weight:700;font-variant-numeric:tabular-nums}
.xg-nav .xg-turn{flex:1 1 100%;font-size:20px;font-weight:700;color:var(--ac)}
.xg-nav .xg-turn small{font-size:12px;font-weight:500;color:var(--mu);margin-left:6px}
.xg-nav .xg-turn:empty{display:none}
.xg-nav a{color:var(--ac);font-weight:600;padding:8px 4px}
.xg-cal{flex:1 1 100%;font-size:12px;color:var(--mu)}
td.xg-d{white-space:nowrap;font-variant-numeric:tabular-nums}
tbody tr.sel{background:var(--rs)}
.xo-pin.sel circle{stroke:#e5322d;stroke-width:3.2}
.xg-priv{color:var(--mu);font-size:12px;margin:10px 0}
.xg-nb{margin:0 0 8px;padding:8px;background:var(--sf);border:1px solid var(--bd);border-radius:6px;display:flex;flex-direction:column;gap:8px;touch-action:pan-y}
.xg-nb[hidden]{display:none}
.xg-nbr{display:flex;gap:6px;align-items:stretch}
.xg-nb button{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:8px 6px;min-height:44px;min-width:44px;cursor:pointer;flex:1 1 0}
.xg-nb button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
.xg-nb button:disabled{opacity:.5;cursor:default}
.xg-nb button:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.xg-opts{display:flex;flex-direction:column;gap:8px}
.xg-nbsum{display:none}
.xo-chip{display:inline-block;background:var(--hv);color:var(--ac);border-radius:10px;padding:1px 8px;margin-right:8px;font-size:12px;font-weight:600}
.xg-nba{font-size:13px;color:var(--mu);overflow-wrap:anywhere}
.xg-nbpin{flex:1 1 0;min-width:0;display:flex;gap:6px;align-items:center;font-size:13px}
.xg-nbpin input{flex:1 1 0;min-width:0;width:100%;font:inherit;min-height:44px;padding:4px 8px;border:1px solid var(--bs);border-radius:6px;box-sizing:border-box}
.xg-menu{position:fixed;z-index:40;background:var(--sf);border:1px solid var(--bs);border-radius:8px;box-shadow:0 2px 12px rgba(0,0,0,.3);padding:4px;max-width:min(280px,90vw)}
.xg-menu[hidden]{display:none}
.xg-menu button{display:block;width:100%;text-align:left;font:inherit;background:none;border:0;border-radius:6px;padding:10px 12px;min-height:44px;cursor:pointer}
.xg-menu button:hover,.xg-menu button:focus-visible{background:var(--hv);outline:none}
.xg-nbc{flex:1 1 0;align-self:center;text-align:right;font-size:16px;font-weight:700;font-variant-numeric:tabular-nums}
.xg-nbflip{display:flex;gap:8px;align-items:stretch;touch-action:pan-y}
.xg-nb .xg-nbflip button{flex:0 0 27%;min-height:56px;font-size:17px;font-weight:700}
.xg-nbi{flex:1 1 0;min-width:0;display:flex;flex-direction:column;justify-content:center;text-align:center;font-size:13px;line-height:1.3}
.xg-nbi b{font-size:18px;font-variant-numeric:tabular-nums}
.xg-nbi span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xg-nbi .xg-t{color:var(--ac);font-weight:600}
.xo-ring{animation:xg-ring 1.4s ease-out infinite;transform-box:fill-box;transform-origin:center}
@keyframes xg-ring{0%{opacity:1;transform:scale(.8)}70%{opacity:.35;transform:scale(1.25)}100%{opacity:1;transform:scale(.8)}}
@media (prefers-reduced-motion:reduce){.xo-ring{animation:none}}
@media (max-width:700px){main.xg{padding:8px}.xg-map{height:62vh}.xg-bar button,.xg-nav button{flex:1 1 auto}
.xg-nb .xg-nbflip{position:fixed;left:0;right:0;bottom:0;z-index:25;margin:0;padding:6px 8px calc(6px + env(safe-area-inset-bottom));background:var(--sf);border-top:1px solid var(--bs);box-shadow:0 -2px 8px rgba(0,0,0,.2)}
body.nbon{padding-bottom:84px}
body.nbon .xo-pp,body.nbon .xo-pp.open{bottom:72px}
.xg-nb{position:sticky;top:0;z-index:15;margin:0 0 6px;padding:6px;gap:6px;max-height:70vh;overflow:auto}
.xg-nb .xg-nbsum{display:block;flex:none;width:100%;text-align:left;font-weight:600}
.xg-nb:not(.open) .xg-opts{display:none}
body.nbon .xg-map,body.nbon .xo-pane .xg-map{height:calc(100vh - 235px)}
body.nbon .xo-pp.peek{max-height:none}
body.nbon .xo-pp.peek .xo-pc,body.nbon .xo-pp.peek #xo-pp-prev,body.nbon .xo-pp.peek #xo-pp-next{display:none}
body.nbon .xo-pnb{cursor:pointer;touch-action:none}
body.nbon .xo-pnb::before{content:'';display:block;width:36px;height:4px;margin:0 auto 5px;border-radius:2px;background:var(--bs)}}
.xg-cap{position:absolute;z-index:1;font:600 11px system-ui,sans-serif;line-height:1.3;color:#1c2430;white-space:nowrap;pointer-events:none;padding:0 3px;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 2px #fff}
.xg-cap.hov{background:#fff;border:1px solid #aeb6c2;border-radius:4px;box-shadow:0 1px 4px rgba(0,0,0,.25);z-index:3}
.xg-nonb #xo-nb-btn{display:none}
#xo-caps{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.xg-nocmp #xo-compass,.xg-nocmp #xo-hup,.xg-nocmp #xo-nr{display:none}
@media (min-width:701px){
.xg-nb{flex-direction:row;flex-wrap:wrap;align-items:center;gap:6px;padding:3px 6px;margin:0 0 6px}
.xg-nb .xg-nbsum{display:block;flex:0 1 auto;width:auto;text-align:left;font-weight:600;min-height:36px;padding:3px 10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:46%}
.xg-nb .xg-nbflip{flex:1 1 280px;gap:6px;align-items:center}
.xg-nb .xg-nbflip button{flex:0 0 auto;min-width:72px;min-height:36px;font-size:14px;padding:3px 10px}
.xg-nbi{flex-direction:row;gap:10px;align-items:center;justify-content:center;font-size:13px}
.xg-nbi b{font-size:14px}
.xg-nb:not(.open) .xg-opts{display:none}
.xg-nb.open .xg-opts{flex:1 1 100%}}
@media print{.xg-bar,.xg-nav,.xg-nb,ul.xg-msg{display:none}.xg-map{height:520px}}`;

/** The script of the live page: the map, "You are here", the course and trail, the compass, Heading up, the clusters, the navigation and the calibration. */
const UI_JS = `(function(){
'use strict';
var NS='http://www.w3.org/2000/svg',G=JSON.parse(document.getElementById('xo-geo').textContent),GR=((XP.page||{}).frame||{}).georef||{shift:[0,0]},T={lat:GR.lat,lon:GR.lon,rot:GR.rotation,sc:GR.scale,sx:GR.shift[0],sy:GR.shift[1]},CAL0=XG.CAL0,D2R=Math.PI/180;
// the issues come from the public block (title, status, place, level); the colour and caption of a pin are on its element of the plan
G.T=T;G.north=GR.rotation;
G.pins=XP.list.map(function(i){var e=document.getElementById('xo-p'+i.n),p={n:i.n,g:i.guid,s:i.status,x:i.position.x,y:i.position.y,lat:i.lat,lon:i.lon,o:XG.isOpen(i.status)?1:0,p:XG.prank(i.priority||''),t:i.title,c:e?e.getAttribute('data-c'):''},l=e?e.getAttribute('data-ls'):null,c=e?e.getAttribute('data-cap'):null;
if(i.level)p.lv=i.level;else if(l)p.ls=l;if(c){p.cap=c;p.cr=Number(e.getAttribute('data-cr'))||0}return p});
function $(id){return document.getElementById(id)}
var map=$('xo-map'),svg=$('xo-live'),ov=$('xo-ov'),rotG=$('xo-rot'),clG=$('xo-cl'),pinsG=map.querySelector('.xo-pins'),rose=$('xo-rose'),face=$('xo-face');
pinsG.parentNode.insertBefore(clG,pinsG);
var pins={},pinEl={};G.pins.forEach(function(p){pins[p.n]=p;pinEl[p.n]=$('xo-p'+p.n)});
var framed=false,vp={cx:0,cy:0,s:1},cal=CAL0,calPts=[],sel=null,me=null,follow=false,heading=null,headingAcc=null,headingAt=0,oriFrame=0,navAt=0,navLater=0,watchId=null,oriOn=false,course=null,trail=[],rot=0,hup=false,sig='';
var hooks=[],KEY='xo-cal:'+G.id,MOVING_MS=8000,TRAIL_MAX=30;
var narrow=window.matchMedia?window.matchMedia('(max-width:700px)'):{matches:false};
var lp={t:0,fired:false,x:0,y:0};
var nb={peek:true,on:false,r:G.nb||25,same:false,touched:false,pref:null,anchor:null,mode:null,list:[],prev:null};
function save(v){try{if(v===null)localStorage.removeItem(KEY);else localStorage.setItem(KEY,JSON.stringify(v))}catch(e){}}
function restore(){try{var s=localStorage.getItem(KEY);return s?JSON.parse(s):null}catch(e){return null}}
// ---- messages
var msgs={};
${INSIDE_JS}
function msg(k,text,cls){if(text)msgs[k]={t:text,c:cls||''};else delete msgs[k];var b=$('xo-gps-msg');if(!b)return;b.textContent='';for(var key in msgs){var li=document.createElement('li');li.textContent=msgs[key].t;if(msgs[key].c)li.className=msgs[key].c;li.setAttribute('data-k',key);b.appendChild(li)}}
// ---- view. The map may be turned by rot degrees (clockwise) about the middle of the view; the view point (x, -y) is shown at R(rot) of it.
function size(){var r=map.getBoundingClientRect();return{w:Math.max(1,r.width),h:Math.max(1,r.height)}}
function unrot(ox,oy){var c=Math.cos(-rot*D2R),s=Math.sin(-rot*D2R);return[ox*c-oy*s,ox*s+oy*c]}
function toPlan(cx,cy){var r=map.getBoundingClientRect(),v=unrot(cx-r.left-r.width/2,cy-r.top-r.height/2);return{x:vp.cx+v[0]*vp.s,y:-(vp.cy+v[1]*vp.s)}}
function toScreen(x,y){var c=Math.cos(rot*D2R),s=Math.sin(rot*D2R),dx=(x-vp.cx)/vp.s,dy=(-y-vp.cy)/vp.s;return[dx*c-dy*s,dx*s+dy*c]}
function scaleBar(){var t=vp.s*120,p=Math.pow(10,Math.floor(Math.log(t)/Math.LN10)),best=p,i,c=[1,2,5,10];for(i=0;i<4;i++)if(Math.abs(c[i]*p-t)<Math.abs(best-t))best=c[i]*p;
var px=best/vp.s,tx=best>=1000?(best/1000)+' km':best>=1?best+' m':Math.round(best*100)+' cm';
$('xo-sb').innerHTML='<svg width="'+(Math.ceil(px)+56)+'" height="26" style="display:block;overflow:visible"><path d="M1 13v7h'+px.toFixed(1)+'v-7M'+(px/2).toFixed(1)+' 16v4" fill="none" stroke="#27303b" stroke-width="1.4"/><text x="1" y="11" font-size="11" font-weight="600" fill="#27303b">0</text><text x="'+(px+4).toFixed(1)+'" y="19" font-size="11" font-weight="600" fill="#27303b">'+tx+'</text></svg>'}
function northDeg(){return G.north+cal.rot*180/Math.PI}
function drawRose(){
if(rose)rose.setAttribute('transform','rotate('+(rot-northDeg())+')');
if(face){if(oriOn&&heading!==null){face.setAttribute('transform','rotate('+(heading-northDeg()+rot)+')');face.setAttribute('visibility','visible')}else face.setAttribute('visibility','hidden')}
map.setAttribute('data-rot',String(Math.round(rot*10)/10));map.setAttribute('data-north',String(Math.round(rot-northDeg())))}
function applyView(){var z=size();svg.setAttribute('viewBox',(vp.cx-vp.s*z.w/2)+' '+(vp.cy-vp.s*z.h/2)+' '+(vp.s*z.w)+' '+(vp.s*z.h));svg.style.setProperty('--u',String(vp.s));svg.style.setProperty('--ur',(-rot)+'deg');
rotG.setAttribute('transform','rotate('+rot+' '+vp.cx+' '+vp.cy+')');drawRose();scaleBar();clusters();caps()}
// ---- captions: a short text beside each pin that shows, laid out in pixels so that none covers another (the same algorithm as the viewer's); a hidden one shows on hover
var fitS=1;function phoneUi(){return document.body.classList.contains('xf-phone')}
function capText(n){var c=pins[n].cap;return phoneUi()&&vp.s>fitS*0.5?(c.replace(/^#\\d+( \\u00b7 )?/,'')||c):c}
function capEl(n,x,y,hov){var s=document.createElement('span');s.className='xg-cap'+(hov?' hov':'');s.setAttribute('data-n',String(n));s.textContent=capText(n);s.style.left=Math.round(x)+'px';s.style.top=Math.round(y)+'px';return s}
var capHidden={};
function caps(){var box=$('xo-caps');if(!box||!G.cap)return;var z=size(),items=[],all=[],n,p,q,x,y,res,i;
for(n in pins){p=pins[n];if(pinEl[n]&&pinEl[n].classList.contains('cl'))continue;q=toScreen(p.x,p.y);x=q[0]+z.w/2;y=q[1]+z.h/2;if(x<-12||y<-12||x>z.w+12||y>z.h+12)continue;all.push({x:x,y:y});
if(p.cap)items.push({id:p.n,x:x,y:y,w:XCAP.width(capText(p.n).length,phoneUi()?13:11),h:XCAP.height(phoneUi()?13:11),priority:(p.n===sel?1e6:0)+(p.cr||0)})}
res=XCAP.layout(items,{pinR:11,width:z.w,height:z.h,obstacles:all});
box.textContent='';capHidden={};
for(i=0;i<res.placed.length;i++)box.appendChild(capEl(res.placed[i].id,res.placed[i].x,res.placed[i].y,false));
for(i=0;i<res.hidden.length;i++){q=toScreen(pins[res.hidden[i]].x,pins[res.hidden[i]].y);capHidden[res.hidden[i]]=[q[0]+z.w/2+13,q[1]+z.h/2-8]}
box.setAttribute('data-shown',String(res.placed.length));box.setAttribute('data-hidden',String(res.hidden.length))}
map.addEventListener('pointerover',function(e){var box=$('xo-caps');if(!box)return;var old=box.querySelector('.hov');if(old)old.remove();var pin=e.target.closest&&e.target.closest('.xo-pin');if(!pin)return;var n=Number(pin.getAttribute('data-n'));if(capHidden[n])box.appendChild(capEl(n,capHidden[n][0],capHidden[n][1],true))});
function fit(){var z=size(),b=G.bounds;vp.s=Math.max((b[2]-b[0])/z.w,(b[3]-b[1])/z.h)*1.04;fitS=vp.s;vp.cx=(b[0]+b[2])/2;vp.cy=-(b[1]+b[3])/2;applyView()}
// the first fix after You are here frames the plan and the dot together (nearby positions only)
function fitWith(p,acc){var z=size(),b=G.bounds,r=Math.min(Math.max(acc||0,3),60),x0=Math.min(b[0],p[0]-r),x1=Math.max(b[2],p[0]+r),y0=Math.min(b[1],p[1]-r),y1=Math.max(b[3],p[1]+r);vp.s=Math.max((x1-x0)/z.w,(y1-y0)/z.h)*1.1;vp.cx=(x0+x1)/2;vp.cy=-(y0+y1)/2;applyView()}
function visible(n){var z=size(),m=20,p=pins[n],q=toScreen(p.x,p.y);return Math.abs(q[0])<z.w/2-m&&Math.abs(q[1])<z.h/2-m}
function tell(){for(var hk=0;hk<hooks.length;hk++)hooks[hk]()}
function setFollow(on){follow=on;var b=$('xo-follow');if(b)b.setAttribute('aria-pressed',String(on));tell()}
// ---- pointer: pan, pinch, wheel, tap a pin or a cluster
var ptrs={},nPtr=0,drag=null,pinch=null;
map.addEventListener('pointerdown',function(e){if(e.target.closest&&e.target.closest('.xg-cl,.xg-nr,.xg-menu,.xf-fab'))return;lpStart(e);try{map.setPointerCapture(e.pointerId)}catch(x){}
if(!ptrs[e.pointerId])nPtr++;ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
if(nPtr===2){var k=Object.keys(ptrs),a=ptrs[k[0]],b=ptrs[k[1]];pinch={d:Math.hypot(a.x-b.x,a.y-b.y),s:vp.s};drag=null;return}
if(nPtr>2)return;drag={sx:e.clientX,sy:e.clientY,cx:vp.cx,cy:vp.cy,moved:false,target:e.target,touch:e.pointerType!=='mouse'}});
map.addEventListener('pointermove',function(e){if(!ptrs[e.pointerId])return;ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
if(pinch&&nPtr>=2){var k=Object.keys(ptrs),a=ptrs[k[0]],b=ptrs[k[1]],d=Math.hypot(a.x-b.x,a.y-b.y),mx=(a.x+b.x)/2,my=(a.y+b.y)/2,p0=toPlan(mx,my);
vp.s=Math.min(1e5,Math.max(1e-3,pinch.s*(pinch.d/Math.max(d,1))));var p1=toPlan(mx,my);vp.cx+=p0.x-p1.x;vp.cy-=p0.y-p1.y;applyView();return}
if(!drag)return;var dx=e.clientX-drag.sx,dy=e.clientY-drag.sy;if(!drag.moved&&Math.hypot(dx,dy)<5)return;drag.moved=true;lpStop();setFollow(false);var v=unrot(dx,dy);vp.cx=drag.cx-v[0]*vp.s;vp.cy=drag.cy-v[1]*vp.s;applyView()});
function end(e){lpStop();if(ptrs[e.pointerId]){delete ptrs[e.pointerId];nPtr--}if(nPtr<2)pinch=null;var d=drag;if(!d||nPtr)return;drag=null;
if(lp.fired){lp.fired=false;return}
if(!d.moved){var t=d.target&&d.target.closest?d.target:null,cl=t?t.closest('.xo-cluster'):null,pin=t?t.closest('.xo-pin'):null;
if(!cl&&!pin&&d.touch){var h=nearestMark(d.sx,d.sy);if(h){cl=h.closest('.xo-cluster');pin=h.closest('.xo-pin')}}
if(cl){tapCluster(cl);return}hideList();select(pin?(sel===Number(pin.getAttribute('data-n'))?null:Number(pin.getAttribute('data-n'))):null,true)}}
// a thumb is wider than a pin: a tap within 22 px of a pin or a bubble (a 44 px target) takes the nearest one
function nearestMark(x,y){var els=map.querySelectorAll('.xo-pin:not(.cl),.xo-cluster'),best=null,bd=22,i,r,d;for(i=0;i<els.length;i++){r=els[i].getBoundingClientRect();if(!r.width)continue;d=Math.hypot(r.left+r.width/2-x,r.top+r.height/2-y);if(d<bd){bd=d;best=els[i]}}return best}
map.addEventListener('pointerup',end);map.addEventListener('pointercancel',end);
map.addEventListener('wheel',function(e){e.preventDefault();var p0=toPlan(e.clientX,e.clientY);vp.s=Math.min(1e5,Math.max(1e-3,vp.s*Math.exp(e.deltaY*0.0015)));var p1=toPlan(e.clientX,e.clientY);vp.cx+=p0.x-p1.x;vp.cy-=p0.y-p1.y;applyView()},{passive:false});
map.addEventListener('dblclick',function(e){if(e.target.closest&&e.target.closest('.xg-cl,.xg-nr'))return;fit()});
// ---- pin clusters: pins that would overlap at this zoom become one bubble with a count; the selected pin never joins one
var CL_PX=24;
function clusters(){
var r=CL_PX*vp.s,res=XG.cluster(G.pins,r,sel),key=res.clusters.map(function(c){return c.ns.join('.')}).join('|')+'#'+sel;
if(key===sig)return;sig=key;var i,j,html='',inCl={};
for(i=0;i<res.clusters.length;i++){var c=res.clusters[i],cols=c.ns.map(function(n){return pins[n].c}),big=c.ns.length>99?'99+':String(c.ns.length);
for(j=0;j<c.ns.length;j++)inCl[c.ns[j]]=1;
html+='<g class="xo-cluster" data-ns="'+c.ns.join(',')+'" data-same="'+(c.same?1:0)+'" transform="translate('+c.x.toFixed(3)+' '+(-c.y).toFixed(3)+')"><title>'+c.ns.length+' issues</title><g class="xo-u"><circle r="16.5" fill="#fff" stroke="#10151c" stroke-width="1.3"/>'+XG.pie(cols,15)+'<circle r="9.6" fill="#fff"/><text dy=".36em">'+big+'</text></g></g>'}
clG.innerHTML=html;
for(var n in pinEl)if(pinEl[n])pinEl[n].classList[inCl[n]?'add':'remove']('cl');
if(sel!==null&&pinEl[sel])pinsG.appendChild(pinEl[sel])}
function hideList(){var l=$('xo-cl-list');if(l)l.hidden=true}
function tapCluster(el){
var ns=el.getAttribute('data-ns').split(',').map(Number),same=el.getAttribute('data-same')==='1';
if(same){showList(ns);return}
var x0=1e18,y0=1e18,x1=-1e18,y1=-1e18;ns.forEach(function(n){var p=pins[n];x0=Math.min(x0,p.x);x1=Math.max(x1,p.x);y0=Math.min(y0,p.y);y1=Math.max(y1,p.y)});
var z=size(),w=Math.max(x1-x0,0.5),h=Math.max(y1-y0,0.5);setFollow(false);hideList();
vp.s=Math.min(vp.s*0.5,Math.max(w,h)/(0.6*Math.min(z.w,z.h)));vp.cx=(x0+x1)/2;vp.cy=-(y0+y1)/2;applyView()}
function showList(ns){var l=$('xo-cl-list');if(!l)return;l.textContent='';var h=document.createElement('h3');h.textContent=ns.length+' issues at this place';l.appendChild(h);
ns.forEach(function(n){var b=document.createElement('button'),i=document.createElement('i');b.type='button';b.setAttribute('data-n',n);i.style.background=pins[n].c;b.appendChild(i);b.appendChild(document.createTextNode('#'+n+' '+pins[n].t));b.addEventListener('click',function(){hideList();select(n,false)});l.appendChild(b)});l.hidden=false}
// ---- selection
function select(n,fromMap,noPan){
sel=n;var i,ps=document.querySelectorAll('.xo-pin'),rs=document.querySelectorAll('#xo-table tbody tr');
for(i=0;i<ps.length;i++)ps[i].classList[Number(ps[i].getAttribute('data-n'))===n?'add':'remove']('sel');
for(i=0;i<rs.length;i++)rs[i].classList[Number(rs[i].getAttribute('data-n'))===n?'add':'remove']('sel');
if(n!==null&&!noPan){if(!visible(n)){setFollow(false);vp.cx=pins[n].x;vp.cy=-pins[n].y;applyView()}if(!fromMap&&map.scrollIntoView&&!document.body.classList.contains('xf'))map.scrollIntoView({block:'nearest',behavior:'smooth'});}
nbUpdate(true);clusters();draw();nav()}
var tb=document.querySelector('#xo-table tbody');
tb.addEventListener('click',function(e){if(e.target.closest('a'))return;var r=e.target.closest('tr');if(!r)return;var n=Number(r.getAttribute('data-n'));hideList();select(sel===n?null:n,false)});
// ---- where a pin really is (after calibration), directions
function pinLL(n){var p=XG.calInvert(cal,[pins[n].x,pins[n].y]);return XG.planToLL(T,p[0],p[1])}
var UA=navigator.userAgent||'',IOS=/iPad|iPhone|iPod/.test(UA)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1),AND=/Android/i.test(UA);
function dirUrl(n){var ll=pinLL(n),a=ll[0].toFixed(6),o=ll[1].toFixed(6);
if(AND)return 'geo:'+a+','+o+'?q='+a+','+o+'('+encodeURIComponent('Issue '+n)+')';
if(IOS)return 'https://maps.apple.com/?daddr='+a+','+o+'&dirflg=w';
return 'https://www.google.com/maps/dir/?api=1&destination='+a+','+o+'&travelmode=walking'}
function links(){var as=document.querySelectorAll('a.xg-dir'),i,n;for(i=0;i<as.length;i++){n=Number(as[i].getAttribute('data-n'));as[i].setAttribute('href',dirUrl(n))}
var d=$('xo-nav-dir');if(d){if(sel!==null){d.setAttribute('href',dirUrl(sel));d.hidden=false}else d.hidden=true}}
// ---- you are here
function info(n){var p=pins[n];if(!me)return null;
if(me.far){var ll=pinLL(n);return{d:XG.haversine(me.lat,me.lon,ll[0],ll[1]),b:XG.initialBearing(me.lat,me.lon,ll[0],ll[1])}}
var e=XG.vecToEnu(T,p.x-me.plan[0],p.y-me.plan[1]);return{d:Math.hypot(e[0],e[1]),b:XG.bearing(e[0],e[1])}}
function say(i){return XG.fmtWay(i.d)+' '+XG.compass(i.b)}
function moving(){return !!course&&course.brg!==null&&Date.now()-course.t<MOVING_MS}
// the funnel: the way the phone faces, else the way you walk (fainter when that was a while ago). h, half its width, where it comes from
function funnel(){
if(oriOn&&heading!==null)return{h:heading,half:XG.funnelHalf(headingAcc),how:'facing',old:false};
if(course&&course.brg!==null)return{h:course.brg,half:XG.funnelHalf(null),how:moving()?'walking':'last steps',old:!moving()};return null}
// metres: up to here the plan shows both you and the issue
var WAY_FIT=150;
// closer than GPS can tell: look around
function near(i){return i.d<=Math.max(5,me.acc||0)}
function nav(){
links();var s=$('xo-nav-sel'),g=$('xo-nav-go'),nx=$('xo-next'),at=$('xo-here'),cr=$('xo-calreset'),tr=$('xo-nav-turn');
if(s){s.textContent=sel===null?'Select a pin or a row for the distance and direction.':'#'+sel+' '+pins[sel].t}
var i=sel!==null&&me?info(sel):null;
if(g){g.textContent=i?say(i)+' ('+Math.round(i.b)+'\\u00B0)':(sel!==null?(watchId===null?'Press You are here':'Waiting for your position...'):'')}
if(tr){var fu=i?funnel():null,hint='',how='';
if(i&&near(i))hint='Close by: look around. GPS can be off by '+Math.round(me.acc||0)+' m.';
else if(fu){hint=XG.inFunnel(fu.h,i.b,fu.half)?'In the funnel: ahead of you':'Turn until the funnel is on the red line';how=fu.how==='facing'?'the way you face':fu.how==='walking'?'your walking direction':'your last steps'}
else if(i)hint='Turn the compass on, or walk a few steps, to see the funnel.';
if(fu)tr.setAttribute('data-in',String(XG.inFunnel(fu.h,i.b,fu.half)));else tr.removeAttribute('data-in');
tr.setAttribute('data-src',fu?fu.how:i?'none':'');
if(tr.getAttribute('data-t')!==hint+how){tr.setAttribute('data-t',hint+how);tr.textContent=hint;if(how){var sm=document.createElement('small');sm.textContent=how;tr.appendChild(sm)}}}
if(nx)nx.disabled=!me;if(at)at.disabled=!(me&&sel!==null&&!me.far);if(cr)cr.disabled=calPts.length===0;
var cc=$('xo-cal');if(cc)cc.textContent=calText();
var ds=document.querySelectorAll('td.xg-d'),k,r,n,v;for(k=0;k<ds.length;k++){r=ds[k].parentNode;n=Number(r.getAttribute('data-n'));v=me?info(n):null;ds[k].textContent=v?say(v):'';ds[k].setAttribute('data-v',v?String(v.d):'1000000000')}
nbRender();tell()}
function calText(){if(!calPts.length)return 'Calibration: none. Stand at a pin, select it and press I\\u2019m at this pin if the dot is not where you are.';
var q=XG.vecToEnu(T,cal.ox,cal.oy),e=q[0],n=q[1],t='Calibrated with '+calPts.length+' pin'+(calPts.length>1?'s':'')+': shifted '+Math.abs(e).toFixed(1)+' m '+(e>=0?'east':'west')+' and '+Math.abs(n).toFixed(1)+' m '+(n>=0?'north':'south');
if(cal.rot)t+=', turned '+(cal.rot*180/Math.PI).toFixed(1)+'\\u00B0';return t+'. For this session in this browser only.'}
function pushTrail(raw){var l=trail[trail.length-1];if(l&&Math.hypot(raw[0]-l[0],raw[1]-l[1])*T.sc<1.5)return;trail.push(raw);if(trail.length>TRAIL_MAX)trail.shift()}
function setMe(lat,lon,acc){
var raw=XG.llToPlan(T,lat,lon),plan=XG.calApply(cal,raw),b=G.bounds,cx=Math.max(b[0],Math.min(b[2],plan[0])),cy=Math.max(b[1],Math.min(b[3],plan[1])),e=XG.vecToEnu(T,plan[0]-cx,plan[1]-cy),off=Math.hypot(e[0],e[1]);
var far=off>500;
me={lat:lat,lon:lon,acc:acc,raw:raw,plan:plan,far:far};
if(far){var c=XG.planToLL(T,(b[0]+b[2])/2,(b[1]+b[3])/2);msg('far','You are '+XG.fmtDist(XG.haversine(lat,lon,c[0],c[1]))+' from the site, far outside the plan. The dot is not drawn; the distance and direction to an issue and Directions still work.');setFollow(false)}else msg('far','');
msg('acc',acc>25?'The position is only good to about '+Math.round(acc)+' m (worse than 25 m), so the dot can be well off. Wait for a better fix or move into the open.':'');
msg('wait','');turnMap();nbUpdate(true);draw();nav();if(follow&&!far){vp.cx=plan[0];vp.cy=-plan[1];applyView()}else if(!framed&&!far){framed=true;fitWith(plan,acc)}}
// the course: from the fixes, jitter under 2.5 m (or the accuracy radius) ignored, smoothed; the trail: the last positions, in memory only
function onPos(p){var c=p.coords,en=XG.llToEnu(T,c.latitude,c.longitude);
course=XG.courseStep(course,en[0],en[1],c.accuracy,Date.now());
pushTrail(XG.llToPlan(T,c.latitude,c.longitude));setMe(c.latitude,c.longitude,c.accuracy)}
function draw(){
ov.textContent='';drawNb();if(!me||me.far)return;var x=me.plan[0],y=-me.plan[1],c,i,tp;
if(trail.length>1){var pts='';for(i=0;i<trail.length;i++){tp=XG.calApply(cal,trail[i]);pts+=(i?' ':'')+tp[0].toFixed(3)+','+(-tp[1]).toFixed(3)}
c=document.createElementNS(NS,'polyline');c.setAttribute('points',pts+' '+x.toFixed(3)+','+y.toFixed(3));c.setAttribute('fill','none');c.setAttribute('stroke','#1a73e8');c.setAttribute('stroke-opacity','.55');c.setAttribute('stroke-width','3');c.setAttribute('stroke-linecap','round');c.setAttribute('stroke-linejoin','round');c.setAttribute('vector-effect','non-scaling-stroke');c.setAttribute('id','xo-trail');c.setAttribute('data-n',String(trail.length));ov.appendChild(c);
for(i=0;i<trail.length;i++){tp=XG.calApply(cal,trail[i]);var t=document.createElementNS(NS,'g');t.setAttribute('transform','translate('+tp[0]+' '+(-tp[1])+')');t.setAttribute('class','xo-crumb');t.innerHTML='<g class="xo-u"><circle r="3.4" fill="#fff" fill-opacity="'+(0.35+0.6*(i+1)/trail.length).toFixed(2)+'" stroke="#1a73e8" stroke-width="1.5"/></g>';ov.appendChild(t)}}
c=document.createElementNS(NS,'circle');c.setAttribute('cx',x);c.setAttribute('cy',y);c.setAttribute('r',Math.max(me.acc,1)/T.sc);c.setAttribute('fill','rgba(26,115,232,.16)');c.setAttribute('stroke','#1a73e8');c.setAttribute('stroke-width','1');c.setAttribute('vector-effect','non-scaling-stroke');c.setAttribute('id','xo-acc');ov.appendChild(c);
var fu=funnel();
if(fu){var ti=sel!==null?info(sel):null,inside=!!ti&&XG.inFunnel(fu.h,ti.b,fu.half),fg=document.createElementNS(NS,'g');fg.setAttribute('id','xo-funnel');fg.setAttribute('data-in',String(inside));fg.setAttribute('data-half',String(Math.round(fu.half)));fg.setAttribute('pointer-events','none');fg.setAttribute('transform','translate('+x+' '+y+')');
fg.innerHTML='<g class="xo-u"><g transform="rotate('+(fu.h-northDeg()+rot)+')" opacity="'+(fu.old?.5:1)+'">'+XG.funnelSvg(fu.half,inside)+'</g></g>';ov.appendChild(fg)}
if(sel!==null){var p=pins[sel],dx=p.x-me.plan[0],dy=-(p.y-me.plan[1]),len=Math.hypot(dx,dy);
if(len>1e-6){var l=document.createElementNS(NS,'line');l.setAttribute('x1',x);l.setAttribute('y1',y);l.setAttribute('x2',p.x);l.setAttribute('y2',-p.y);l.setAttribute('stroke','#e5322d');l.setAttribute('stroke-width','3');l.setAttribute('stroke-dasharray','9 5');l.setAttribute('vector-effect','non-scaling-stroke');l.setAttribute('id','xo-arrow');ov.appendChild(l);
var back=Math.min(16*vp.s,len*0.45),hx=p.x-dx/len*back,hy=-p.y-dy/len*back,g=document.createElementNS(NS,'g');g.setAttribute('transform','translate('+hx+' '+hy+')');
g.innerHTML='<g class="xo-u"><g transform="rotate('+(Math.atan2(dy,dx)*180/Math.PI)+')"><path d="M11 0L-6 -8L-6 8z" fill="#e5322d" stroke="#fff" stroke-width="1.2"/></g></g>';ov.appendChild(g)}}
var d=document.createElementNS(NS,'g');d.setAttribute('transform','translate('+x+' '+y+')');
var cb=course&&course.brg!==null?course.brg:null,arrow=cb!==null&&(!oriOn||moving())?'<g id="xo-course" data-deg="'+Math.round(cb)+'" opacity="'+(moving()?1:.5)+'" transform="rotate('+(cb-northDeg()+rot)+')"><path d="M0 -33L10 -15L0 -20L-10 -15z" fill="#1a73e8" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></g>':'';
d.innerHTML='<g class="xo-u">'+arrow+'<circle id="xo-dot" r="8" fill="#1a73e8" stroke="#fff" stroke-width="3"/></g>';
d.setAttribute('id','xo-me');d.setAttribute('data-x',x);d.setAttribute('data-y',y);d.setAttribute('data-acc',me.acc);if(cb!==null)d.setAttribute('data-course',String(Math.round(cb)));ov.appendChild(d)}
// ---- the compass
// A phone sends up to 60 readings a second: smoothed, drawn once a frame, and the texts at most five times a second.
function navSoon(){var w=200-(Date.now()-navAt);if(navLater)return;if(w<=0){navAt=Date.now();nav();return}navLater=setTimeout(function(){navLater=0;navAt=Date.now();nav()},w)}
function onOri(e){var h=null,a=e.webkitCompassAccuracy;if(typeof a==='number'&&a<0)return;if(typeof e.webkitCompassHeading==='number')h=e.webkitCompassHeading;else if(e.absolute===true&&typeof e.alpha==='number')h=(360-e.alpha)%360;if(h===null||isNaN(h))return;
// the reading is for the top of the phone; held sideways the top of the screen is another way
h+=(screen.orientation&&screen.orientation.angle)||window.orientation||0;
var now=Date.now();heading=XG.smoothHeading(heading,h,now-headingAt);headingAt=now;headingAcc=typeof a==='number'?a:null;if(!oriOn){oriOn=true;var b=$('xo-compass');if(b)b.setAttribute('aria-pressed','true');msg('compass','')}
if(!oriFrame)oriFrame=requestAnimationFrame(function(){oriFrame=0;turnMap();drawRose();if(me)draw();navSoon()})}
var oriListening=false;
function listenOri(){if(oriListening)return;oriListening=true;window.addEventListener('deviceorientationabsolute',onOri,true);window.addEventListener('deviceorientation',onOri,true);
setTimeout(function(){if(!oriOn&&navigator.maxTouchPoints>0)msg('compass','This device gave no compass reading, so the rose shows north only. Your walking direction still works.','')},2500)}
function enableCompass(){
if(G.cmp===0)return;
var DOE=window.DeviceOrientationEvent;
if(DOE&&typeof DOE.requestPermission==='function'){try{DOE.requestPermission().then(function(r){if(r==='granted')listenOri();else if(navigator.maxTouchPoints>0)msg('compass','The compass was not allowed, so the rose shows north only. Location itself still works.','')}).catch(function(){})}catch(x){}}else listenOri()}
// The dot, its arrow and its funnel sit in an upright (counter-rotated) group, so their angles add the map's turn. ---- Heading up: the way you face is up. The compass when there is one, else the walking direction; pins and labels stay upright.
function upHeading(){return oriOn&&heading!==null?heading:(course&&course.brg!==null?course.brg:null)}
function turnMap(){if(!hup)return;var h=upHeading();if(h===null)return;rot=XG.easeAngle(rot,XG.upRotation(h,northDeg()),0.35);applyView();draw()}
function setHup(on){hup=on;var b=$('xo-hup');if(b)b.setAttribute('aria-pressed',String(on));tell();
if(!on){rot=0;msg('hup','');applyView();draw();return}
var h=upHeading();
if(h===null)msg('hup','Heading up turns the map the way you face. It needs the compass or a few steps of walking to know that, so the map stays north up until then.','');
else{rot=XG.upRotation(h,northDeg());msg('hup','');applyView();draw()}}
function stopWatch(){if(watchId!==null&&navigator.geolocation)navigator.geolocation.clearWatch(watchId);watchId=null;me=null;course=null;trail=[];nbUpdate(false);draw();nav();var b=$('xo-gps-btn');if(b){b.setAttribute('aria-pressed','false');b.textContent='You are here'}setFollow(false)}
function start(){
var b=$('xo-gps-btn');
if(watchId!==null){stopWatch();msg('wait','');msg('far','');msg('acc','');return}
msg('perm','');framed=false;
if(!navigator.geolocation){msg('perm','This browser has no location service.','err');return}
if(window.isSecureContext===false&&location.protocol!=='file:'){msg('perm','This page was opened over plain http, and browsers only give a location to a secure page (https). Open the file from an https address, or save it to the phone and open it from there.','err');return}
enableCompass();
msg('wait','Waiting for a position fix...','');
watchId=navigator.geolocation.watchPosition(onPos,onErr,{enableHighAccuracy:true,maximumAge:1000,timeout:30000});
if(b){b.setAttribute('aria-pressed','true');b.textContent='Stop'}nav()}
function onErr(er){
if(er.code===1&&xoInside()){msg('perm','${INSIDE_TEXT} It gives the page no location. Open the page in a browser, Safari or Chrome.','err');msg('wait','');stopWatch()}
else if(er.code===1){msg('perm','Location permission was denied. Allow location for this page in the browser\\u2019s site settings, then press You are here again.'+(location.protocol==='file:'?' Some browsers never allow location for a file opened from disk: open it from an https address instead.':''),'err');msg('wait','');stopWatch()}
else if(er.code===2){msg('wait','Your device could not work out a position (no GPS or network signal). Still trying.','')}
else msg('wait','Waiting for a position fix... (open sky helps)','')}
// ---- next nearest open issue
function nextNearest(){
if(!me){msg('wait','Press You are here first: the nearest issue needs your position.','');return}
var list=G.pins.filter(function(p){return p.o}).map(function(p){return{n:p.n,d:info(p.n).d}}).sort(function(a,b){return a.d-b.d});
if(!list.length){msg('next','There is no open issue on this plan.','');return}msg('next','');
var at=-1,i;for(i=0;i<list.length;i++)if(list[i].n===sel)at=i;
var pick=list[(at+1)%list.length].n;select(pick,false);
if(!me.far){var p=pins[pick],z=size(),w=Math.abs(p.x-me.plan[0])*2.4,h=Math.abs(p.y-me.plan[1])*2.4;if(!visible(pick)||!(vp.s*z.w>=w*0.8)){vp.cx=(p.x+me.plan[0])/2;vp.cy=-(p.y+me.plan[1])/2;vp.s=Math.max(w/z.w,h/z.h,0.05);setFollow(false);applyView();draw()}}}
// ---- Nearby: flip through the issues near the anchor, the device ("Near me", with a fix) or an issue ("Near this"). The distances are worked out here from the position and kept nowhere.
function nbLv(n){return n!==null&&pins[n]?(pins[n].lv||''):''}
function nbFrom(n){
if(nb.mode==='me')return me?info(n):null;
var a=pins[nb.anchor],p=pins[n];if(!a||!p)return null;
var e=XG.vecToEnu(T,p.x-a.x,p.y-a.y);return{d:Math.hypot(e[0],e[1]),b:XG.bearing(e[0],e[1])}}
function nbUpdate(live){
if(!nb.on)return;
var m=XG.nbAnchor(nb.pref,!!me,nb.anchor!==null||sel!==null),was=nb.mode;
if(m==='this'&&nb.anchor===null)nb.anchor=sel;
nb.mode=m;
if(m!==was&&!nb.touched)nb.same=XG.nbSameDefault(m,m==='this'?nbLv(nb.anchor):'');
if(!m){nb.list=[];nb.prev=null;return}
var items=G.pins.map(function(p){var f=nbFrom(p.n);return{n:p.n,d:f?f.d:-1,p:p.p,lv:p.lv||''}});
nb.list=XG.nbList(items,{r:nb.r,same:m==='this'&&nb.same,lv:m==='this'?nbLv(nb.anchor):'',ex:m==='this'?nb.anchor:null,prev:live&&m===was?nb.prev:null,hyst:XG.NB_HYST});
nb.prev=nb.list.map(function(x){return x.n})}
function nbRender(){
var box=$('xo-nb');if(!box)return;
document.body.classList[nb.on?'add':'remove']('nbon');box.hidden=!nb.on;
var bt=$('xo-nb-btn'),pp=$('xo-pp-nb');if(bt)bt.setAttribute('aria-pressed',String(nb.on));
if(!nb.on){if(pp)pp.hidden=true;return}
var m=nb.mode,i,at=-1,f=sel!==null&&m?nbFrom(sel):null,lv=m==='this'?nbLv(nb.anchor):'',sm=$('xo-nb-same'),ch=box.querySelectorAll('.xg-chip');
box.setAttribute('data-mode',m||'');
$('xo-nb-me').setAttribute('aria-pressed',String(m==='me'));$('xo-nb-me').disabled=!me;
$('xo-nb-this').setAttribute('aria-pressed',String(m==='this'));$('xo-nb-this').textContent=m==='this'&&sel!==null&&sel!==nb.anchor&&nb.list.indexOf(sel)<0?'Re-centre here':'Near this';$('xo-nb-this').disabled=nb.anchor===null&&sel===null;
$('xo-nb-anchor').textContent=m==='me'?'Near you: the distance is from the device position.':m==='this'?'Near #'+nb.anchor+' '+pins[nb.anchor].t:'Select an issue, or press You are here, to see what is near.';
for(i=0;i<ch.length;i++)ch[i].setAttribute('aria-pressed',String(Number(ch[i].getAttribute('data-r'))===nb.r));
sm.disabled=!(m==='this'&&lv);sm.setAttribute('aria-pressed',String(!sm.disabled&&nb.same));
sm.title=m==='this'&&!lv?'This issue has no level, so there is nothing to compare':'Only the issues on the level of the anchor issue';
$('xo-nb-count').textContent=m?XG.nbCount(nb.list.length,nb.r):'';
for(i=0;i<nb.list.length;i++)if(nb.list[i].n===sel)at=i;
var pos=at>=0?(at+1)+' of '+nb.list.length:'',dir=f?(sel===nb.anchor&&m==='this'?'this issue':m==='me'?say(f):XG.nbDir(f.d,f.b)):'',turn='',rh=m==='me'&&f?funnel():null;
if(rh&&XG.inFunnel(rh.h,f.b,rh.half))turn='ahead';
$('xo-nb-sel').textContent=sel!==null?'#'+sel+' '+pins[sel].t:'No issue shown';
$('xo-nb-pos').textContent=pos;$('xo-nb-dir').textContent=dir;$('xo-nb-turn').textContent=turn;
$('xo-nb-prev').disabled=$('xo-nb-next').disabled=!nb.list.length;
var sum=$('xo-nb-opts');if(sum)sum.textContent=(m==='me'?'Near me':m==='this'?'Near #'+nb.anchor:'Nearby')+' \\u00B7 '+nb.r+' m'+(m?' \\u00B7 '+XG.nbCount(nb.list.length,nb.r):'');
var pk=$('xo-pp');if(pk)pk.classList.toggle('peek',nb.peek&&narrow.matches);
if(pp){pp.hidden=sel===null;pp.textContent='';var row=sel!==null?$('xo-r'+sel):null;
if(row&&row.cells.length>2){var ch=document.createElement('span');ch.className='xo-chip';ch.textContent=[row.cells[1].textContent,row.cells[2].textContent].filter(function(x){return x}).join(' \\u00B7 ');pp.appendChild(ch)}
pp.appendChild(document.createTextNode([pos,dir,turn].filter(function(x){return x}).join(' \\u00B7 ')))}}
function drawNb(){
if(!nb.on||!nb.mode)return;var x,y,c,g,a;
if(nb.mode==='me'){if(!me||me.far)return;x=me.plan[0];y=-me.plan[1]}else{a=pins[nb.anchor];if(!a)return;x=a.x;y=-a.y}
c=document.createElementNS(NS,'circle');c.setAttribute('id','xo-nbr');c.setAttribute('cx',x);c.setAttribute('cy',y);c.setAttribute('r',nb.r/T.sc);c.setAttribute('fill','rgba(26,115,232,.06)');c.setAttribute('stroke','#1a73e8');c.setAttribute('stroke-width','1.6');c.setAttribute('stroke-dasharray','7 5');c.setAttribute('vector-effect','non-scaling-stroke');ov.appendChild(c);
if(nb.mode==='this'){g=document.createElementNS(NS,'g');g.setAttribute('id','xo-nba');g.setAttribute('transform','translate('+x+' '+y+')');g.innerHTML='<g class="xo-u"><circle r="19" fill="none" stroke="#1a73e8" stroke-width="2.4" stroke-dasharray="4 3"/><circle r="26" fill="none" stroke="#1a73e8" stroke-width="1.4"/><path d="M-5 -34h10l-5 7z" fill="#1a73e8"/></g>';ov.appendChild(g)}
if(sel!==null&&pins[sel]&&!(nb.mode==='this'&&sel===nb.anchor)){g=document.createElementNS(NS,'g');g.setAttribute('id','xo-ring');g.setAttribute('data-n',String(sel));g.setAttribute('transform','translate('+pins[sel].x+' '+(-pins[sel].y)+')');g.innerHTML='<g class="xo-u"><circle class="xo-ring" r="23" fill="none" stroke="#e5322d" stroke-width="3.4"/></g>';ov.appendChild(g)}}
// on a phone the sheet (a peek) and the bottom bar cover the lower part of the map: the shown issue goes in the middle of the part that is still visible
function nbScroll(){if(!narrow.matches||document.body.classList.contains('xf'))return;var b=$('xo-nb'),r=map.getBoundingClientRect(),h=b?b.getBoundingClientRect().height:0;window.scrollTo(0,Math.max(0,window.pageYOffset+r.top-h-4))}
function visRect(){var r=map.getBoundingClientRect(),t=Math.max(r.top,0),b=Math.min(r.bottom,window.innerHeight),x=$('xo-nb');
if(x&&getComputedStyle(x).position==='sticky'){var q=x.getBoundingClientRect();if(q.bottom>t&&q.top<=2)t=q.bottom}
[$('xo-pp'),document.querySelector('.xg-nbflip')].forEach(function(e){if(!e||!e.offsetHeight||getComputedStyle(e).position!=='fixed')return;var k=e.getBoundingClientRect();if(k.top>t&&k.top<b)b=k.top});
return{r:r,t:t,b:Math.max(t+1,b)}}
function nbPan(n){nbScroll();var z=size(),p=pins[n],v=XG.centreOn({cx:vp.cx,cy:vp.cy,s:vp.s},p.x,p.y,z.w,z.h),u=[0,0];
if(narrow.matches){var V=visRect();u=unrot(0,(V.t+V.b)/2-(V.r.top+V.r.height/2))}
setFollow(false);vp.s=v.s;vp.cx=p.x-u[0]*vp.s;vp.cy=-p.y-u[1]*vp.s;applyView();draw()}
function nbGo(dir){
if(!nb.on)return false;
nbUpdate(true);
if(!nb.list.length){msg('nb',nb.mode?'Nothing within '+nb.r+' m. Try a bigger radius.':'Select an issue, or press You are here, to see what is near.','');nav();return true}
msg('nb','');
var at=-1,i;for(i=0;i<nb.list.length;i++)if(nb.list[i].n===sel)at=i;
var to=nb.list[XG.nbStep(nb.list.length,at,dir)].n;
hideList();select(to,false,true);nbPan(to);return true}
function nbSet(f){f();nbUpdate(false);draw();nav()}
function nbStart(){if(G.nbm===0)return;nb.on=true;nb.peek=true;var bx=$('xo-nb');if(bx)bx.classList.remove('open');nb.pref=null;nb.anchor=null;nb.touched=false;nb.mode=null;nb.same=false;nb.r=G.nb||25}
function nbOpen(){if(nb.on){nb.on=false;msg('nb','')}else nbStart();nbUpdate(false);draw();nav()}
// the anchor chosen directly (long-press or right-click on a pin, or its number): it does not have to be selected first, and it stays locked while flipping
function nbAnchorTo(n){if(!pins[n]){msg('nb','There is no issue #'+n+' on this page.','');return false}
if(!nb.on)nbStart();msg('nb','');nb.pref='this';nb.anchor=n;if(!nb.touched)nb.same=XG.nbSameDefault('this',nbLv(n));nbUpdate(false);draw();nav();return true}
function menuHide(){var m=$('xo-nb-menu');if(m)m.hidden=true}
function menuAt(n,x,y){var m=$('xo-nb-menu'),b=$('xo-nb-menu-go');if(!m||!pins[n])return;b.textContent='Work near #'+n+' '+pins[n].t;b.setAttribute('data-n',String(n));m.hidden=false;
var w=m.offsetWidth,h=m.offsetHeight;m.style.left=Math.max(4,Math.min(x,window.innerWidth-w-4))+'px';m.style.top=Math.max(4,Math.min(y,window.innerHeight-h-4))+'px';b.focus()}
function lpStart(e){lpStop();var pin=e.target.closest&&e.target.closest('.xo-pin');if(!pin||e.button)return;var n=Number(pin.getAttribute('data-n'));lp.x=e.clientX;lp.y=e.clientY;
lp.t=setTimeout(function(){lp.t=0;lp.fired=true;menuAt(n,lp.x,lp.y)},550)}
function lpStop(){if(lp.t){clearTimeout(lp.t);lp.t=0}}
function nbKeys(e){
if(!nb.on||e.defaultPrevented||e.ctrlKey||e.metaKey||e.altKey)return;
var t=e.target,g=t&&t.tagName;if(g==='INPUT'||g==='TEXTAREA'||g==='SELECT'||(t&&t.isContentEditable))return;
if(e.key==='ArrowLeft'||e.key==='['){e.preventDefault();nbGo(-1)}else if(e.key==='ArrowRight'||e.key===']'){e.preventDefault();nbGo(1)}}
function swipe(el){if(!el)return;var s=null;
el.addEventListener('pointerdown',function(e){s=nb.on&&e.pointerType&&e.pointerType!=='mouse'?{x:e.clientX,y:e.clientY,t:Date.now()}:null});
el.addEventListener('pointerup',function(e){if(!s)return;var dx=e.clientX-s.x,dy=e.clientY-s.y,t=Date.now()-s.t;s=null;if(Math.abs(dx)>=50&&Math.abs(dx)>1.6*Math.abs(dy)&&t<900)nbGo(dx<0?1:-1)});
el.addEventListener('pointercancel',function(){s=null})}
window.XO_NB={on:function(){return nb.on},step:nbGo,here:function(n){if(nbAnchorTo(n))nbPan(n)}};
// ---- calibration
function hereAtPin(){
if(!me||sel===null)return;var p=pins[sel],pt={raw:me.raw,pin:[p.x,p.y],n:sel},last=calPts[calPts.length-1];
if(last&&last.n===sel)calPts[calPts.length-1]=pt;else calPts.push(pt);if(calPts.length>2)calPts=calPts.slice(-2);
var c=null,note='';
if(calPts.length===2){c=XG.cal2(calPts[0].raw,calPts[0].pin,calPts[1].raw,calPts[1].pin);if(!c){note=' The two pins are closer than 5 m, so only the offset was fixed.';calPts=[pt]}}
cal=c||XG.cal1(pt.raw,pt.pin);save({cal:cal,pts:calPts});recal();
msg('cal',(calPts.length===2?'Two pins: position and rotation corrected.':'Position corrected with one pin; do the same at a second pin, 5 m or more away, to correct the rotation too.')+note,'ok')}
function resetCal(){cal=CAL0;calPts=[];save(null);recal();msg('cal','Calibration cleared.','')}
function recal(){if(me){me.plan=XG.calApply(cal,me.raw)}nbUpdate(true);applyView();draw();nav()}
// ---- wire up
function bind(id,f){var e=$(id);if(e)e.addEventListener('click',f)}
bind('xo-gps-btn',start);bind('xo-follow',function(){var on=$('xo-follow').getAttribute('aria-pressed')!=='true';setFollow(on);if(on&&me&&!me.far){var z=size();vp.s=Math.min(vp.s,Math.max(0.05,60/z.w));vp.cx=me.plan[0];vp.cy=-me.plan[1];applyView()}else if(on&&!me)msg('wait','Follow me starts when your position arrives. Press You are here.','')});
bind('xo-fit',function(){setFollow(false);fit()});bind('xo-next',nextNearest);bind('xo-here',hereAtPin);bind('xo-calreset',resetCal);
bind('xo-nb-opts',function(){var b=$('xo-nb'),o=!b.classList.contains('open');b.classList[o?'add':'remove']('open');$('xo-nb-opts').setAttribute('aria-expanded',String(o))});
(function(){var hs=[$('xo-pp-nb'),document.querySelector('.xo-ph')],g=null;hs.forEach(function(e){if(!e)return;
e.addEventListener('pointerdown',function(ev){g=nb.on&&narrow.matches&&!(ev.target.closest&&ev.target.closest('button'))?{x:ev.clientX,y:ev.clientY}:null});
e.addEventListener('pointerup',function(ev){if(!g)return;var dx=ev.clientX-g.x,dy=ev.clientY-g.y;g=null;
if(Math.abs(dx)<10&&Math.abs(dy)<10)nb.peek=!nb.peek;else if(dy<-30&&Math.abs(dy)>Math.abs(dx))nb.peek=false;else if(dy>30&&Math.abs(dy)>Math.abs(dx))nb.peek=true;else return;nbRender()});
e.addEventListener('pointercancel',function(){g=null})})})();
bind('xo-nb-btn',nbOpen);
bind('xo-nb-menu-go',function(){var n=Number($('xo-nb-menu-go').getAttribute('data-n'));menuHide();if(nbAnchorTo(n))nbPan(n)});
document.addEventListener('pointerdown',function(e){if(!(e.target.closest&&e.target.closest('.xg-menu')))menuHide()},true);
document.addEventListener('keydown',function(e){if(e.key==='Escape')menuHide()});
map.addEventListener('contextmenu',function(e){var u=document.elementFromPoint(e.clientX,e.clientY),pin=u&&u.closest&&u.closest('.xo-pin');if(!pin)return;e.preventDefault();lpStop();lp.fired=false;menuAt(Number(pin.getAttribute('data-n')),e.clientX,e.clientY)});
var pinIn=$('xo-nb-pin');if(pinIn){pinIn.addEventListener('keydown',function(e){e.stopPropagation()});pinIn.addEventListener('change',function(){var n=Math.floor(Number(pinIn.value));if(n>=1&&nbAnchorTo(n))nbPan(n)})}
bind('xo-nb-me',function(){if(!me)return;nbSet(function(){nb.pref='me';if(!nb.touched)nb.same=false})});
bind('xo-nb-this',function(){if(sel===null&&nb.anchor===null)return;nbSet(function(){nb.pref='this';if(sel!==null)nb.anchor=sel;if(!nb.touched)nb.same=XG.nbSameDefault('this',nbLv(nb.anchor))})});
bind('xo-nb-same',function(){nbSet(function(){nb.same=!nb.same;nb.touched=true})});
bind('xo-nb-prev',function(){nbGo(-1)});bind('xo-nb-next',function(){nbGo(1)});
Array.prototype.forEach.call(document.querySelectorAll('.xg-chip'),function(b){b.addEventListener('click',function(){nbSet(function(){nb.r=Number(b.getAttribute('data-r'))})})});
document.addEventListener('keydown',nbKeys);swipe($('xo-nb'));swipe($('xo-pp-body'));swipe($('xo-nav'));
bind('xo-compass',enableCompass);bind('xo-nr',enableCompass);bind('xo-hup',function(){setHup($('xo-hup').getAttribute('aria-pressed')!=='true')});
if(typeof ResizeObserver!=='undefined')new ResizeObserver(function(){applyView()}).observe(map);
var saved=restore();if(saved&&saved.cal&&typeof saved.cal.ox==='number'){cal=saved.cal;calPts=saved.pts||[]}
if(!navigator.geolocation)msg('perm','This browser has no location service, so You are here cannot work.','err');
else if(window.isSecureContext===false&&location.protocol!=='file:')msg('perm','This page is not on a secure (https) address, so the browser will not give it your location.','err');
fit();
if(G.hu&&G.cmp!==0)setHup(true);
if(G.np&&pins[G.np]&&G.nbm!==0){nbStart();nb.pref='this';nb.anchor=G.np;nb.same=XG.nbSameDefault('this',nbLv(G.np));nbUpdate(false);
var z0=size(),a0=pins[G.np];vp.s=Math.max(0.01,2*nb.r/T.sc/0.7/Math.min(z0.w,z0.h));vp.cx=a0.x;vp.cy=-a0.y;applyView();draw()}
nav();
// what the field runtime (src/field) may ask of this script: it never gets a position, only a distance and a bearing to an issue
window.XO={pins:G.pins,page:{id:G.id,ex:XP.page?XP.page.made:'',title:G.ti||'',marks:G.mk===1},sel:function(){return sel},select:function(n){hideList();select(n,false,true)},clear:function(){hideList();select(null,false,true)},
info:function(n){var i=me&&pins[n]?info(n):null,u=i?funnel():null;return i?{d:i.d,b:i.b,ahead:!!u&&XG.inFunnel(u.h,i.b,u.half)}:null},fix:function(){return me?{acc:me.acc,far:me.far}:null},
locating:function(){return watchId!==null},following:function(){return follow},headingUp:function(){return hup},hasCompass:function(){return G.cmp!==0},
reveal:function(n,top,bot){var p=pins[n];if(!p)return;
// a message lies over the top of the plan
var mb=$('xo-gps-msg'),mr=mb&&mb.getBoundingClientRect(),ar=map.getBoundingClientRect();if(mr&&mr.height&&mr.top<ar.bottom&&mr.bottom>ar.top)top=Math.max(top,Math.min(mr.bottom-ar.top,ar.height/2));
// on the way to it: you with the funnel and the issue, both in the free part (from further away the issue alone)
if(me&&!me.far&&watchId!==null&&info(n).d<=WAY_FIT){var y=size(),M=44,a=toScreen(me.plan[0],me.plan[1]),b=toScreen(p.x,p.y),fw=Math.max(60,y.w-2*M),fh=Math.max(60,y.h-top-bot-2*M),t0=top-y.h/2+M;
if([a,b].every(function(q){return Math.abs(q[0])<=y.w/2-M&&q[1]>=t0&&q[1]<=t0+fh}))return;
var ns=vp.s*Math.max(1,Math.abs(a[0]-b[0])/fw,Math.abs(a[1]-b[1])/fh),v=unrot(0,t0+fh/2);
setFollow(false);vp.s=ns;vp.cx=(p.x+me.plan[0])/2-v[0]*ns;vp.cy=-(p.y+me.plan[1])/2-v[1]*ns;applyView();draw();return}
var z=size(),q=toScreen(p.x,p.y),cy=q[1]+z.h/2,m=28;
if(Math.abs(q[0])>z.w/2-m||cy<top+m||cy>z.h-bot-m){var u=unrot(0,(top+(z.h-bot))/2-z.h/2);setFollow(false);vp.cx=p.x-u[0]*vp.s;vp.cy=-p.y-u[1]*vp.s;applyView();draw()}},
on:function(f){hooks.push(f)},refit:function(){applyView()}};
})();`;

/** The compass rose, in a 64 x 64 box (-32 .. 32): a dial turned to true north, and a wedge for the way the device faces (shown once a compass reads). */
function roseSvg(): string {
  const ticks = [0, 45, 90, 135, 180, 225, 270, 315].map((a) => `<path d="M0 -28V${a % 90 ? -25 : -23}" transform="rotate(${a})" stroke="#4a5667" stroke-width="${a % 90 ? 1 : 1.6}"/>`).join('');
  const letters = ([['N', 0], ['E', 90], ['S', 180], ['W', 270]] as const).map(([t, a]) => `<g transform="rotate(${a}) translate(0 -15)"><text transform="rotate(${-a})" text-anchor="middle" dy=".35em" font-size="9" font-weight="700" font-family="system-ui,sans-serif" fill="${t === 'N' ? '#c5221b' : '#27303b'}">${t}</text></g>`).join('');
  return `<svg width="64" height="64" viewBox="-32 -32 64 64" role="img" aria-label="Compass rose: north, and the way the device faces"><g id="xo-rose"><circle r="30" fill="none" stroke="#9aa3af" stroke-width="1"/>${ticks}<path d="M0 -21L4 0L-4 0z" fill="#c5221b"/><path d="M0 21L4 0L-4 0z" fill="#9aa3af"/>${letters}</g><g id="xo-face" visibility="hidden"><path d="M0 0L-9 -28A29 29 0 0 1 9 -28z" fill="rgba(26,115,232,.45)" stroke="#1a73e8" stroke-width="1"/></g><circle r="2.2" fill="#27303b"/></svg>`;
}

/** The page: header, the live map, the controls, the table. `d.geo` must be there. */
export interface LiveExt {
  /** Show the compass rose and the compass button (default true). */
  compass?: boolean;
  /** Start with the map turned the way the device faces (default false). */
  headingUp?: boolean;
  /** The Nearby mode (default true). */
  nearbyMode?: boolean;
  /** People on site can mark issues and send the marks back (default true). */
  marks?: boolean;
  /** The interactive 3D model and its viewer code (overheadGps.ts HtmlOptions.model3d). */
  model3d?: { text: string; runtime: string };
}

export function buildLiveHtml(d: OverheadData, shotsIn?: ShotsData, layout: LayoutOptions = DEFAULT_LAYOUT, nearby?: number, nearPin?: number, ext: LiveExt = {}): string {
  const wantNb = ext.nearbyMode !== false;
  const wantCmp = ext.compass !== false;
  const hasCap = d.pins.some((p) => p.caption);
  const geo = d.geo;
  if (!geo) throw new Error('The model has no location (no IfcMapConversion or IfcSite coordinates and no map location set), so the map and GPS cannot work. Set one in Settings > Map > Align manually.');
  const date = d.date.toISOString().slice(0, 10);
  const title = d.title ?? `${d.modelName}: issues, ${d.regionLabel}`;
  const bw = Math.max(1e-6, d.bounds[2] - d.bounds[0]);
  const bh = Math.max(1e-6, d.bounds[3] - d.bounds[1]);
  const upx = Math.max(bw, bh) / 800;
  let h = 2166136261;
  for (const ch of `${d.modelName}|${d.date.toISOString()}|${d.pins.length}|${geo.lat}|${geo.lon}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  // the page's own settings; the issues, the georeference and the time are in the public block (overheadPayload.ts), the colour and caption of a pin on its element
  const data = {
    id: h.toString(16),
    ti: d.title ?? d.modelName,
    // the older Your update (marks sent back as BCF) is off when the page has the updates of its own (`updates`): one way to report per page
    ...(ext.marks === false || d.updates ? {} : { mk: 1 }),
    nb: parseNearby(nearby) ?? NEARBY_DEFAULT,
    ...(nearPin !== undefined && wantNb && d.pins.some((p) => p.n === nearPin) ? { np: nearPin } : {}),
    ...(wantNb ? {} : { nbm: 0 }), ...(wantCmp ? {} : { cmp: 0 }), ...(ext.headingUp && wantCmp ? { hu: 1 } : {}), ...(hasCap ? { cap: 1 } : {}),
    bounds: d.bounds.map((v) => Math.round(v * 100) / 100),
  };
  const json = JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  const { head, rows } = tableParts(d, true);
  const meta = (k: string, v: string): string => `<span><b>${xml(k)}</b>${xml(v)}</span>`;
  const legend = d.legend.map((e) => `<span><i style="background:${e.colour}"></i>${xml(`${e.label} ${e.count}`)}</span>`).join('');
  const vb = `${d.bounds[0]} ${-d.bounds[3]} ${bw} ${bh}`;
  const live = `<svg id="xo-live" class="xo-svg" viewBox="${vb}" preserveAspectRatio="none" role="img" aria-label="${xml(`Plan of ${d.pins.length} issues`)}"><g id="xo-rot">${mapContent(d, upx, true)}<g id="xo-cl"></g><g id="xo-ov" pointer-events="none"></g></g></svg>`;
  const sb0 = niceScale(upx);
  const bar = '<button type="button" id="xo-gps-btn" aria-pressed="false" title="Ask this device for its position and show it on the plan">You are here</button><button type="button" id="xo-follow" aria-pressed="false" title="Keep the dot in the middle of the map">Follow me</button><button type="button" id="xo-compass" aria-pressed="false" title="Turn on the compass: the rose follows the way the device faces (iPhones ask permission)">Compass</button><button type="button" id="xo-hup" aria-pressed="false" title="Turn the map so that the way you face is up. Labels and pins stay upright. North up is the default.">Heading up</button><button type="button" id="xo-nb-btn" aria-pressed="false" aria-controls="xo-nb" title="Nearby: flip through the issues within a radius of you (or of an issue), nearest first. Left and right arrow keys, [ and ], or a swipe step through them.">Nearby</button><button type="button" id="xo-fit">Fit the plan</button>';
  const chips = nearbyRadii(parseNearby(nearby) ?? NEARBY_DEFAULT).map((r) => `<button type="button" class="xg-chip" data-r="${r}" aria-pressed="false" aria-label="Radius ${r} metres">${r} m</button>`).join('');
  const nbBox = `<section class="xg-nb" id="xo-nb" aria-label="Nearby issues" hidden><button type="button" class="xg-nbsum" id="xo-nb-opts" aria-expanded="false" aria-controls="xo-nb-optbox"></button><div class="xg-opts" id="xo-nb-optbox"><div class="xg-nbr" role="group" aria-label="Near"><button type="button" id="xo-nb-me" aria-pressed="false" title="Issues near the device position (needs a position: press You are here)">Near me</button><button type="button" id="xo-nb-this" aria-pressed="false" title="Issues near the issue that is shown now">Near this</button><label class="xg-nbpin" title="Anchor on an issue by its number, without selecting it first">Near #<input type="number" inputmode="numeric" min="1" step="1" id="xo-nb-pin" aria-label="Anchor on the issue with this number"></label></div><div class="xg-nba" id="xo-nb-anchor" aria-live="polite"></div><div class="xg-nbr" role="group" aria-label="Radius">${chips}</div><div class="xg-nbr"><button type="button" id="xo-nb-same" aria-pressed="false">Same level</button><div class="xg-nbc" id="xo-nb-count" aria-live="polite"></div></div></div><div class="xg-nbflip"><button type="button" id="xo-nb-prev" aria-label="Previous nearby issue" title="Previous (left arrow or [)">&lsaquo; Prev</button><div class="xg-nbi"><span id="xo-nb-sel"></span><b id="xo-nb-pos"></b><span id="xo-nb-dir"></span><span class="xg-t" id="xo-nb-turn"></span></div><button type="button" id="xo-nb-next" aria-label="Next nearby issue" title="Next (right arrow or ])">Next &rsaquo;</button></div></section>`;
  const navBox = '<div class="xg-nav" id="xo-nav"><div class="xg-sel" id="xo-nav-sel"></div><div class="xg-go" id="xo-nav-go" aria-live="polite"></div><div class="xg-turn" id="xo-nav-turn" aria-live="polite"></div><a id="xo-nav-dir" target="_blank" rel="noopener" hidden>Directions</a><button type="button" id="xo-next" title="The nearest open issue, then the next nearest each time you press it">Next nearest open issue</button><button type="button" id="xo-here" title="Stand at the selected pin, then press: the position of the plan is corrected by the difference. Do it at a second pin to correct the rotation too.">I’m at this pin</button><button type="button" id="xo-calreset">Reset calibration</button><div class="xg-cal" id="xo-cal"></div></div>';
  const privacy = 'This page loads nothing from the web and sends nothing: no map tiles, no images, no fonts, no scripts. Your position is used only in this page: it is drawn on the plan and measured against the issues, and your walking direction and the trail of your last positions are kept in memory only, gone when you close the page. A calibration (the offset you fix with I’m at this pin) is kept in this browser for this file, and Reset calibration clears it. Directions opens your maps app with the issue’s place as the destination, only when you tap it. Nearby measures from your position in the page and keeps no position anywhere.';
  const shots = hasShots(shotsIn) ? shotsIn : null;
  const th = themeOf(d.look ?? 'solid');
  const dark = th.dark ? `\n.xg-map{background:${th.bg};border-color:${th.frameStroke}}` : '';
  const mapHtml = `<div class="xg-map" id="xo-map">${live}<div class="xg-sb" id="xo-sb" style="width:${Math.ceil(sb0.px) + 56}px"></div><div class="xg-nr" id="xo-nr" title="Compass rose: tap to turn the compass on">${roseSvg()}</div><div class="xg-cl" id="xo-cl-list" hidden></div>${hasCap ? '<div id="xo-caps" aria-hidden="true"></div>' : ''}</div><div class="xg-menu" id="xo-nb-menu" role="menu" hidden><button type="button" role="menuitem" id="xo-nb-menu-go"></button></div>`;
  const lay = pageLayout(d, layout, mapHtml, shots ? shotsMarkup(shots, d) : null, false);
  const css = `${HTML_CSS}\n${lookPageCss(d.look ?? 'solid')}\n${styleFor(d.look ?? 'solid')}\n${CSS}${dark}${shots ? `\n${SHOTS_CSS}` : ''}${lay ? `\n${lay.css}` : ''}${progressPart(d.progress, 'css')}${updatesPart(d.updates, 'css')}${sincePart(d, 'css')}${dispatchCss(d)}\n${FIELD_CSS}\n${OFF_CSS}`;
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${xml(title)}</title>
<style>${css}</style></head><body><main class="xg${wantCmp ? '' : ' xg-nocmp'}${wantNb ? '' : ' xg-nonb'}">
<h1>${xml(d.title ?? `${d.modelName} · issues overhead view`)}</h1>
${OFF_HTML}
<p class="xg-meta">${meta('Region', d.regionLabel)}${meta('Filter', d.filtered ? d.filterText : 'Not applied')}${d.subsetText ? meta('Subset', d.subsetText) : ''}${meta('Date', date)}${meta('Issues', `${d.pins.length}${d.noPin ? `, ${d.noPin} without a pin not shown` : ''}`)}${meta('Location', geo.status)}${d.since ? `<span>${xml(metaText(d))}</span>` : ''}${dispatchMeta(d).map(([k, v]) => meta(k, v)).join('')}</p>
<div class="xg-legend" aria-label="Pins by ${xml(d.legendBy)}">${legend}${ringLegend(d)}${dispatchLegend(d)}</div>
<div class="xg-bar" role="toolbar" aria-label="Map controls">${bar}</div>
<ul class="xg-msg" id="xo-gps-msg" role="status" aria-live="polite"></ul>
${nbBox}
${lay ? `${lay.bar}\n${lay.body}` : mapHtml}
${navBox}
${updatesPart(d.updates, 'block')}${progressPart(d.progress, 'block')}${sincePart(d, 'controls')}<h2>${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}</h2>
<div class="tw"><table id="xo-table"><thead><tr>${head}</tr></thead><tbody>
${rows}
</tbody></table></div>${sincePart(d, 'gone')}
<p class="xg-priv">${xml(privacy)}</p>
<p class="note">Tap a pin or a row to select it; drag and pinch to move the plan; tap a bubble to zoom in to its issues. Nearby flips through the issues around you or around an issue: swipe, the arrow keys or [ and ]. ${xml(d.footNote)} Made by X-ray on ${date}.</p>
</main>${payloadScript(d, { panel: !!lay?.hasPanel, gps: true, shots })}${readerScript(true)}<script type="application/json" id="xo-geo">${json}</script><script>window.XO_GPS=1;${OFF_JS}${TABLE_SCRIPT}</script>${sincePart(d, 'script')}<script>${GPS_MATH_JS}${CAPTION_JS}${UI_JS}</script><script id="xf-runtime">${FIELD_RUNTIME_JS}</script>${ext.model3d ? `<script type="text/plain" id="xo-m3d">${ext.model3d.text}</script><script type="text/plain" id="xo-f3d">${ext.model3d.runtime}</script>` : ''}${shots ? `<script type="application/json" id="xo-shots">${shotsJson(shots)}</script><script>${SHOTS_SCRIPT}</script>` : ''}${updatesPart(d.updates, 'script')}${lay ? `${lay.data}${lay.script}` : ''}${progressPart(d.progress, 'script')}${sunTags()}</body></html>
`;
}
