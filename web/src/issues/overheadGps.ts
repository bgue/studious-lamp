// Overhead HTML, the GPS part, pure strings (no DOM): the transform that goes into the page, the plain-JS maths that the page runs, the
// Content-Security-Policy, and the options of the export. The page itself is in overheadGpsPage.ts. Tested in tests/issues-overhead-gps.test.ts.
//
// The page has to work from one file with no library, so the maths it needs (plan metres <-> latitude and longitude, distance and
// bearing, the calibration, the course from successive fixes, the direction funnel, the pin clusters) is written once here as plain JavaScript in `GPS_MATH_JS`. The same text is evaluated by the
// tests against the TypeScript maths of src/map/geo.ts, so the two cannot drift.
//
// Frames. A pin is at (x, y) in the IFC frame (the plan). The Georef of the viewer says which latitude and longitude the viewer origin
// has, and the viewer origin is the IFC point (sx, sy) = the model's originShift. East, north in ground metres:
//   (e, n) = scale * R(-rotation) * (x - sx, y - sy)          rotation: bearing of the model's +Y from true north, clockwise
// and latitude and longitude are linear in (e, n) about the origin (the same local frame as the map layer: src/map/geo.ts enuOf).

import { latLonOfEnu, viewerToEnu } from '../map/geo';
import type { Georef, GeoSource } from '../map/geo';

/** What the page needs to place a plan point on the Earth. */
export interface OverheadGeo {
  lat: number;
  lon: number;
  /** Degrees, clockwise: the bearing of the plan's +Y from true north. */
  rotation: number;
  scale: number;
  /** The IFC point (metres) that is the origin of lat, lon. */
  shift: [number, number];
  source: GeoSource;
  /** "From IfcSite", "Manual"...: the line the viewer shows. */
  status: string;
}

export function geoOf(g: Georef, shift: readonly number[], status: string): OverheadGeo {
  return { lat: g.lat, lon: g.lon, rotation: g.rotation, scale: g.scale, shift: [shift[0] ?? 0, shift[1] ?? 0], source: g.source, status };
}

/** Latitude and longitude (degrees) of the plan point (x, y), IFC metres. The TypeScript twin of `XG.planToLL`. */
export function planToLatLon(geo: OverheadGeo, x: number, y: number): [number, number] {
  const [e, n] = viewerToEnu(geo, x - geo.shift[0], -(y - geo.shift[1]));
  return latLonOfEnu(e, n, geo.lat, geo.lon);
}

import type { ShotsData } from './overheadShotsPage';

export interface HtmlOptions {
  /** 3D pictures of the region and/or of each issue (rendered in the viewer): the plan and the picture side by side. */
  shots?: ShotsData;
  /** The live map page: "You are here", compass, walking direction, distance, direction funnel, Directions, calibration. Needs the model to have a location. */
  gps?: boolean;
  /** With gps: the radius (metres, 5 to 500) the Nearby mode of the page starts with (default 25). */
  nearby?: number;
  /** With gps: the number of the issue the page starts in Nearby on (anchored on it). Ignored when the page has no pin with that number. */
  nearPin?: number;
  /** With gps: people on site can mark issues, add a note or a photo and send them back (default true). */
  marks?: boolean;
  /** With gps: show the compass rose and button (default true). */
  compass?: boolean;
  /** With gps: start with the map turned the way the device faces (default false). */
  headingUp?: boolean;
  /** With gps: the Nearby mode (default true). */
  nearbyMode?: boolean;
  /** With gps: the interactive 3D model: the packed model (gzip, base64) and the viewer code that opens it (gzip, base64). Both are plain text blocks that nothing reads until "Open 3D" is tapped. */
  model3d?: { text: string; runtime: string };
  /** The starting layout of the page: which of the 2D plan and the 3D picture show, and the properties panel (default both, closed). The panel needs `details` in the data. */
  layout?: import('./overheadDetail').LayoutOptions;
}

/**
 * The policy of every HTML export: nothing is loaded and nothing is sent. The page has no external script, style, font, image or tile, and
 * the policy would stop one. Scripts and styles are the inline ones of the file.
 */
export function contentSecurityPolicy(): string {
  return "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; font-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'";
}

const CLOSED_RE = /^(resolved|closed|done|solved|completed|rejected|cancel+ed|fixed|verified)$/i;
export const isOpenIssue = (status: string): boolean => !CLOSED_RE.test(status.trim());

