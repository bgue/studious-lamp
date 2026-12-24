// Keeps what people mark on an issue page: two copies, in localStorage and in IndexedDB, and the newer one is used. One is not enough: in Chromium a page
// opened from a file finds localStorage empty or old in a few of a hundred openings (measured: 8 of 120 on a quiet machine, 30 of 120 on a busy one), and
// the next mark would then be written over the others. IndexedDB lost none, but answers a moment after the page is drawn, so localStorage stays the
// first to be read. Plain JavaScript (ES5) for the scripts of the pages that are text; the field runtime has the same in src/field/store.ts.

// The database stays open and a write is committed at once: opening it for each mark left a moment in which a page that was closed lost the last mark (6 of 120).

/** `var k=xoKeep(key)`: k.v is the first copy (or null); k.late(f) calls f with the second copy when it is newer; k.put(v,f) writes both, k.ok says whether
 *  one of them took it, and f is called when that turns true a moment later. */
export const KEEP_JS = `function xoKeep(key){var T=0,k={v:null,ok:true},s,D=null,Q=[],no=false;
function run(f){try{f(D)}catch(e){}}
function db(f){if(D)run(f);else if(!no)Q.push(f)}
try{var r=indexedDB.open(key,1);r.onupgradeneeded=function(){r.result.createObjectStore('s')};r.onsuccess=function(){D=r.result;D.onclose=function(){D=null;no=true};D.onversionchange=function(){D.close();D=null;no=true};var q=Q;Q=[];q.forEach(run)};r.onerror=function(){no=true;Q=[]}}catch(e){no=true}
try{s=JSON.parse(localStorage.getItem(key));if(s&&typeof s.t==='number'&&'v' in s){T=s.t;k.v=s.v}else k.v=s}catch(e){k.ok=false}
k.put=function(v,f){T=Math.max(Date.now(),T+1);var j=JSON.stringify({t:T,v:v});try{localStorage.setItem(key,j);k.ok=true}catch(e){k.ok=false}
db(function(d){var x=d.transaction('s','readwrite');x.oncomplete=function(){if(!k.ok){k.ok=true;if(f)f()}};x.objectStore('s').put(j,'v');if(x.commit)x.commit()})};
k.late=function(f){var t0=T;db(function(d){var q=d.transaction('s').objectStore('s').get('v');q.onsuccess=function(){var o=null;try{o=JSON.parse(q.result)}catch(e){}if(o&&o.t>t0)f(o.v)}})};
return k}`;
