// Overhead HTML with 3D pictures, the page part (pure strings, no DOM). Tested in tests/issues-split.test.ts.
//
// The page shows the plan on one side and a 3D picture on the other (stacked on a phone). By default the picture is ONE render of the region
// from a 3/4 view; the pins are an SVG over the image (positions projected when the file was made), so hovering or selecting a pin on the plan or
// a row of the table highlights the same number in the picture, and the numbers stay crisp. With a picture per issue, selecting a pin swaps the
// area picture for that issue's own, with a "Back to the area" button; Previous and Next walk the table's rows in the order it is sorted.
// The pictures are models seen from outside with pin numbers on them: no property values, no names of people.

import type { OverheadData } from './overheadModel';
import { xml } from './overheadSvg';
import { CAPTION_JS } from './issueCaption';

/** Some pin has a caption (the export was made with captions on): the 3D picture shows them as the plan does. */
export const hasCaptions = (d: OverheadData): boolean => d.pins.some((p) => !!p.caption);
/** The caption layout the picture needs, for a page that does not load it itself (the live map page does). */
export const shotCaptionScript = (d: OverheadData): string => (hasCaptions(d) ? `<script>${CAPTION_JS}</script>` : '');

/** One picture: the image, its size in pixels, and where each pin falls on it (n, x and y as fractions of the width and height). */
export interface ShotImage {
  src: string;
  w: number;
  h: number;
  pins: Array<[number, number, number]>;
  /** The pin the picture is of: the page draws a ring at it. */
  own?: number;
}

export interface ShotsData {
  /** The render of the whole region. */
  area?: ShotImage;
  /** The picture of each issue, by pin number. */
  shots?: Record<number, ShotImage>;
  /** How the area picture was made, for its caption ("3/4 view of the region", "the view you had"). */
  areaNote?: string;
}

export const hasShots = (s: ShotsData | undefined): s is ShotsData => !!s && (!!s.area || !!s.shots && Object.keys(s.shots).length > 0);

export const SHOTS_CSS = `.xo-shot{background:var(--sf);border:1px solid var(--bd);border-radius:6px;padding:8px;min-width:0}
.xo-shot h3{font-size:13px;margin:0 0 6px;display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}
.xo-shot h3 span{flex:1 1 160px;min-width:0}
.xo-shot button{font:inherit;font-size:13px;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:6px;padding:6px 10px;min-height:34px;cursor:pointer}
.xo-shot button:disabled{opacity:.5;cursor:default}
.xo-shot button:focus-visible{outline:2px solid var(--ac);outline-offset:2px}
.xo-shot{display:flex;flex-direction:column}
.xo-shot h3,.xo-shot p{flex:none}
.xo-3d{position:relative;flex:1 1 0;min-height:200px;background:#e9edf2;border-radius:4px;overflow:hidden;line-height:0}
.xo-3d img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:block}
.xo-3d svg{position:absolute;inset:0;width:100%;height:100%}
.xo-3dcaps{position:absolute;inset:0;overflow:hidden;pointer-events:none;line-height:1.3}
.xo-3dcaps .xg-cap{position:absolute;z-index:1;font:600 11px system-ui,sans-serif;line-height:1.3;color:#1c2430;white-space:nowrap;padding:0 3px;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 2px #fff}
.xo-3d .xo-k{transform:scale(var(--k,1))}
.xo-q{cursor:pointer}
.xo-q circle{stroke:#10151c;stroke-width:1.2}
.xo-q text{font:700 10px system-ui,sans-serif;text-anchor:middle;pointer-events:none}
.xo-q .xo-ring{fill:none;stroke:#e5322d;stroke-width:3;paint-order:stroke}
.xo-q .xo-ring0{fill:none;stroke:#fff;stroke-width:6}
.xo-q.hl circle{stroke:#f0a500;stroke-width:3}
.xo-q.nba circle{stroke:#1a73e8;stroke-width:3.4;stroke-dasharray:4 2}
.xo-q.sel circle{stroke:#e5322d;stroke-width:3.4;animation:xo-q 1.3s ease-in-out infinite}
@keyframes xo-q{0%,100%{stroke-opacity:1}50%{stroke-opacity:.35}}
@media (prefers-reduced-motion:reduce){.xo-q.sel circle{animation:none}}
.xo-shot p{margin:6px 0 0;font-size:12px;color:var(--mu);line-height:1.35}
@media print{.xo-shot button{display:none}}`;

