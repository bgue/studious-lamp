// Overhead HTML, the GPS part, pure strings (no DOM): the transform that goes into the page, the plain-JS maths that the page runs, the
// Content-Security-Policy, and the options of the export. The page itself is in overheadGpsPage.ts. Tested in tests/issues-overhead-gps.test.ts.
//
// The page has to work from one file with no library, so the maths it needs (plan metres <-> latitude and longitude, distance and
// bearing, the calibration, the tile corners) is written once here as plain JavaScript in `GPS_MATH_JS`. The same text is evaluated by the
// tests against the TypeScript maths of src/map/geo.ts, so the two cannot drift.
//
// Frames. A pin is at (x, y) in the IFC frame (the plan). The Georef of the viewer says which latitude and longitude the viewer origin
// has, and the viewer origin is the IFC point (sx, sy) = the model's originShift. East, north in ground metres:
//   (e, n) = scale * R(-rotation) * (x - sx, y - sy)          rotation: bearing of the model's +Y from true north, clockwise
// and latitude and longitude are linear in (e, n) about the origin (the same local frame as the map layer: src/map/geo.ts enuOf).

import { latLonOfEnu, viewerToEnu } from '../map/geo';
import type { Georef, GeoSource } from '../map/geo';
import { PROVIDERS } from '../map/providers';
import type { MapProvider } from '../map/providers';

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

export type BasemapId = 'none' | 'esri' | 'osm';
export const BASEMAPS: ReadonlyArray<{ id: BasemapId; label: string }> = [
  { id: 'none', label: 'None (the plan alone)' },
  { id: 'esri', label: PROVIDERS.esri.label },
  { id: 'osm', label: PROVIDERS.osm.label },
];

export interface HtmlOptions {
  /** "You are here", distance and bearing to an issue, Directions, calibration. Needs the model to have a location. */
  gps?: boolean;
  /** Map tiles under the plan, fetched from the provider when the file is opened. Off by default. */
  basemap?: BasemapId;
}

export function basemapProvider(id: BasemapId | undefined): MapProvider | null {
  return id === 'esri' || id === 'osm' ? PROVIDERS[id] : null;
}

/** The origin ("https://host") of a tile template, for the CSP. */
export function tileOrigin(template: string): string {
  return new URL(template.replace(/\{[a-z]+\}/gi, '0')).origin;
}

/**
 * The policy of every HTML export: nothing is loaded and nothing is sent, except map tiles from the one host of the chosen provider
 * (images only). Scripts and styles are the inline ones of the file.
 */
export function contentSecurityPolicy(basemap: BasemapId | undefined): string {
  const p = basemapProvider(basemap);
  const img = p ? `data: ${tileOrigin(p.template)}` : 'data:';
  return `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src ${img}; connect-src 'none'; font-src 'none'; media-src 'none'; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'`;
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
function tileLL(z,x,y){var n=Math.pow(2,z);return[Math.atan(Math.sinh(Math.PI*(1-2*y/n)))*R2D,x/n*360-180]}
function llTile(z,lat,lon){var n=Math.pow(2,z),la=lat*D2R;return[(lon+180)/360*n,(1-Math.log(Math.tan(la)+1/Math.cos(la))/Math.PI)/2*n]}
function tileMatrix(T,c,z,x,y){
function P(ll){return calApply(c,llToPlan(T,ll[0],ll[1]))}
var nw=P(tileLL(z,x,y)),ne=P(tileLL(z,x+1,y)),sw=P(tileLL(z,x,y+1));
return[(ne[0]-nw[0])/256,(ne[1]-nw[1])/256,(sw[0]-nw[0])/256,(sw[1]-nw[1])/256,nw[0],nw[1]]}
function tilesFor(T,c,r,upx,minZ,maxZ,maxN){
var xs=[r[0],r[2],r[0],r[2]],ys=[r[1],r[1],r[3],r[3]],la0=90,la1=-90,lo0=180,lo1=-180,i,ll;
for(i=0;i<4;i++){ll=planToLL(T,calInvert(c,[xs[i],ys[i]])[0],calInvert(c,[xs[i],ys[i]])[1]);la0=Math.min(la0,ll[0]);la1=Math.max(la1,ll[0]);lo0=Math.min(lo0,ll[1]);lo1=Math.max(lo1,ll[1])}
var mid=(la0+la1)/2,res=upx*T.sc;
var z=Math.round(Math.log(156543.03392*Math.cos(mid*D2R)/Math.max(res,1e-6))/Math.LN2);
z=Math.max(minZ,Math.min(maxZ,z));
for(;;){
var a=llTile(z,la1,lo0),b=llTile(z,la0,lo1),n=Math.pow(2,z);
var x0=Math.max(0,Math.floor(a[0])),x1=Math.min(n-1,Math.floor(b[0])),y0=Math.max(0,Math.floor(a[1])),y1=Math.min(n-1,Math.floor(b[1]));
var cnt=(x1-x0+1)*(y1-y0+1);
if(cnt<=maxN||z<=minZ){var out=[];for(var yy=y0;yy<=y1&&out.length<maxN;yy++)for(var xx=x0;xx<=x1&&out.length<maxN;xx++)out.push([xx,yy]);return{z:z,list:out}}
z--}}
return{radii:radii,vecToEnu:vecToEnu,enuToVec:enuToVec,enuToLL:enuToLL,llToEnu:llToEnu,planToLL:planToLL,llToPlan:llToPlan,bearing:bearing,compass:compass,fmtDist:fmtDist,haversine:haversine,initialBearing:initialBearing,CAL0:CAL0,calApply:calApply,calInvert:calInvert,cal1:cal1,cal2:cal2,tileLL:tileLL,llTile:llTile,tileMatrix:tileMatrix,tilesFor:tilesFor}})();
`;
