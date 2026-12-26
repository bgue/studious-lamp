// Is the page shown inside an app (the preview of a chat, mail or files app) and not in a browser of its own? There location, compass and saving a file are
// often blocked without a word: on 2026-12-26 a real iPhone showed that a download from such a preview arrives nowhere. Then the page does not say "Done".

const RE = String.raw`\b(iPhone|iPad|iPod)\b(?!.*\bSafari\/)|; wv\)`;
/** `framed`: inside another page. The user agent: a web view of iOS has no "Safari/", one of Android has "; wv)". */
export const insideOf = (framed: boolean, ua: string): boolean => framed || new RegExp(RE).test(ua);
export const insideApp = (): boolean => insideOf(window.top !== window, navigator.userAgent);
export const INSIDE_TEXT = 'This app shows the page in a preview of its own.';
/** The same for the scripts of the pages that are plain text: `xoInside()`. */
export const INSIDE_JS = `function xoInside(){return window.top!==window||new RegExp(${JSON.stringify(RE)}).test(navigator.userAgent)}`;
/** For an app that shows a page without running it: seen after two seconds, unless the script of the page took it away. */
export const OFF_CSS = '#xo-off{margin:8px 0;padding:10px 12px;border:2px solid #8a1c13;border-radius:8px;background:#fadbd8;color:#10151c;font-size:16px;animation:xo-off 0s 2s both}@keyframes xo-off{from{visibility:hidden}to{visibility:visible}}@media print{#xo-off{display:none}}';
export const OFF_HTML = '<p id="xo-off"><b>The buttons do not work here.</b> This app only shows the page; it does not run it. Open the page in a browser such as Safari or Chrome, or ask the office for a web address (https).</p>';
export const OFF_JS = "(function(){var o=document.getElementById('xo-off');if(o)o.parentNode.removeChild(o)})();";
