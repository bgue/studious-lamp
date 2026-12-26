// The phone test page: one file somebody opens on a phone the way a crew would (Files, mail, a chat app), to see what works there. It runs the code of the
// real pages: how they keep marks, make photos small, read the compass, hand over a file and send. `xray phone-test --out FILE.html [--to https://HOST]`.
// With an address it sends one message there to see that it arrives; the message has no token, so the office side refuses it and keeps nothing.

import { contentSecurityPolicy } from '../issues/overheadGps';
import { safeJson } from '../issues/overheadPayload';
import { xml } from '../issues/overheadSvg';
import { sendAddress } from '../respond/enable';
import { PHONETEST_JS } from './page.gen';

export interface PhoneTestConfig { version: string; made: string; to: string | null }

const CSS = `*{box-sizing:border-box}body{margin:0;background:#eef1f4;color:#10151c;font:17px/1.45 system-ui,-apple-system,sans-serif;-webkit-text-size-adjust:100%}
main{max-width:620px;margin:0 auto;padding:16px 12px calc(40px + env(safe-area-inset-bottom,0px))}
h1{font-size:24px;margin:4px 0 4px}h2{font-size:19px;margin:0;flex:1 1 auto}p{margin:8px 0}
section{background:#fff;border:1px solid #cfd6dd;border-radius:12px;padding:14px;margin:12px 0}
.hd{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center}summary{font-size:15px;padding:10px 0 0;min-height:44px;cursor:pointer}
.st{font-size:14px;font-weight:600;border-radius:12px;padding:3px 10px;background:#e4e8ec;color:#36404b;white-space:nowrap}
.st[data-s=ok]{background:#d5efdb;color:#0d5323}.st[data-s=part]{background:#fdeec4;color:#614300}.st[data-s=bad]{background:#fadbd8;color:#8a1c13}
.res{font-size:15px;color:#36404b;overflow-wrap:anywhere}.res:empty{display:none}
button,.file,select{font:inherit;color:#10151c;background:#fff;border:1px solid #6b7682;border-radius:10px;padding:10px 16px;min-height:48px}
button.go,.file.go{background:#1558b0;border-color:#1558b0;color:#fff;font-weight:600}button:disabled{opacity:.45}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:10px 0 0}
.file{position:relative;overflow:hidden;display:inline-flex;align-items:center}.file input{position:absolute;inset:0;opacity:0;font-size:60px}
.row img{width:64px;height:64px;object-fit:cover;border-radius:8px}
#inside{background:#fdeec4;border:1px solid #614300;border-radius:12px;padding:12px 14px}
#off{background:#fadbd8;border:2px solid #8a1c13;border-radius:12px;padding:14px;margin:12px 0}
[hidden]{display:none!important}
#way{text-align:center;padding:6px 0 0}#way b{display:block;font-size:44px;line-height:1.15;font-variant-numeric:tabular-nums}#way svg{width:96px;height:96px}
#map{display:block;width:100%;height:300px;background:#f7f9fa;border:1px solid #cfd6dd;border-radius:10px;margin-top:10px}
.nums{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:10px;text-align:center}.nums b{display:block;font-size:22px;font-variant-numeric:tabular-nums}.nums span{font-size:13px;color:#46505c}
#rose{width:150px;height:150px;display:block;margin:8px auto 0}
textarea{width:100%;min-height:230px;font:13px/1.4 ui-monospace,Menlo,monospace;border:1px solid #6b7682;border-radius:10px;padding:10px;color:#10151c;background:#f7f9fa;margin-top:10px}`;

export function phoneTestHtml(o: { version: string; made: string; to?: string }): string {
  // an address of the office side for a release that never exists
  const c: PhoneTestConfig = { version: o.version, made: o.made, to: o.to ? sendAddress(o.to, 'R-0000') : null };
  const policy = c.to ? contentSecurityPolicy().replace("connect-src 'none'", () => `connect-src ${c.to}`) : contentSecurityPolicy();
  return `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${xml(policy)}"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><title>X-ray phone test</title>
<style>${CSS}</style></head><body><main><h1>Phone test</h1>
<div id="off"><b>This app only shows the page; it does not run it.</b><p>If you still see this after a few seconds, X-ray pages do not work when they are opened this way. Use Share or Open in, and choose a browser. Tell the office which app you used.</p></div>
<div id="app"></div></main><script>window.PT_CONFIG=${safeJson(c)};${PHONETEST_JS}</script></body></html>
`;
}
