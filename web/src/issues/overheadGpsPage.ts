// Overhead HTML with a live map: the plan that pans and zooms, optional map tiles under it, and, with GPS, "You are here", the distance and
// bearing to an issue, directions in the phone's maps app, and a calibration for a model whose place is a little off. One file, built as a
// string (no DOM). The script is plain JavaScript. Tested in tests/issues-overhead-gps.test.ts (strings and maths) and
// bench/smoke-overhead-gps.mjs (a browser with a mocked position).
//
// Privacy. The device position is read in the page and used in the page: it is drawn, measured, and (as a calibration offset only)
// kept in localStorage of this file's origin. No script here calls fetch, XMLHttpRequest, a beacon or a socket, and the CSP of the file
// (connect-src 'none', images only from the chosen tile host) would stop one. Map tiles, when chosen at export, are requested by tile
// number only (the site area, which the export dialog and the page say). The Directions links carry the issue's place, never yours.

import { northArrow, niceScale, mapContent, tableParts, xml, HTML_CSS, TABLE_SCRIPT, OVERHEAD_STYLE } from './overheadSvg';
import { GPS_MATH_JS, basemapProvider, contentSecurityPolicy, isOpenIssue } from './overheadGps';
import type { BasemapId } from './overheadGps';
import type { OverheadData } from './overheadModel';

export interface LiveOptions {
  gps: boolean;
  basemap: BasemapId;
}

const CSS = `
main.xg{max-width:1280px;margin:0 auto;padding:12px}
.xg h1{font-size:18px;margin:0 0 4px}
.xg-meta{margin:0 0 8px;color:#4a5667;font-size:13px}
.xg-meta b{font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:#667283;font-weight:600;margin-right:6px}
.xg-meta span{display:inline-block;margin-right:14px}
.xg-legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin:0 0 10px;font-size:12px}
.xg-legend span{display:inline-flex;gap:6px;align-items:center}
.xg-legend i{width:11px;height:11px;border-radius:50%;border:1px solid #10151c}
.xg-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 8px}
.xg-bar button,.xg-nav button{font:inherit;color:#1c2430;background:#fff;border:1px solid #aeb6c2;border-radius:6px;padding:8px 12px;min-height:40px;cursor:pointer}
.xg-bar button[aria-pressed=true]{background:#1a73e8;border-color:#1a73e8;color:#fff}
.xg-bar button:disabled,.xg-nav button:disabled{opacity:.5;cursor:default}
.xg-bar button:focus-visible,.xg-nav button:focus-visible,.xg-nav a:focus-visible{outline:2px solid #1a73e8;outline-offset:2px}
.xg-bar label{display:inline-flex;gap:6px;align-items:center}
ul.xg-msg{list-style:none;margin:0 0 8px;padding:0;font-size:13px}
ul.xg-msg li{padding:6px 10px;margin:0 0 4px;border-radius:6px;background:#fff4d6;border:1px solid #e8cf8a}
ul.xg-msg li.err{background:#ffe3e0;border-color:#e6a39d}
ul.xg-msg li.ok{background:#e4f3e6;border-color:#a6d3ab}
.xg-map{position:relative;height:min(72vh,720px);min-height:300px;background:#fff;border:1px solid #d3d8df;border-radius:6px;overflow:hidden;touch-action:none;cursor:grab;user-select:none}
.xg-map svg.xo-svg{position:absolute;inset:0;width:100%;height:100%;display:block}
.xg-map .xo-u{transform:scale(var(--u,1))}
.xg-tiles-on .xo-f{opacity:.72}
.xg-sb,.xg-nr,.xg-attr{position:absolute;pointer-events:none;color:#27303b;font:11px system-ui,sans-serif;background:rgba(255,255,255,.88);border-radius:4px}
.xg-sb{left:10px;bottom:10px;padding:4px 8px 3px}
.xg-nr{right:10px;top:10px;width:46px;height:46px;border-radius:50%}
.xg-attr{right:6px;bottom:6px;padding:2px 6px;max-width:70%}
.xg-nav{margin:8px 0 0;padding:10px 12px;background:#fff;border:1px solid #d3d8df;border-radius:6px;display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}
.xg-nav .xg-sel{font-weight:600;flex:1 1 220px;min-width:0}
.xg-nav .xg-go{font-size:20px;font-weight:700;font-variant-numeric:tabular-nums}
.xg-nav a{color:#1a56c4;font-weight:600;padding:8px 4px}
.xg-cal{flex:1 1 100%;font-size:12px;color:#4a5667}
td.xg-d{white-space:nowrap;font-variant-numeric:tabular-nums}
tbody tr.sel{background:#ffe9b3}
.xo-pin.sel circle{stroke:#e5322d;stroke-width:3.2}
.xg-priv{color:#4a5667;font-size:12px;margin:10px 0}
@media (max-width:700px){main.xg{padding:8px}.xg-map{height:62vh}.xg-attr{left:10px;right:auto;bottom:44px;max-width:85%}.xg-bar button,.xg-nav button{flex:1 1 auto}}
@media print{.xg-bar,.xg-nav,ul.xg-msg{display:none}.xg-map{height:520px}}`;

