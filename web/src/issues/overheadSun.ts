/**
 * Sun mode for the field pages: one fixed button that switches the page to black on white with heavy outlines,
 * for reading a phone screen in direct sunlight. The choice is remembered on the device (localStorage, when allowed).
 * Plain inline style and script, so it fits the page CSP (no network, no external file).
 */
export const SUN_CSS = `#xo-sun{position:fixed;left:8px;bottom:calc(var(--bar,0px) + var(--sb,0px) + 64px);z-index:29;min-width:56px;min-height:48px;padding:0 14px;border:2px solid #000;border-radius:24px;background:#fff;color:#000;font:700 15px system-ui,sans-serif}
#xo-sun[aria-pressed=true]{background:#000;color:#fff}
/* the field page keeps the button in the DOM but hides it: its switch is in the page's tools (src/field/shell.ts) */
body.xf #xo-sun{display:none}
@media (prefers-color-scheme:dark){html:not(.xo-sun) body{background:#14171c;color:#e8ecf1}html:not(.xo-sun) table{border-color:#3a4350}}
html.xo-sun body,html.xo-sun main,html.xo-sun table,html.xo-sun td,html.xo-sun th,html.xo-sun details,html.xo-sun .xo-cap{background:#fff!important;color:#000!important}
html.xo-sun body *:not(svg):not(svg *):not(#xo-sun):not(#xo-sun *){background-color:#fff!important;color:#000!important;text-shadow:none!important;opacity:1!important}
html.xo-sun svg text{fill:#000!important;stroke:none!important}
html.xo-sun a{color:#000!important;text-decoration:underline}
html.xo-sun table,html.xo-sun td,html.xo-sun th,html.xo-sun button,html.xo-sun select,html.xo-sun input{border:2px solid #000!important}
html.xo-sun circle[data-pin],html.xo-sun .xo-pin circle{fill:#000!important;stroke:#fff!important;stroke-width:2!important}
html.xo-sun .xo-pin text,html.xo-sun text.xo-num{fill:#fff!important;font-weight:800!important}
html.xo-sun svg text{font-weight:700}
html.xo-sun .xo-q circle:not(.xo-ring):not(.xo-ring0){fill:#000!important;stroke:#fff!important;stroke-width:2!important}
html.xo-sun .xo-q text{fill:#fff!important;font-weight:800!important}
html.xo-sun .xo-3d,html.xo-sun .xo-3d *{background-color:transparent!important}
html.xo-sun .xo-3dcaps .xg-cap{background-color:#fff!important;border:1px solid #000}
@media (prefers-contrast:more){body,main,table,td,th{background:#fff;color:#000}a{color:#000}table,td,th{border:2px solid #000}}`;

export const SUN_JS = `(function(){var h=document.documentElement,b=document.getElementById('xo-sun');if(!b)return;
function set(on){if(on)h.classList.add('xo-sun');else h.classList.remove('xo-sun');b.setAttribute('aria-pressed',on?'true':'false');}
var on=false;try{on=localStorage.getItem('xo.sun')==='1';}catch(e){}
set(on);
b.addEventListener('click',function(){on=!on;set(on);try{localStorage.setItem('xo.sun',on?'1':'0');}catch(e){}});})();`;

/** The button, the style and the script, to put before `</body>`. */
export function sunTags(): string {
  return `<style>${SUN_CSS}</style><button type="button" id="xo-sun" aria-pressed="false" title="Black on white, for bright sun">Sun</button><script>${SUN_JS}</script>`;
}