/** Eight-point compass name of a bearing in degrees. */
export const COMPASS8 = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'] as const;

/**
 * The maths of the page, plain JavaScript (ES5). `T` is {lat, lon, rot, sc, sx, sy}. Plan points are [x, y] in IFC metres.
 * Calibration `c` is {ox, oy, rot, px, py}: a plan point p becomes R(rot)(p - pivot) + pivot + offset.
 */
export const GPS_MATH_JS = `var XG=(function(){
var D2R=Math.PI/180,R2D=180/Math.PI,A=6378137,E2=0.0066943799901413165;
function radii(lat){var la=lat*D2R,w=1-E2*Math.sin(la)*Math.sin(la);return{e:A*Math.cos(la)/Math.sqrt(w),n:A*(1-E2)/Math.pow(w,1.5)}}
function vecToEnu(T,vx,vy){var p=-T.rot*D2R,c=Math.cos(p),s=Math.sin(p);return[T.sc*(vx*c-vy*s),T.sc*(vx*s+vy*c)]}
function enuToVec(T,e,n){var p=T.rot*D2R,c=Math.cos(p),s=Math.sin(p);return[(e*c-n*s)/T.sc,(e*s+n*c)/T.sc]}
function enuToLL(T,e,n){var r=radii(T.lat);return[T.lat+n/Math.max(1,r.n)*R2D,T.lon+e/Math.max(1,r.e)*R2D]}
function llToEnu(T,lat,lon){var r=radii(T.lat);return[(lon-T.lon)*D2R*r.e,(lat-T.lat)*D2R*r.n]}
function planToLL(T,x,y){var q=vecToEnu(T,x-T.sx,y-T.sy);return enuToLL(T,q[0],q[1])}
function llToPlan(T,lat,lon){var q=llToEnu(T,lat,lon),v=enuToVec(T,q[0],q[1]);return[v[0]+T.sx,v[1]+T.sy]}
function bearing(e,n){return(Math.atan2(e,n)*R2D+360)%360}
var C8=['N','NE','E','SE','S','SW','W','NW'];
function compass(b){return C8[Math.round(b/45)%8]}
function fmtDist(m){return m<1000?Math.round(m)+' m':(m<10000?(m/1000).toFixed(1):String(Math.round(m/1000)))+' km'}
function haversine(a,b,c,d){var p=(c-a)*D2R,q=(d-b)*D2R,h=Math.sin(p/2)*Math.sin(p/2)+Math.cos(a*D2R)*Math.cos(c*D2R)*Math.sin(q/2)*Math.sin(q/2);return 2*6371008.8*Math.asin(Math.min(1,Math.sqrt(h)))}
function initialBearing(a,b,c,d){var p1=a*D2R,p2=c*D2R,dl=(d-b)*D2R;return(Math.atan2(Math.sin(dl)*Math.cos(p2),Math.cos(p1)*Math.sin(p2)-Math.sin(p1)*Math.cos(p2)*Math.cos(dl))*R2D+360)%360}
var CAL0={ox:0,oy:0,rot:0,px:0,py:0};
function calApply(c,p){var s=Math.sin(c.rot),k=Math.cos(c.rot),dx=p[0]-c.px,dy=p[1]-c.py;return[k*dx-s*dy+c.px+c.ox,s*dx+k*dy+c.py+c.oy]}
function calInvert(c,p){var dx=p[0]-c.px-c.ox,dy=p[1]-c.py-c.oy,s=Math.sin(-c.rot),k=Math.cos(-c.rot);return[k*dx-s*dy+c.px,s*dx+k*dy+c.py]}
function cal1(raw,pin){return{ox:pin[0]-raw[0],oy:pin[1]-raw[1],rot:0,px:raw[0],py:raw[1]}}
function wrap(a){while(a>Math.PI)a-=2*Math.PI;while(a<=-Math.PI)a+=2*Math.PI;return a}
function cal2(r1,p1,r2,p2){
if(Math.hypot(r2[0]-r1[0],r2[1]-r1[1])<5||Math.hypot(p2[0]-p1[0],p2[1]-p1[1])<5)return null;
return{ox:p1[0]-r1[0],oy:p1[1]-r1[1],rot:wrap(Math.atan2(p2[1]-p1[1],p2[0]-p1[0])-Math.atan2(r2[1]-r1[1],r2[0]-r1[0])),px:r1[0],py:r1[1]}}
function angDiff(a,b){var d=((b-a)%360+540)%360-180;return d===-180?180:d}
function fmtWay(m){return m<100?m.toFixed(1)+' m':fmtDist(m)}
var FUNNEL_R=84;
function funnelHalf(a){return a===null||!(a>=0)?25:Math.max(18,Math.min(45,a))}
function inFunnel(h,b,half){return Math.abs(angDiff(h,b))<=half}
function funnelSvg(half,inside){var c=inside?'#137a35':'#1a73e8',a=half*D2R,out='',i,r,x,y;
for(i=0;i<3;i++){r=Math.round(FUNNEL_R*[1,0.7,0.4][i]);x=(r*Math.sin(a)).toFixed(1);y=(-r*Math.cos(a)).toFixed(1);
out+='<path d="M0 0L-'+x+' '+y+'A'+r+' '+r+' 0 0 1 '+x+' '+y+'z" fill="'+c+'" fill-opacity=".22"'+(i===0?' stroke="'+c+'" stroke-width="2" stroke-opacity=".85" stroke-linejoin="round"':'')+'/>'}return out}
function smoothHeading(h,to,ms){return((h===null?to:easeAngle(h,to,1-Math.exp(-ms/120)))%360+360)%360}
var COURSE_MIN=2.5,COURSE_KEEP=0.55;
function courseStep(s,e,n,acc,t){
if(!s)return{ax:e,ay:n,vx:0,vy:0,brg:null,t:t,n:0};
var dx=e-s.ax,dy=n-s.ay,d=Math.hypot(dx,dy);
if(d<Math.max(COURSE_MIN,acc||0))return s;
var ux=dx/d,uy=dy/d,vx=s.brg===null?ux:s.vx*COURSE_KEEP+ux*(1-COURSE_KEEP),vy=s.brg===null?uy:s.vy*COURSE_KEEP+uy*(1-COURSE_KEEP);
if(Math.hypot(vx,vy)<0.05){vx=ux;vy=uy}
return{ax:e,ay:n,vx:vx,vy:vy,brg:bearing(vx,vy),t:t,n:s.n+1}}
function upRotation(h,north){return angDiff(0,north-h)}
function easeAngle(cur,target,k){return cur+angDiff(cur,target)*k}
function cluster(ps,r,ex){
var g={},list=[],used={},res={clusters:[],singles:[]},i,j,p,q,k,cx,cy,dx,dy,m,c,key;
for(i=0;i<ps.length;i++){p=ps[i];if(p.n===ex)continue;list.push(p);key=Math.floor(p.x/r)+','+Math.floor(p.y/r);(g[key]=g[key]||[]).push(p)}
for(i=0;i<list.length;i++){p=list[i];if(used[p.n])continue;used[p.n]=1;m=[p];cx=Math.floor(p.x/r);cy=Math.floor(p.y/r);
for(dx=-1;dx<=1;dx++)for(dy=-1;dy<=1;dy++){c=g[(cx+dx)+','+(cy+dy)];if(!c)continue;for(j=0;j<c.length;j++){q=c[j];if(used[q.n])continue;if(Math.hypot(q.x-p.x,q.y-p.y)<=r){used[q.n]=1;m.push(q)}}}
if(m.length===1){res.singles.push(p.n);continue}
var sx=0,sy=0,same=true;for(k=0;k<m.length;k++){sx+=m[k].x;sy+=m[k].y;if(Math.hypot(m[k].x-p.x,m[k].y-p.y)>0.5)same=false}
m.sort(function(a,b){return a.n-b.n});
res.clusters.push({x:sx/m.length,y:sy/m.length,ns:m.map(function(a){return a.n}),same:same})}
res.clusters.sort(function(a,b){return b.ns.length-a.ns.length||a.ns[0]-b.ns[0]});return res}
var NB_HYST=3,NB_CHIPS=[10,25,50,100];
function nbRadii(def){var l=NB_CHIPS.slice();if(l.indexOf(def)<0)l.push(def);return l.sort(function(a,b){return a-b})}
function nbP(x){return x.p==null?9:x.p}
function nbCmp(a,b){return a.d-b.d||nbP(a)-nbP(b)||a.n-b.n}
function nbList(items,o){
var h=o.hyst||0,was={},out=[],i,it,by={},keep=[],mx=-1,x;
if(o.prev)for(i=0;i<o.prev.length;i++)was[o.prev[i]]=1;
for(i=0;i<items.length;i++){it=items[i];
if(it.n===o.ex||!(it.d>=0))continue;
if(o.same&&o.lv&&it.lv!==o.lv)continue;
if(it.d>o.r+(was[it.n]?h:0))continue;out.push(it)}
out.sort(nbCmp);
if(!o.prev||!o.prev.length||!h)return out;
for(i=0;i<out.length;i++)by[out[i].n]=out[i];
for(i=0;i<o.prev.length;i++){x=by[o.prev[i]];if(x)keep.push(x)}
if(keep.length!==out.length)return out;
for(i=0;i<keep.length;i++){if(mx-keep[i].d>h)return out;if(keep[i].d>mx)mx=keep[i].d}
return keep}
function nbStep(len,at,dir){if(len<1)return-1;if(at<0)return dir>0?0:len-1;return((at+dir)%len+len)%len}
function nbDir(d,b){return fmtDist(d)+' '+compass(b)}
function nbCount(n,r){return n+' within '+r+' m'}
function nbAnchor(pref,fix,issue){if(pref==='me'&&fix)return'me';if(pref==='this'&&issue)return'this';return fix?'me':(issue?'this':null)}
function nbSameDefault(mode,lv){return mode==='this'&&!!lv}
function prank(s){var t=String(s||'').trim().toLowerCase();if(/^(critical|blocker|urgent|emergency|p0|1)$/.test(t))return 0;if(/^(high|major|p1|2)$/.test(t))return 1;if(/^(medium|normal|moderate|minor|p2|3)$/.test(t))return 2;if(/^(low|trivial|p3|4)$/.test(t))return 3;return 9}
function isOpen(s){return!/^(resolved|closed|done|solved|completed|rejected|cancel+ed|fixed|verified)$/i.test(String(s).trim())}
function centreOn(v,x,y,w,h){var px=x,py=-y,out=Math.abs(px-v.cx)>v.s*w/2||Math.abs(py-v.cy)>v.s*h/2,s=v.s;if(out)s=Math.max(s,2*Math.max(Math.abs(px-v.cx)/Math.max(1,w),Math.abs(py-v.cy)/Math.max(1,h))*1.2);return{cx:px,cy:py,s:s}}
function pie(cols,r){var m={},k,list=[],i,tot=cols.length,a0,a1,out='';for(i=0;i<cols.length;i++)m[cols[i]]=(m[cols[i]]||0)+1;for(k in m)list.push([k,m[k]]);
list.sort(function(a,b){return b[1]-a[1]||(a[0]<b[0]?-1:1)});
if(list.length>4){var rest=0;for(i=3;i<list.length;i++)rest+=list[i][1];list=list.slice(0,3);list.push(['#9aa3af',rest])}
if(list.length===1)return'<circle r="'+r+'" fill="'+list[0][0]+'"/>';
a0=-Math.PI/2;for(i=0;i<list.length;i++){a1=a0+2*Math.PI*list[i][1]/tot;out+='<path d="M0 0L'+(r*Math.cos(a0)).toFixed(2)+' '+(r*Math.sin(a0)).toFixed(2)+'A'+r+' '+r+' 0 '+(a1-a0>Math.PI?1:0)+' 1 '+(r*Math.cos(a1)).toFixed(2)+' '+(r*Math.sin(a1)).toFixed(2)+'z" fill="'+list[i][0]+'"/>';a0=a1}return out}
return{radii:radii,vecToEnu:vecToEnu,enuToVec:enuToVec,enuToLL:enuToLL,llToEnu:llToEnu,planToLL:planToLL,llToPlan:llToPlan,bearing:bearing,compass:compass,fmtDist:fmtDist,haversine:haversine,initialBearing:initialBearing,CAL0:CAL0,calApply:calApply,calInvert:calInvert,cal1:cal1,cal2:cal2,angDiff:angDiff,fmtWay:fmtWay,funnelHalf:funnelHalf,inFunnel:inFunnel,funnelSvg:funnelSvg,smoothHeading:smoothHeading,courseStep:courseStep,upRotation:upRotation,easeAngle:easeAngle,cluster:cluster,pie:pie,NB_HYST:NB_HYST,nbRadii:nbRadii,nbList:nbList,nbStep:nbStep,nbDir:nbDir,nbCount:nbCount,nbAnchor:nbAnchor,nbSameDefault:nbSameDefault,prank:prank,isOpen:isOpen,centreOn:centreOn,COURSE_MIN:COURSE_MIN}})();
`;