/** The script of the live page: the map, the tiles, "You are here", the navigation and the calibration. */
const UI_JS = `(function(){
'use strict';
var NS='http://www.w3.org/2000/svg',G=JSON.parse(document.getElementById('xo-geo').textContent),T=G.T,CAL0=XG.CAL0;
function $(id){return document.getElementById(id)}
var map=$('xo-map'),svg=$('xo-live'),ov=$('xo-ov'),tilesG=$('xo-tiles');
var pins={};G.pins.forEach(function(p){pins[p.n]=p});
var framed=false,vp={cx:0,cy:0,s:1},cal=CAL0,calPts=[],sel=null,me=null,follow=false,heading=null,watchId=null,oriOn=false;
var KEY='xo-cal:'+G.id;
function save(v){try{if(v===null)localStorage.removeItem(KEY);else localStorage.setItem(KEY,JSON.stringify(v))}catch(e){}}
function restore(){try{var s=localStorage.getItem(KEY);return s?JSON.parse(s):null}catch(e){return null}}
// ---- messages
var msgs={};
function msg(k,text,cls){if(text)msgs[k]={t:text,c:cls||''};else delete msgs[k];var b=$('xo-gps-msg');if(!b)return;b.textContent='';for(var key in msgs){var li=document.createElement('li');li.textContent=msgs[key].t;if(msgs[key].c)li.className=msgs[key].c;li.setAttribute('data-k',key);b.appendChild(li)}}
// ---- view
function size(){var r=map.getBoundingClientRect();return{w:Math.max(1,r.width),h:Math.max(1,r.height)}}
function toPlan(cx,cy){var r=map.getBoundingClientRect();return{x:vp.cx+(cx-r.left-r.width/2)*vp.s,y:-(vp.cy+(cy-r.top-r.height/2)*vp.s)}}
function scaleBar(){var t=vp.s*120,p=Math.pow(10,Math.floor(Math.log(t)/Math.LN10)),best=p,i,c=[1,2,5,10];for(i=0;i<4;i++)if(Math.abs(c[i]*p-t)<Math.abs(best-t))best=c[i]*p;
var px=best/vp.s,tx=best>=1000?(best/1000)+' km':best>=1?best+' m':Math.round(best*100)+' cm';
$('xo-sb').innerHTML='<svg width="'+(Math.ceil(px)+56)+'" height="22" style="display:block"><path d="M1 8v7h'+px.toFixed(1)+'v-7M'+(px/2).toFixed(1)+' 11v4" fill="none" stroke="#27303b" stroke-width="1.4"/><text x="1" y="7" font-size="10" fill="#27303b">0</text><text x="'+(px+4).toFixed(1)+'" y="14" font-size="10" fill="#27303b">'+tx+'</text></svg>'}
function northDeg(){return G.north+cal.rot*180/Math.PI}
function drawNorth(){var a=$('xo-nr-g');if(a)a.setAttribute('transform','rotate('+(-northDeg())+')')}
function applyView(){var z=size();svg.setAttribute('viewBox',(vp.cx-vp.s*z.w/2)+' '+(vp.cy-vp.s*z.h/2)+' '+(vp.s*z.w)+' '+(vp.s*z.h));svg.style.setProperty('--u',String(vp.s));scaleBar();schedTiles()}
function fit(){var z=size(),b=G.bounds;vp.s=Math.max((b[2]-b[0])/z.w,(b[3]-b[1])/z.h)*1.04;vp.cx=(b[0]+b[2])/2;vp.cy=-(b[1]+b[3])/2;applyView()}
// the first fix after You are here frames the plan and the dot together (nearby positions only)
function fitWith(p,acc){var z=size(),b=G.bounds,r=Math.min(Math.max(acc||0,3),60),x0=Math.min(b[0],p[0]-r),x1=Math.max(b[2],p[0]+r),y0=Math.min(b[1],p[1]-r),y1=Math.max(b[3],p[1]+r);vp.s=Math.max((x1-x0)/z.w,(y1-y0)/z.h)*1.1;vp.cx=(x0+x1)/2;vp.cy=-(y0+y1)/2;applyView()}
function visible(n){var z=size(),m=20*vp.s,p=pins[n];return Math.abs(p.x-vp.cx)<vp.s*z.w/2-m&&Math.abs(-p.y-vp.cy)<vp.s*z.h/2-m}
function setFollow(on){follow=on;var b=$('xo-follow');if(b)b.setAttribute('aria-pressed',String(on))}
// ---- pointer: pan, pinch, wheel, tap a pin
var ptrs={},nPtr=0,drag=null,pinch=null;
map.addEventListener('pointerdown',function(e){try{map.setPointerCapture(e.pointerId)}catch(x){}
if(!ptrs[e.pointerId])nPtr++;ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
if(nPtr===2){var k=Object.keys(ptrs),a=ptrs[k[0]],b=ptrs[k[1]];pinch={d:Math.hypot(a.x-b.x,a.y-b.y),s:vp.s};drag=null;return}
if(nPtr>2)return;drag={sx:e.clientX,sy:e.clientY,cx:vp.cx,cy:vp.cy,moved:false,target:e.target}});
map.addEventListener('pointermove',function(e){if(!ptrs[e.pointerId])return;ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
if(pinch&&nPtr>=2){var k=Object.keys(ptrs),a=ptrs[k[0]],b=ptrs[k[1]],d=Math.hypot(a.x-b.x,a.y-b.y),mx=(a.x+b.x)/2,my=(a.y+b.y)/2,p0=toPlan(mx,my);
vp.s=Math.min(1e5,Math.max(1e-3,pinch.s*(pinch.d/Math.max(d,1))));var p1=toPlan(mx,my);vp.cx+=p0.x-p1.x;vp.cy-=p0.y-p1.y;applyView();return}
if(!drag)return;var dx=e.clientX-drag.sx,dy=e.clientY-drag.sy;if(!drag.moved&&Math.hypot(dx,dy)<5)return;drag.moved=true;setFollow(false);vp.cx=drag.cx-dx*vp.s;vp.cy=drag.cy-dy*vp.s;applyView()});
function end(e){if(ptrs[e.pointerId]){delete ptrs[e.pointerId];nPtr--}if(nPtr<2)pinch=null;var d=drag;if(!d||nPtr)return;drag=null;
if(!d.moved){var pin=d.target&&d.target.closest?d.target.closest('.xo-pin'):null;select(pin?(sel===Number(pin.getAttribute('data-n'))?null:Number(pin.getAttribute('data-n'))):null,true)}}
map.addEventListener('pointerup',end);map.addEventListener('pointercancel',end);
map.addEventListener('wheel',function(e){e.preventDefault();var p0=toPlan(e.clientX,e.clientY);vp.s=Math.min(1e5,Math.max(1e-3,vp.s*Math.exp(e.deltaY*0.0015)));var p1=toPlan(e.clientX,e.clientY);vp.cx+=p0.x-p1.x;vp.cy-=p0.y-p1.y;applyView()},{passive:false});
map.addEventListener('dblclick',function(){fit()});
// ---- selection
function row(n){return $('xo-r'+n)}
function select(n,fromMap){
sel=n;var i,ps=document.querySelectorAll('.xo-pin'),rs=document.querySelectorAll('#xo-table tbody tr');
for(i=0;i<ps.length;i++)ps[i].classList[Number(ps[i].getAttribute('data-n'))===n?'add':'remove']('sel');
for(i=0;i<rs.length;i++)rs[i].classList[Number(rs[i].getAttribute('data-n'))===n?'add':'remove']('sel');
if(n!==null){if(!visible(n)){setFollow(false);vp.cx=pins[n].x;vp.cy=-pins[n].y;applyView()}if(!fromMap&&map.scrollIntoView)map.scrollIntoView({block:'nearest',behavior:'smooth'});}
draw();nav()}
var tb=document.querySelector('#xo-table tbody');
tb.addEventListener('click',function(e){if(e.target.closest('a'))return;var r=e.target.closest('tr');if(!r)return;var n=Number(r.getAttribute('data-n'));select(sel===n?null:n,false)});
// ---- where a pin really is (after calibration), directions
function pinLL(n){var p=calInvertPt([pins[n].x,pins[n].y]);return XG.planToLL(T,p[0],p[1])}
function calInvertPt(p){return XG.calInvert(cal,p)}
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
function say(i){return XG.fmtDist(i.d)+', '+XG.compass(i.b)}
function nav(){
links();var s=$('xo-nav-sel'),g=$('xo-nav-go'),nx=$('xo-next'),at=$('xo-here'),cr=$('xo-calreset');
if(s){s.textContent=sel===null?'Select a pin or a row for the distance and direction.':'#'+sel+' '+pins[sel].t}
if(g){var i=sel!==null&&me?info(sel):null;g.textContent=i?say(i)+' ('+Math.round(i.b)+'\\u00B0)':(sel!==null&&G.gps?(watchId===null?'Press You are here':'Waiting for your position...'):'')}
if(nx)nx.disabled=!me;if(at)at.disabled=!(me&&sel!==null&&!me.far);if(cr)cr.disabled=calPts.length===0;
var cc=$('xo-cal');if(cc)cc.textContent=calText();
var ds=document.querySelectorAll('td.xg-d'),k,r,n,v;for(k=0;k<ds.length;k++){r=ds[k].parentNode;n=Number(r.getAttribute('data-n'));v=me?info(n):null;ds[k].textContent=v?say(v):'';ds[k].setAttribute('data-v',v?String(v.d):'1000000000')}}
function calText(){if(!calPts.length)return G.gps?'Calibration: none. Stand at a pin, select it and press I\\u2019m at this pin if the dot is not where you are.':'';
var q=XG.vecToEnu(T,cal.ox,cal.oy),e=q[0],n=q[1],t='Calibrated with '+calPts.length+' pin'+(calPts.length>1?'s':'')+': shifted '+Math.abs(e).toFixed(1)+' m '+(e>=0?'east':'west')+' and '+Math.abs(n).toFixed(1)+' m '+(n>=0?'north':'south');
if(cal.rot)t+=', turned '+(cal.rot*180/Math.PI).toFixed(1)+'\\u00B0';return t+'. For this session in this browser only.'}
function setMe(lat,lon,acc){
var raw=XG.llToPlan(T,lat,lon),plan=XG.calApply(cal,raw),b=G.bounds,cx=Math.max(b[0],Math.min(b[2],plan[0])),cy=Math.max(b[1],Math.min(b[3],plan[1])),e=XG.vecToEnu(T,plan[0]-cx,plan[1]-cy),off=Math.hypot(e[0],e[1]);
var far=off>500;
me={lat:lat,lon:lon,acc:acc,raw:raw,plan:plan,far:far};
if(far){var c=XG.planToLL(T,(b[0]+b[2])/2,(b[1]+b[3])/2);msg('far','You are '+XG.fmtDist(XG.haversine(lat,lon,c[0],c[1]))+' from the site, far outside the plan. The dot is not drawn; the distance and direction to an issue and Directions still work.');setFollow(false)}else msg('far','');
msg('acc',acc>25?'The position is only good to about '+Math.round(acc)+' m (worse than 25 m), so the dot can be well off. Wait for a better fix or move into the open.':'');
msg('wait','');draw();nav();if(follow&&!far){vp.cx=plan[0];vp.cy=-plan[1];applyView()}else if(!framed&&!far){framed=true;fitWith(plan,acc)}}
function draw(){
ov.textContent='';if(!me||me.far)return;var x=me.plan[0],y=-me.plan[1],c;
c=document.createElementNS(NS,'circle');c.setAttribute('cx',x);c.setAttribute('cy',y);c.setAttribute('r',Math.max(me.acc,1)/T.sc);c.setAttribute('fill','rgba(26,115,232,.16)');c.setAttribute('stroke','#1a73e8');c.setAttribute('stroke-width','1');c.setAttribute('vector-effect','non-scaling-stroke');c.setAttribute('id','xo-acc');ov.appendChild(c);
if(sel!==null){var p=pins[sel],dx=p.x-me.plan[0],dy=-(p.y-me.plan[1]),len=Math.hypot(dx,dy);
if(len>1e-6){var l=document.createElementNS(NS,'line');l.setAttribute('x1',x);l.setAttribute('y1',y);l.setAttribute('x2',p.x);l.setAttribute('y2',-p.y);l.setAttribute('stroke','#e5322d');l.setAttribute('stroke-width','3');l.setAttribute('stroke-dasharray','9 5');l.setAttribute('vector-effect','non-scaling-stroke');l.setAttribute('id','xo-arrow');ov.appendChild(l);
var back=Math.min(16*vp.s,len*0.45),hx=p.x-dx/len*back,hy=-p.y-dy/len*back,g=document.createElementNS(NS,'g');g.setAttribute('transform','translate('+hx+' '+hy+')');
g.innerHTML='<g class="xo-u"><g transform="rotate('+(Math.atan2(dy,dx)*180/Math.PI)+')"><path d="M11 0L-6 -8L-6 8z" fill="#e5322d" stroke="#fff" stroke-width="1.2"/></g></g>';ov.appendChild(g)}}
var d=document.createElementNS(NS,'g');d.setAttribute('transform','translate('+x+' '+y+')');
var h=heading!==null?heading:null,cone=h!==null?'<path d="M0 0L-17 -34A38 38 0 0 1 17 -34z" fill="rgba(26,115,232,.35)" transform="rotate('+(h-northDeg())+')"/>':'';
d.innerHTML='<g class="xo-u">'+cone+'<circle id="xo-dot" r="8" fill="#1a73e8" stroke="#fff" stroke-width="3"/></g>';
d.setAttribute('id','xo-me');d.setAttribute('data-x',x);d.setAttribute('data-y',y);d.setAttribute('data-acc',me.acc);ov.appendChild(d)}
function onPos(p){var c=p.coords;if(c.heading!==null&&c.heading!==undefined&&!isNaN(c.heading)&&c.speed>1&&!oriOn)heading=c.heading;setMe(c.latitude,c.longitude,c.accuracy)}
function onErr(er){
if(er.code===1){msg('perm','Location permission was denied. Allow location for this page in the browser\\u2019s site settings, then press You are here again.'+(location.protocol==='file:'?' Some browsers never allow location for a file opened from disk: open it from an https address instead.':''),'err');msg('wait','');stopWatch(true)}
else if(er.code===2){msg('wait','Your device could not work out a position (no GPS or network signal). Still trying.','')}
else msg('wait','Waiting for a position fix... (open sky helps)','')}
function onOri(e){var h=null;if(typeof e.webkitCompassHeading==='number')h=e.webkitCompassHeading;else if(e.absolute===true&&typeof e.alpha==='number')h=(360-e.alpha)%360;if(h===null||isNaN(h))return;heading=h;oriOn=true;if(me)draw()}
function listenOri(){window.addEventListener('deviceorientationabsolute',onOri,true);window.addEventListener('deviceorientation',onOri,true)}
function stopWatch(keepBtn){if(watchId!==null&&navigator.geolocation)navigator.geolocation.clearWatch(watchId);watchId=null;window.removeEventListener('deviceorientationabsolute',onOri,true);window.removeEventListener('deviceorientation',onOri,true);oriOn=false;heading=null;me=null;draw();nav();var b=$('xo-gps-btn');if(b){b.setAttribute('aria-pressed','false');b.textContent='You are here'}setFollow(false)}
function start(){
var b=$('xo-gps-btn');
if(watchId!==null){stopWatch();msg('wait','');msg('far','');msg('acc','');return}
msg('perm','');framed=false;
if(!navigator.geolocation){msg('perm','This browser has no location service.','err');return}
if(window.isSecureContext===false&&location.protocol!=='file:'){msg('perm','This page was opened over plain http, and browsers only give a location to a secure page (https). Open the file from an https address, or save it to the phone and open it from there.','err');return}
var DOE=window.DeviceOrientationEvent;
if(DOE&&typeof DOE.requestPermission==='function'){try{DOE.requestPermission().then(function(r){if(r==='granted')listenOri();else if(navigator.maxTouchPoints>0)msg('compass','The compass was not allowed, so the dot has no direction cone. Location itself still works.','')}).catch(function(){})}catch(x){}}else listenOri();
msg('wait','Waiting for a position fix...','');
watchId=navigator.geolocation.watchPosition(onPos,onErr,{enableHighAccuracy:true,maximumAge:1000,timeout:30000});
if(b){b.setAttribute('aria-pressed','true');b.textContent='Stop'}nav()}
// ---- next nearest open issue
function nextNearest(){
if(!me){msg('wait','Press You are here first: the nearest issue needs your position.','');return}
var list=G.pins.filter(function(p){return p.o}).map(function(p){return{n:p.n,d:info(p.n).d}}).sort(function(a,b){return a.d-b.d});
if(!list.length){msg('next','There is no open issue on this plan.','');return}msg('next','');
var at=-1,i;for(i=0;i<list.length;i++)if(list[i].n===sel)at=i;
var pick=list[(at+1)%list.length].n;select(pick,false);
if(!me.far){var p=pins[pick],z=size(),w=Math.abs(p.x-me.plan[0])*2.4,h=Math.abs(p.y-me.plan[1])*2.4;if(!visible(pick)||!(vp.s*z.w>=w*0.8)){vp.cx=(p.x+me.plan[0])/2;vp.cy=-(p.y+me.plan[1])/2;vp.s=Math.max(w/z.w,h/z.h,0.05);setFollow(false);applyView();draw()}}}
// ---- calibration
function hereAtPin(){
if(!me||sel===null)return;var p=pins[sel],pt={raw:me.raw,pin:[p.x,p.y],n:sel},last=calPts[calPts.length-1];
if(last&&last.n===sel)calPts[calPts.length-1]=pt;else calPts.push(pt);if(calPts.length>2)calPts=calPts.slice(-2);
var c=null,note='';
if(calPts.length===2){c=XG.cal2(calPts[0].raw,calPts[0].pin,calPts[1].raw,calPts[1].pin);if(!c){note=' The two pins are closer than 5 m, so only the offset was fixed.';calPts=[pt]}}
cal=c||XG.cal1(pt.raw,pt.pin);save({cal:cal,pts:calPts});recal();
msg('cal',(calPts.length===2?'Two pins: position and rotation corrected.':'Position corrected with one pin; do the same at a second pin, 5 m or more away, to correct the rotation too.')+note,'ok')}
function resetCal(){cal=CAL0;calPts=[];save(null);recal();msg('cal','Calibration cleared.','')}
function recal(){if(me){me.plan=XG.calApply(cal,me.raw)}drawNorth();placeTiles();draw();nav()}
// ---- map tiles
var tiles={},tileTimer=null,tileOk=0,tileBad=0,TL=G.tiles;
function tileOn(){var c=$('xo-tiles-on');return !!TL&&(!c||c.checked)}
function schedTiles(){if(!TL)return;if(tileTimer)clearTimeout(tileTimer);tileTimer=setTimeout(updateTiles,120)}
function matrixOf(k){var m=XG.tileMatrix(T,cal,k.z,k.x,k.y);return 'matrix('+m.join(' ')+')'}
function placeTiles(){for(var key in tiles)tiles[key].setAttribute('transform',matrixOf(tiles[key]._k))}
function tileSrc(z,x,y){return TL.tpl.replace(/\\{z\\}/g,z).replace(/\\{x\\}/g,x).replace(/\\{y\\}/g,y)}
function updateTiles(){
tileTimer=null;var on=tileOn();map.classList[on?'add':'remove']('xg-tiles-on');var at=$('xo-attr');if(at)at.hidden=!on;
if(!on){tilesG.textContent='';tiles={};msg('tiles','');return}
var z=size(),r=[vp.cx-vp.s*z.w/2,-(vp.cy+vp.s*z.h/2),vp.cx+vp.s*z.w/2,-(vp.cy-vp.s*z.h/2)],want=XG.tilesFor(T,cal,r,vp.s,TL.minZ,TL.maxZ,48),keep={},i,k,key,im;
for(i=0;i<want.list.length;i++){k={z:want.z,x:want.list[i][0],y:want.list[i][1]};key=k.z+'/'+k.x+'/'+k.y;keep[key]=1;if(tiles[key])continue;
im=document.createElementNS(NS,'image');im._k=k;im.setAttribute('width','256');im.setAttribute('height','256');im.setAttribute('preserveAspectRatio','none');im.setAttribute('transform',matrixOf(k));im.setAttribute('opacity','1');
im.addEventListener('load',function(){tileOk++;msg('tiles','')});
im.addEventListener('error',function(){tileBad++;if(!tileOk)msg('tiles','Map tiles could not be loaded (offline, or the provider refused). The plan is shown without them.','')});
im.setAttribute('href',tileSrc(k.z,k.x,k.y));tilesG.appendChild(im);tiles[key]=im}
var n=0;for(key in tiles)n++;if(n>160)for(key in tiles)if(!keep[key]){tilesG.removeChild(tiles[key]);delete tiles[key]}}
// ---- wire up
function bind(id,f){var e=$(id);if(e)e.addEventListener('click',f)}
bind('xo-gps-btn',start);bind('xo-follow',function(){var on=$('xo-follow').getAttribute('aria-pressed')!=='true';setFollow(on);if(on&&me&&!me.far){var z=size();vp.s=Math.min(vp.s,Math.max(0.05,60/z.w));vp.cx=me.plan[0];vp.cy=-me.plan[1];applyView()}else if(on&&!me)msg('wait','Follow me starts when your position arrives. Press You are here.','')});
bind('xo-fit',function(){setFollow(false);fit()});bind('xo-next',nextNearest);bind('xo-here',hereAtPin);bind('xo-calreset',resetCal);
var tg=$('xo-tiles-on');if(tg)tg.addEventListener('change',updateTiles);
if(typeof ResizeObserver!=='undefined')new ResizeObserver(function(){applyView()}).observe(map);
var saved=restore();if(saved&&saved.cal&&typeof saved.cal.ox==='number'){cal=saved.cal;calPts=saved.pts||[]}
if(G.gps){if(!navigator.geolocation)msg('perm','This browser has no location service, so You are here cannot work.','err');
else if(window.isSecureContext===false&&location.protocol!=='file:')msg('perm','This page is not on a secure (https) address, so the browser will not give it your location.','err')}
drawNorth();fit();nav();
})();`;