/** The figure: header with the buttons, the image with its pin overlay, the caption. */
export function shotsMarkup(s: ShotsData, d: OverheadData): string {
  const per = !!s.shots && Object.keys(s.shots).length > 0;
  const first = s.area ?? Object.values(s.shots ?? {})[0]!;
  return `<figure class="xo-shot" id="xo-shot" style="margin:0"><h3><span id="xo-shot-title">${s.area ? '3D view of the area' : 'Pick an issue'}</span><button type="button" id="xo-prev" title="The previous issue in the table">Previous</button><button type="button" id="xo-next" title="The next issue in the table">Next</button>${per && s.area ? '<button type="button" id="xo-back" title="Show the whole area again" hidden>Back to the area</button>' : ''}</h3>`
    + `<div class="xo-3d" id="xo-3d" data-w="${first.w}" data-h="${first.h}"><img id="xo-img" alt="${xml(`3D view of the ${d.regionLabel.toLowerCase()} with the issue pins numbered`)}" width="${first.w}" height="${first.h}"><svg id="xo-3dsvg" viewBox="0 0 ${first.w} ${first.h}" preserveAspectRatio="xMidYMid meet" aria-hidden="true"></svg>${hasCaptions(d) ? '<div class="xo-3dcaps" id="xo-3dcaps" aria-hidden="true"></div>' : ''}</div>`
    + `<p id="xo-shot-note">${xml(s.areaNote ?? '')}${per ? ' Select an issue to see its own 3D picture.' : ' Hover or select a pin on the plan or a row of the table to find it here.'}</p>${shotsBlocks(s)}</figure>`;
}

/**
 * The pictures, each in a block of its own (`xo-im-a` for the area, `xo-im-<n>` for the issue n): plain text the browser does not parse as
 * JSON and does not decode as an image until the page puts it in the picture, so a page of 20 pictures opens with one decoded.
 */
export function shotsBlocks(s: ShotsData): string {
  const one = (key: string, im: ShotImage): string => `<script type="text/plain" id="xo-im-${key}" data-image-kind="${key === 'a' ? 'overview' : 'shot'}"${key === 'a' ? '' : ` data-issue="${key}"`}>${im.src}</script>`;
  return (s.area ? one('a', s.area) : '') + Object.entries(s.shots ?? {}).map(([n, im]) => one(n, im)).join('');
}

/**
 * The data the script reads of its own: where each pin falls on each picture (the pixels are in `shotsBlocks`; the size of a picture is in the public
 * block's image entries, the title of a pin in its issue, the colour and caption on the pin of the plan as `data-c`, `data-cap`, `data-cr`).
 */
export function shotsJson(s: ShotsData): string {
  const meta = ({ pins, own }: ShotImage): Pick<ShotImage, 'pins' | 'own'> => ({ pins, ...(own !== undefined ? { own } : {}) });
  const data = {
    area: s.area ? meta(s.area) : null,
    shots: Object.fromEntries(Object.entries(s.shots ?? {}).map(([n, im]) => [n, meta(im)])),
  };
  return JSON.stringify(data).replace(/</g, '\\u003c').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}