/** The page: header, the live map, the controls, the table. `d.geo` must be there. */
export function buildLiveHtml(d: OverheadData, o: LiveOptions): string {
  const geo = d.geo;
  if (!geo) throw new Error('The model has no location (no IfcMapConversion or IfcSite coordinates and no map location set), so the map and GPS cannot work. Set one in Settings > Map > Align manually.');
  const prov = basemapProvider(o.basemap);
  const date = d.date.toISOString().slice(0, 10);
  const title = `${d.modelName}: issues, ${d.regionLabel}`;
  const bw = Math.max(1e-6, d.bounds[2] - d.bounds[0]);
  const bh = Math.max(1e-6, d.bounds[3] - d.bounds[1]);
  const upx = Math.max(bw, bh) / 800;
  let h = 2166136261;
  for (const ch of `${d.modelName}|${d.date.toISOString()}|${d.pins.length}|${geo.lat}|${geo.lon}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0;
  const data = {
    id: h.toString(16),
    gps: o.gps,
    T: { lat: geo.lat, lon: geo.lon, rot: geo.rotation, sc: geo.scale, sx: geo.shift[0], sy: geo.shift[1] },
    source: geo.source,
    bounds: d.bounds.map((v) => Math.round(v * 100) / 100),
    north: d.northDeg,
    pins: d.pins.map((p) => ({ n: p.n, x: Math.round(p.x * 1000) / 1000, y: Math.round(p.y * 1000) / 1000, lat: p.lat, lon: p.lon, o: isOpenIssue(p.status) ? 1 : 0, t: p.title })),
    tiles: prov ? { tpl: prov.template, attr: prov.attribution, label: prov.label, minZ: prov.minZoom, maxZ: prov.maxZoom } : null,
  };
  const json = JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
  const { head, rows } = tableParts(d, true);
  const meta = (k: string, v: string): string => `<span><b>${xml(k)}</b>${xml(v)}</span>`;
  const legend = d.legend.map((e) => `<span><i style="background:${e.colour}"></i>${xml(`${e.label} ${e.count}`)}</span>`).join('');
  const vb = `${d.bounds[0]} ${-d.bounds[3]} ${bw} ${bh}`;
  const live = `<svg id="xo-live" class="xo-svg" viewBox="${vb}" preserveAspectRatio="none" role="img" aria-label="${xml(`Plan of ${d.pins.length} issues`)}"><g id="xo-tiles" transform="scale(1 -1)"></g>${mapContent(d, upx, true)}<g id="xo-ov" pointer-events="none"></g></svg>`;
  const sb0 = niceScale(upx);
  const gpsBar = o.gps
    ? `<button type="button" id="xo-gps-btn" aria-pressed="false" title="Ask this device for its position and show it on the plan">You are here</button><button type="button" id="xo-follow" aria-pressed="false" title="Keep the dot in the middle of the map">Follow me</button>`
    : '';
  const tileBar = prov ? `<label title="Map tiles come from ${xml(prov.host)}"><input type="checkbox" id="xo-tiles-on" checked> Map tiles (${xml(prov.label)})</label>` : '';
  const navBox = o.gps
    ? `<div class="xg-nav" id="xo-nav"><div class="xg-sel" id="xo-nav-sel"></div><div class="xg-go" id="xo-nav-go" aria-live="polite"></div><a id="xo-nav-dir" target="_blank" rel="noopener" hidden>Directions</a><button type="button" id="xo-next" title="The nearest open issue, then the next nearest each time you press it">Next nearest open issue</button><button type="button" id="xo-here" title="Stand at the selected pin, then press: the position of the plan is corrected by the difference. Do it at a second pin to correct the rotation too.">I’m at this pin</button><button type="button" id="xo-calreset">Reset calibration</button><div class="xg-cal" id="xo-cal"></div></div>`
    : '';
  const privacy = [
    o.gps ? 'Your position is used only in this page: it is drawn on the plan and measured against the issues, nothing is sent, stored or tracked. A calibration (the offset you fix with I’m at this pin) is kept in this browser for this file, and Reset calibration clears it.' : '',
    prov ? `Map tiles are fetched from ${prov.host} when this page is open, which tells that provider the area of the site; the tile requests contain the tile numbers only. Offline, the plan shows without tiles.` : 'This page loads nothing from the web.',
    o.gps ? 'Directions opens your maps app with the issue’s place as the destination.' : '',
  ].filter(Boolean).join(' ');
  const css = `${HTML_CSS}\n${OVERHEAD_STYLE}\n${CSS}`;
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy(o.basemap)}"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${xml(title)}</title>
<style>${css}</style></head><body><main class="xg">
<h1>${xml(`${d.modelName} · issues overhead view`)}</h1>
<p class="xg-meta">${meta('Region', d.regionLabel)}${meta('Filter', d.filtered ? d.filterText : 'Not applied')}${meta('Date', date)}${meta('Issues', `${d.pins.length}${d.noPin ? `, ${d.noPin} without a pin not shown` : ''}`)}${meta('Location', geo.status)}</p>
<div class="xg-legend" aria-label="Pins by ${xml(d.legendBy)}">${legend}</div>
<div class="xg-bar" role="toolbar" aria-label="Map controls">${gpsBar}<button type="button" id="xo-fit">Fit the plan</button>${tileBar}</div>
<ul class="xg-msg" id="xo-gps-msg" role="status" aria-live="polite"></ul>
<div class="xg-map" id="xo-map">${live}<div class="xg-sb" id="xo-sb" style="width:${Math.ceil(sb0.px) + 56}px"></div><div class="xg-nr"><svg width="46" height="46" viewBox="-23 -28 46 46"><g id="xo-nr-g">${northArrow(0).replace(/^<g transform="[^"]*">/, '').replace(/<\/g>$/, '')}</g></svg></div>${prov ? `<div class="xg-attr" id="xo-attr">${xml(`Map tiles: ${prov.attribution}`)}</div>` : ''}</div>
${navBox}
<h2>${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}</h2>
<div class="tw"><table id="xo-table"><thead><tr>${head}</tr></thead><tbody>
${rows}
</tbody></table></div>
<p class="xg-priv">${xml(privacy)}</p>
<p class="note">Tap a pin or a row to select it; drag and pinch to move the plan. ${xml(d.footNote)} Made by X-ray on ${date}.</p>
</main><script type="application/json" id="xo-geo">${json}</script><script>window.XO_GPS=1;${TABLE_SCRIPT}</script><script>${GPS_MATH_JS}${UI_JS}</script></body></html>
`;
}