/** Plain JavaScript (ES5) of the picture side of the page. Works with the table page and the live map page (window.XO_GPS: it leaves the map's own selection alone). */
export const SHOTS_SCRIPT = `(function(){
var D=JSON.parse(document.getElementById('xo-shots').textContent),NS='http://www.w3.org/2000/svg';
function $(id){return document.getElementById(id)}
var img=$('xo-img'),svg=$('xo-3dsvg'),box=$('xo-3d'),title=$('xo-shot-title'),back=$('xo-back'),prev=$('xo-prev'),next=$('xo-next'),tb=document.querySelector('#xo-table tbody');
if(!img||!svg||!tb)return;
function wh(im,m,w,h){im.w=m?m.width:w;im.h=m?m.height:h}
(function(){var w=Number(box.getAttribute('data-w')),h=Number(box.getAttribute('data-h')),k,a=null,x;
if(XP.page&&XP.page.images)for(x=0;x<XP.page.images.length;x++)if(XP.page.images[x].kind==='overview')a=XP.page.images[x];
if(D.area)wh(D.area,a,w,h);for(k in D.shots)wh(D.shots[k],XP.img(XP.by[k],'shot'),w,h)})();
function pcOf(n){var e=$('xo-p'+n),i=XP.by[n];return[(e&&e.getAttribute('data-c'))||'#9aa3af',i?i.title:'']}
function capOf(n){var e=$('xo-p'+n),t=e&&e.getAttribute('data-cap');return t?[t,Number(e.getAttribute('data-cr'))||0]:null}
function IMG(k){var e=$('xo-im-'+k);return e?e.textContent:''}
window.XO_IMG=IMG;
var cur=null,wantArea=false,selN=null,W=Number(box.getAttribute('data-w')),H=Number(box.getAttribute('data-h'));
function inkOn(hex){var m=/^#?([0-9a-f]{6})$/i.exec(hex);if(!m)return'#fff';var n=parseInt(m[1],16),f=function(c){var v=c/255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)};return 0.2126*f((n>>16)&255)+0.7152*f((n>>8)&255)+0.0722*f(n&255)>0.4?'#10151c':'#fff'}
function scale(){var w=svg.clientWidth||W,h=svg.clientHeight||H;svg.style.setProperty('--k',String(1/Math.min(w/W,h/H)))}
var cb=$('xo-3dcaps'),drawn=null;
function caps(){if(!cb||typeof XCAP==='undefined'||!drawn)return;cb.textContent='';var w=box.clientWidth,h=box.clientHeight;if(!w||!h)return;var s=Math.min(w/W,h/H),ox=(w-W*s)/2,oy=(h-H*s)/2,items=[],all=[],i,p,c,x,y,r,e;
for(i=0;i<drawn.pins.length;i++){p=drawn.pins[i];c=capOf(p[0]);x=ox+p[1]*W*s;y=oy+p[2]*H*s;all.push({x:x,y:y});if(c)items.push({id:p[0],x:x,y:y,w:XCAP.width(c[0].length),h:XCAP.height(),priority:(p[0]===selN?1e6:0)+c[1]})}
r=XCAP.layout(items,{pinR:11,width:w,height:h,obstacles:all});
for(i=0;i<r.placed.length;i++){e=document.createElement('span');e.className='xg-cap';e.setAttribute('data-n',String(r.placed[i].id));e.textContent=capOf(r.placed[i].id)[0];e.style.left=Math.round(r.placed[i].x)+'px';e.style.top=Math.round(r.placed[i].y)+'px';cb.appendChild(e)}
cb.setAttribute('data-shown',String(r.placed.length));cb.setAttribute('data-hidden',String(r.hidden.length))}
function draw(im){
svg.textContent='';drawn=im;W=im.w;H=im.h;svg.setAttribute('viewBox','0 0 '+W+' '+H);box.setAttribute('data-w',W);box.setAttribute('data-h',H);img.setAttribute('width',W);img.setAttribute('height',H);
im.pins.forEach(function(p){var c=pcOf(p[0]),g=document.createElementNS(NS,'g'),k=document.createElementNS(NS,'g'),ci=document.createElementNS(NS,'circle'),t=document.createElementNS(NS,'text'),tt=document.createElementNS(NS,'title'),s=String(p[0]);
if(im.own===p[0]){var r0=document.createElementNS(NS,'circle'),r1=document.createElementNS(NS,'circle');r0.setAttribute('class','xo-ring0');r1.setAttribute('class','xo-ring');r0.setAttribute('r',20);r1.setAttribute('r',20);k.appendChild(r0);k.appendChild(r1)}
g.setAttribute('class','xo-q');g.setAttribute('id','xo-q'+p[0]);g.setAttribute('data-n',p[0]);g.setAttribute('transform','translate('+(p[1]*W).toFixed(1)+' '+(p[2]*H).toFixed(1)+')');
k.setAttribute('class','xo-k');ci.setAttribute('r',s.length>2?12:10);ci.setAttribute('fill',c[0]);t.setAttribute('dy','.35em');t.setAttribute('fill',inkOn(c[0]));t.setAttribute('font-size',s.length>2?7.5:s.length>1?9:10);t.textContent=s;tt.textContent='#'+p[0]+' '+c[1];
k.appendChild(ci);k.appendChild(t);k.appendChild(tt);g.appendChild(k);svg.appendChild(g)});
scale();mark()}
function mark(){var i,q=svg.querySelectorAll('.xo-q'),n=selN,h=document.querySelector('.xo-pin.hl'),hn=h?Number(h.getAttribute('data-n')):null;
var an=window.XO_NBA;for(i=0;i<q.length;i++){var k=Number(q[i].getAttribute('data-n'));q[i].classList[k===an&&k!==n?'add':'remove']('nba');q[i].classList[k===n?'add':'remove']('sel');q[i].classList[k===hn&&k!==n?'add':'remove']('hl')}
var s=svg.querySelector('.xo-q.sel');if(s)s.parentNode.appendChild(s);caps()}
function show(im,key,t){if(cur===im){mark();return}cur=im;img.src=IMG(key);img.setAttribute('data-image-kind',key==='a'?'overview':'shot');if(key==='a')img.removeAttribute('data-issue');else img.setAttribute('data-issue',key);title.textContent=t;draw(im)}
function sync(){var p=document.querySelector('.xo-pin.sel'),n=p?Number(p.getAttribute('data-n')):null,changed=n!==selN;selN=n;if(changed)wantArea=false;
var pc=n===null?null:pcOf(n),shot=n===null?null:D.shots[n];
if(shot&&!wantArea){show(shot,String(n),'#'+n+' '+(pc?pc[1]:''));if(back)back.hidden=!D.area}
else if(D.area){show(D.area,'a','3D view of the area'+(n!==null&&!shot?' (no picture of #'+n+')':''));if(back)back.hidden=true}
else{title.textContent=n===null?'Pick an issue':'No picture of #'+n}
mark();var rows=tb.rows,i;for(i=0;i<rows.length;i++)rows[i].setAttribute('aria-selected',String(Number(rows[i].getAttribute('data-n'))===n))}
function clickRow(n){var r=$('xo-r'+n);if(r)r.click()}
function step(d){var rows=tb.rows,i,at=-1;if(!rows.length)return;for(i=0;i<rows.length;i++)if(Number(rows[i].getAttribute('data-n'))===selN)at=i;
var to=at<0?(d>0?0:rows.length-1):(at+d+rows.length)%rows.length,n=Number(rows[to].getAttribute('data-n'));if(n!==selN)rows[to].click();if(rows[to].scrollIntoView)rows[to].scrollIntoView({block:'nearest'})}
prev.addEventListener('click',function(){step(-1)});next.addEventListener('click',function(){step(1)});
if(back)back.addEventListener('click',function(){wantArea=true;sync()});
svg.addEventListener('click',function(e){var q=e.target.closest('.xo-q');if(!q)return;var n=Number(q.getAttribute('data-n'));if(n!==selN)clickRow(n)});
svg.addEventListener('mouseover',function(e){var q=e.target.closest('.xo-q');if(!q)return;var n=q.getAttribute('data-n'),p=$('xo-p'+n),r=$('xo-r'+n);if(p)p.classList.add('hl');if(r)r.classList.add('hl')});
svg.addEventListener('mouseout',function(e){var q=e.target.closest('.xo-q');if(!q)return;var n=q.getAttribute('data-n'),p=$('xo-p'+n),r=$('xo-r'+n);if(p)p.classList.remove('hl');if(r)r.classList.remove('hl')});
Array.prototype.forEach.call(document.querySelectorAll('.xo-pin'),function(p){
p.addEventListener('mouseover',function(){p.classList.add('hl')});p.addEventListener('mouseout',function(){p.classList.remove('hl')});
if(!window.XO_GPS)p.addEventListener('click',function(){var n=Number(p.getAttribute('data-n'));if(n!==selN)clickRow(n)})});
var mo=new MutationObserver(function(ms){var s=false,i;for(i=0;i<ms.length;i++){var t=ms[i].target;if(t.classList&&t.classList.contains('xo-pin')){if(ms[i].attributeName==='class')s=true}}if(s)sync()});
Array.prototype.forEach.call(document.querySelectorAll('.xo-pin'),function(p){mo.observe(p,{attributes:true,attributeFilter:['class']})});
function rs(){scale();caps()}
if(window.ResizeObserver)new ResizeObserver(rs).observe(box);else window.addEventListener('resize',rs);
if(D.area){cur=null;draw(D.area)}
window.XO_SHOTMARK=mark;
sync();
})();`;
