// The style of the field shell (src/field/shell.ts), appended to the live page's CSS. Everything is keyed on classes the runtime puts on <body>
// (xf: the shell runs; xf-phone: narrow or a phone; xf-land: a phone on its side; xf-sheet: the selected issue is a sheet; xf-sheet-on: it shows),
// so a page whose runtime did not start keeps the plain document layout. Touch targets are 44 px or more and no text is under 12 px on a phone.

export const FIELD_CSS = `
body.xf{padding:0!important;margin:0;box-sizing:border-box;--top:40px;--bar:0px;--sb:env(safe-area-inset-bottom,0px);--lw:clamp(220px,22vw,300px);--rw:42vw;--cw:360px;display:flex;flex-direction:column;height:100vh;height:100dvh;overflow:hidden;font-size:16px}
body.xf-land{--top:0px}
body.xf-land.xf-upd{--top:40px}
body.xf-land:not(.xf-upd) #xf-top{display:none}
body.xf.xf-upd{--bar:64px}
#xf-top{flex:none;display:flex;align-items:flex-start;gap:8px;height:var(--top);box-sizing:border-box;padding:0 8px 0 12px;background:var(--sf);border-bottom:1px solid var(--bd);position:relative;z-index:40}
#xf-title{flex:1 1 0;min-width:0;font-size:16px;line-height:38px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#xf-count{flex:none;align-self:center;font-size:14px;font-weight:600;color:var(--ac);font-variant-numeric:tabular-nums}
#xf-top button,#xf-tools button,#xf-about button,#xf-list button,#xf-sheet button,#xf-nav button,.xf-fab button{font:inherit;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:8px;min-height:44px;padding:6px 12px;cursor:pointer;box-sizing:border-box}
#xf-top button[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
#xf-top button:focus-visible,#xf-tools button:focus-visible,#xf-about button:focus-visible,#xf-list button:focus-visible,#xf-sheet button:focus-visible,#xf-nav button:focus-visible,.xf-fab button:focus-visible{outline:3px solid var(--ac);outline-offset:2px}
#xf-top button:disabled,#xf-nav button:disabled{opacity:.5;cursor:default}
#xf-dots{flex:none;min-width:44px;font-size:22px;line-height:1;padding:0 10px;position:relative}
#xf-dotmark{position:absolute;right:6px;top:6px;width:9px;height:9px;border-radius:50%;background:#e5322d;border:1.5px solid var(--sf)}
#xf-dotmark[hidden]{display:none}
#xf-tools{position:fixed;z-index:55;top:calc(var(--top) + 4px);right:8px;width:min(340px,94vw);max-height:calc(100vh - var(--top) - 16px);max-height:calc(100dvh - var(--top) - 16px);overflow:auto;background:var(--sf);border:1px solid var(--bs);border-radius:12px;box-shadow:0 6px 24px rgba(0,0,0,.3);padding:8px;box-sizing:border-box;display:flex;flex-direction:column;gap:6px}
#xf-tools[hidden]{display:none}
#xf-tools [hidden]{display:none!important}
#xf-tools button{display:block;width:100%;text-align:left;font-size:16px}
#xf-tools button:hover{background:var(--hv)}
#xf-tools .xf-sw{display:flex;justify-content:space-between;align-items:center;gap:8px}
#xf-tools .xf-swv{flex:none;font-weight:700;color:var(--mu);min-width:36px;text-align:right}
#xf-tools [aria-checked=true] .xf-swv{color:var(--ac)}
#xf-tools .xf-th{margin:8px 4px 0;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu)}
#xf-tools .xg-bar{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:0;padding:0}
#xf-tools .xg-bar button{padding:4px 10px;font-size:15px}
/* one way to say where I am: the Locate row (#xf-loc, three states) replaces the page's "You are here" button, which stays in the DOM */
#xf-tools #xo-gps-btn{display:none!important}
#xf-tools ul.xg-msg{margin:0}
#xf-tools .xg-nb{margin:0}
#xf-tools .xo-hd{display:flex;flex-wrap:wrap;gap:6px;margin:0;padding-top:6px;border-top:1px solid var(--bd)}
#xf-tools .xo-hd b{flex:1 1 100%}
#xf-tools .xo-hd button{width:auto;min-height:44px;font-size:14px}
#xf-tools #xo-t-pp{display:none}
#xf-tools a#xo-nav-dir{display:flex;align-items:center;min-height:44px;padding:0 12px;color:var(--ac);font-weight:600;font-size:16px;border:1px solid var(--bs);border-radius:8px;box-sizing:border-box}
body.xf-phone #xf-tools .xo-hd{display:none}
body.xf-phone:not(.xf-land) #xf-tools{left:0;right:0;top:auto;bottom:0;width:auto;max-height:78vh;max-height:78dvh;border-radius:14px 14px 0 0;border-width:1px 0 0;padding-bottom:calc(8px + var(--sb))}
body.xf main.xg{flex:1 1 0;min-height:0;display:flex;flex-direction:column;max-width:none;width:100%;box-sizing:border-box;padding:8px 12px}
body.xf main.xg>h1{display:none}
body.xf main.xg>.xg-bar,body.xf main.xg>.xo-hd,body.xf main.xg>.xg-nb{flex:none}
body.xf #xf-body{flex:1 1 0;min-height:0;display:grid;grid-template-columns:var(--lw) minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;gap:8px}
body.xf #xf-list{grid-row:1/3;grid-column:1;overflow:auto;background:var(--sf);border:1px solid var(--bd);border-radius:6px;min-height:0}
body.xf #xf-stage{grid-row:1;grid-column:2;min-width:0;min-height:0;display:flex;flex-direction:column;position:relative}
body.xf #xf-nav{grid-row:2;grid-column:2}
body.xf #xf-stage>.xo-pane{flex:1 1 0;height:auto;min-height:0}
body.xf #xf-stage>.xg-map{flex:1 1 0;height:auto;min-height:0}
body.xf #xf-list{display:flex;flex-direction:column}
body.xf #xf-list #xf-lgrab{display:none}
body.xf #xf-lhead{flex:none;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:0 12px;min-height:40px}
body.xf #xf-lhead h2{margin:0;font-size:14px;font-weight:600;color:var(--mu)}
body.xf #xf-list .tw{flex:1 1 0;min-height:0;border:0;border-radius:0;overflow:auto;overscroll-behavior:contain}
body.xf #xf-list table,body.xf #xf-list thead,body.xf #xf-list tbody{display:block;width:100%;min-width:0}
body.xf #xf-list :is(thead,tbody) tr{display:grid;grid-template-columns:60px minmax(0,1fr) auto;align-items:center;min-height:48px;box-sizing:border-box}
body.xf.xf-locating #xf-list :is(thead,tbody) tr{grid-template-columns:60px minmax(0,1fr) auto auto}
body.xf #xf-list :is(th,td):not(:nth-child(1)):not(:nth-child(3)):not(:nth-child(5)):not(:nth-last-child(2)){display:none}
body.xf #xf-list :is(th,td){grid-row:1;padding:0 8px;font-size:15px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;border:0}
body.xf #xf-list :is(th,td):nth-child(1){grid-column:1;padding:0 0 0 12px}
body.xf #xf-list :is(th,td):nth-child(5){grid-column:2}
body.xf #xf-list :is(th,td):nth-child(3){grid-column:3;color:var(--mu);font-size:14px}
body.xf #xf-list :is(th,td):nth-last-child(2){grid-column:4;font-variant-numeric:tabular-nums;color:var(--ac)}
body.xf #xf-list tbody tr{border-bottom:1px solid var(--bd)}
body.xf #xf-list tbody tr.xf-dim{display:none}
body.xf #xf-list thead{border-bottom:1px solid var(--bd)}
body.xf #xf-list thead tr{min-height:32px}
body.xf #xf-list th{position:static;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu);background:none}
body.xf #xf-list th button{min-height:32px;display:flex;align-items:center;border:0;background:none;padding:0;border-radius:0;font-size:11px;font-weight:600;color:var(--mu);text-transform:uppercase}
body.xf .xf-ovh{display:none}
#xf-about{display:none;position:fixed;z-index:50;top:calc(var(--top) + 8px);right:12px;width:min(560px,92vw);max-height:calc(100vh - var(--top) - 24px);max-height:calc(100dvh - var(--top) - 24px);overflow:auto;background:var(--sf);border:1px solid var(--bs);border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.3);padding:12px 14px;box-sizing:border-box}
body.xf-ov-about #xf-about{display:block}
#xf-about .xf-ovh{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:0 0 8px}
#xf-about .xg-meta,#xf-about .xg-legend,#xf-about .xg-priv,#xf-about p.note{font-size:14px;margin:0 0 10px}
#xf-about .xg-nav{margin:0 0 10px}
#xf-about .xg-nav button{min-height:44px}
#xf-about .xg-meta b{font-size:12px}
/* the sheet: the selected issue */
#xf-sheet{position:fixed;z-index:30;left:auto;right:12px;bottom:12px;width:min(380px,92vw);max-height:50vh;max-height:50dvh;background:var(--sf);border:1px solid var(--bd);border-radius:12px;box-shadow:0 4px 18px rgba(0,0,0,.3);display:flex;flex-direction:column;box-sizing:border-box;padding:0 14px 10px;overflow:auto;overscroll-behavior:contain}
#xf-sheet[hidden]{display:none}
#xf-sheet>*{flex:none}
#xf-sheet .xf-shead{position:sticky;top:0;z-index:2;background:var(--sf);flex:none;display:flex;flex-direction:column}
#xf-sheet #xf-grab{align-self:center;width:96px;min-height:44px;height:44px;margin-bottom:-18px;border:0;background:none;position:relative;z-index:1;padding:0}
#xf-grab::after,#xf-lgrab::after{content:"";position:absolute;left:30px;right:30px;top:12px;height:5px;border-radius:3px;background:var(--bs)}
#xf-sheet .xf-sh{display:flex;align-items:flex-start;gap:8px;padding-top:2px}
#xf-sh-t{flex:1 1 0;min-width:0;align-self:center;font-size:18px;line-height:1.25;overflow:hidden;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;line-clamp:3;overflow-wrap:anywhere}
#xf-sheet #xf-sh-x{flex:none;min-width:44px;padding:0;font-size:24px;line-height:1;border-radius:22px}
#xf-sh-sub,#xf-sh-sub2{font-size:14px;color:var(--mu);margin:0 0 2px}
#xf-sh-sub:empty,#xf-sh-sub2:empty{display:none}
#xf-sh-desc{font-size:16px;line-height:1.45;white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0;color:var(--tx)}
#xf-sh-desc[hidden]{display:none}
#xf-sh-hint{margin:12px 0;font-size:16px;color:var(--mu)}
#xf-sheet:not(.xf-none) #xf-sh-hint{display:none}
#xf-sheet.xf-none :is(#xf-sh-t,#xf-sh-x,#xf-details,#xf-update){display:none}
#xf-details>summary{min-height:44px;display:flex;align-items:center;cursor:pointer;font-size:14px;font-weight:600;color:var(--ac)}
#xf-details>summary::marker{content:""}
#xf-details>summary::-webkit-details-marker{display:none}
#xf-details>summary::after{content:"\\25B8";margin-left:6px}
#xf-details[open]>summary::after{content:"\\25BE"}
#xf-update{border-top:1px solid var(--bd);margin-top:6px;padding-top:6px}
#xf-upd-h{margin:4px 0 6px;font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--mu)}
body.xf:not(.xf-upd) #xf-update{display:none}
#xf-sheet.xf-strip{max-height:56px;overflow:hidden;padding-bottom:0}
#xf-sheet.xf-strip #xf-sh-t{-webkit-line-clamp:1;line-clamp:1}
#xf-sheet.xf-strip :is(#xf-rec,#xf-sh-sub,#xf-sh-sub2,#xf-sh-desc,#xf-sh-links,#xf-details,#xf-update,#xf-sh-hint){display:none}
#xf-sh-body .xo-pc{display:flex;flex-direction:column}
#xf-sh-body .xf-dup{display:none}
#xf-sh-body .xf-pic{order:-1}
#xf-sh-body .xo-g>summary{font-size:12px}
#xf-sh-body{flex:none}
#xf-sh-body .xo-pc{padding:0}
#xf-rec:empty,#xf-sh-body .xo-rec{display:none}
#xf-rec{flex:none;margin:2px 0 4px}
#xf-rec a{display:inline-flex;align-items:center;min-height:44px;color:var(--ac);font-weight:600}
#xf-sh-links{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center;margin:0 0 2px}
body.xf:not(.xf-locating) #xf-sh-links,#xf-sh-links:empty{display:none}
#xf-sh-links .xg-turn{flex:1 1 100%;font-size:16px;font-weight:700;color:var(--ac)}
#xf-sh-links .xg-turn small{font-size:13px;font-weight:500;color:var(--mu);margin-left:6px}
#xf-sh-links .xg-turn:empty{display:none}
#xf-sh-links a{color:var(--ac);font-weight:600;display:inline-flex;align-items:center;min-height:44px;padding:0 4px;font-size:15px}
.xo-g>summary{min-height:44px;box-sizing:border-box}
/* the Next bar */
#xf-nav{display:flex;gap:8px;align-items:stretch;background:var(--sf);border:1px solid var(--bd);border-radius:8px;padding:6px}
#xf-nav .xf-nb{flex:0 0 112px;min-height:48px;font-size:17px;font-weight:700}
#xf-nav-mid{flex:1 1 0;min-width:0;display:flex;flex-direction:column;justify-content:center;text-align:center;line-height:1.25}
#xf-nav-main{font-weight:600;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#xf-nav-sub{font-size:14px;color:var(--ac);font-weight:600;font-variant-numeric:tabular-nums}
@media (prefers-contrast:more){#xf-top,#xf-nav,#xf-sheet,#xf-tools{border-color:#000}#xf-nav-sub,#xf-count{color:#000}}
/* Read mode (the default): the plan, the 3D picture and the text. Update mode (body.xf-upd) brings back the marking workflow. */
body.xf:not(.xf-upd) :is(#xf-marks,#xf-nav,#xf-send-btn,#xf-count,#xf-lf){display:none!important}
body.xf #xo-sun,.xf-fab,body.xf #xo-pp-prev,body.xf #xo-pp-next,body.xf #xo-shot>h3,body.xf #xo-shot-note{display:none!important}
body.xf:not(.xf-locating) #xf-list :is(th,td):nth-last-child(2){display:none}
body.xf ul.xg-msg{position:fixed;z-index:34;left:8px;right:8px;top:calc(var(--top) + 8px);margin:0;pointer-events:none;font-size:14px}
body.xf ul.xg-msg li{box-shadow:0 2px 8px rgba(0,0,0,.25);pointer-events:none}
/* a phone, or a window that narrow */
body.xf-phone main.xg{padding:0;display:block}
body.xf-phone main.xg>.xg-bar,body.xf-phone main.xg>.xo-hd,body.xf-phone main.xg>.xg-nb,body.xf-phone #xo-pp,body.xf-phone #xo-nb-btn,body.xf-phone #xo-nb,body.xf-phone #xo-next,body.xf-phone #xo-prev{display:none!important}
body.xf-phone #xf-body{display:block}
body.xf-phone #xf-stage{position:fixed;left:0;right:0;top:var(--top);bottom:calc(var(--bar) + var(--sb) + var(--sheet-h,0px));z-index:1;display:block}
body.xf-phone #xf-stage>.xo-pane,body.xf-phone #xf-stage>.xg-map{height:100%;display:flex;flex-direction:row;gap:0}
body.xf-phone #xf-stage .xo-c-plan,body.xf-phone #xf-stage .xo-c-3d{flex:1 1 0;width:auto;margin:0}
body.xf-phone #xf-stage .xo-c-3d,body.xf-phone.xf-s3d #xf-stage .xo-c-plan{display:none}
body.xf-phone.xf-s3d #xf-stage .xo-c-3d:not([hidden]){display:flex;flex-direction:column}
body.xf-phone #xf-stage .xo-cell>.xg-map,body.xf-phone #xf-stage .xo-pane .xg-map,body.xf-phone.nbon .xg-map,body.xf-phone.nbon .xo-pane .xg-map{height:auto!important;flex:1 1 0;min-height:0;border-radius:0;border-width:0}
body.xf-phone #xf-stage>.xg-map{height:100%!important}
body.xf-phone #xf-stage .xo-3d{min-height:0;aspect-ratio:auto}
body.xf-phone #xf-stage .xo-shot{border-radius:0;border-width:0;padding:0}
body.xf-phone #xf-stage .xo-shot h3{font-size:14px}
body.xf-phone #xf-stage .xo-shot button{min-height:44px;font-size:14px}
body.xf-phone #xf-stage .xo-shot p{font-size:13px}
body.xf-phone #xf-list{position:fixed;z-index:30;left:0;right:0;bottom:calc(var(--bar) + var(--sb));grid-row:auto;border-width:1px 0 0;border-radius:14px 14px 0 0;box-shadow:0 -3px 14px rgba(0,0,0,.2);padding-bottom:0}
body.xf-phone.xf-sel #xf-list{display:none}
body.xf-phone #xf-list #xf-lgrab{display:block;align-self:center;width:96px;min-height:44px;height:44px;margin-bottom:-18px;border:0;background:none;position:relative;z-index:1;padding:0;flex:none}
body.xf-phone #xf-list .tw{flex:none;max-height:144px}
body.xf-phone #xf-list.xf-lfull .tw{max-height:calc(70vh - 110px);max-height:calc(70dvh - 110px)}
body.xf-phone #xf-list thead{display:none}
body.xf-phone #xf-list #xf-lhead{padding-top:0}
body.xf-phone #xf-about{inset:var(--top) 0 0 0;width:auto;max-height:none;border-radius:0;border:0}
body.xf-phone #xo-nav .xg-nav button,body.xf-phone #xf-about #xo-next{display:none}
body.xf-phone #xo-nav #xo-here,body.xf-phone #xo-nav #xo-calreset{display:inline-block}
body.xf-phone #xf-nav{position:fixed;z-index:35;left:0;right:0;bottom:0;height:calc(var(--bar) + var(--sb));padding:8px 8px calc(8px + var(--sb));border-radius:0;border-width:1px 0 0;box-sizing:border-box}
body.xf-phone #xf-nav .xf-nb{flex:0 0 26%}
body.xf-phone #xf-sheet{left:0;right:0;bottom:calc(var(--bar) + var(--sb));width:auto;border-radius:14px 14px 0 0;border-width:1px 0 0}
body.xf-phone #xf-sheet.xf-full{top:var(--top);max-height:none}
/* picture in picture: the stage shows the plan or the 3D picture, the inset shows the other; a tap swaps them. No inset on a desktop. */
#xf-pip{display:none}
body.xf-phone #xf-pip{display:block;position:absolute;left:8px;bottom:44px;z-index:6;width:104px;height:78px;min-height:0;padding:0;overflow:hidden;background:#e9edf2;border:2px solid #fff;border-radius:10px;box-shadow:0 1px 6px rgba(0,0,0,.45);cursor:pointer;box-sizing:border-box;touch-action:manipulation}
body.xf-phone #xf-pip:focus-visible{outline:3px solid var(--ac);outline-offset:2px}
#xf-pip>*{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
/* the copy of the plan in the inset is outside the live map: the pin scale is repeated without the map as an ancestor */
.xo-pin>.xo-u{transform:scale(var(--u,1)) rotate(var(--ur,0deg))}
#xf-pip-img{object-fit:contain;display:block}
#xf-pip.xf-pip-plan{background:#f3f4f6}
#xf-pip:not(.xf-pip-plan) #xf-pip-plan,#xf-pip.xf-pip-plan :is(#xf-pip-img,#xf-pip-mark){display:none}
#xf-pip-img:not([src]){visibility:hidden}
/* the inset gives way while the options of the 3D picture are open */
body.xf-phone:has(.xf3d-menu:not([hidden])) #xf-pip{visibility:hidden}
#xf-loc[aria-pressed=true]{background:var(--ac);border-color:var(--ac);color:var(--oa)}
/* the north arrow: 32 px, only the N; not a button on a phone (compass mode is in the tools) */
body.xf .xg-nr{width:32px;height:32px;right:8px;top:8px}
body.xf .xg-nr svg{width:30px;height:30px}
body.xf #xo-rose>g:nth-of-type(n+2){display:none}
body.xf-phone .xg-nr{pointer-events:none}
body.xf-phone .xg-cap{font-size:13px}
body.xf-phone .xo-lbl,body.xf-phone .xo-pin text,body.xf-phone .xo-cluster text,body.xf-phone #xo-sb text{font-size:12px}
body.xf-phone .xg-nr text{font-size:12px}
body.xf-phone .xg-sb{font-size:12px}
body.xf-phone .xo-g dl,body.xf-phone .xo-g p,body.xf-phone .xo-empty{font-size:15px}
body.xf-phone .xo-g>summary,body.xf-phone .xo-nbx h4{font-size:12px}
body.xf-phone .xo-nbx button,body.xf-phone .xo-nbx li button{min-height:48px;font-size:15px}
body.xf-phone .xg-cl button{min-height:48px}
body.xf-phone .xg-cl h3{font-size:13px}
body.xf-phone .xg-menu button{min-height:48px}
body.xf-phone .xo-big button{min-height:48px}
/* a phone on its side: the plan on the left, the issue on the right */
body.xf-land #xf-stage{right:var(--rw);bottom:calc(var(--bar) + var(--sb))}
body.xf-land #xf-nav{left:auto;width:var(--rw)}
body.xf-land #xf-sheet{left:auto;right:0;width:var(--rw);top:var(--top);bottom:calc(var(--bar) + var(--sb));max-height:none;border-radius:0;border-width:0 0 0 1px}
body.xf-land #xf-grab,body.xf-land #xf-list #xf-lgrab{display:none}
body.xf-land #xf-list{left:auto;right:0;width:var(--rw);top:var(--top);bottom:calc(var(--bar) + var(--sb));border-radius:0;border-width:0 0 0 1px;box-shadow:none}
body.xf-land #xf-list .tw,body.xf-land #xf-list.xf-lfull .tw{max-height:none;flex:1 1 0}
body.xf-land #xf-sheet .xf-sh{padding-top:8px}
body.xf-land ul.xg-msg{right:calc(var(--rw) + 8px)}
/* a desktop: the list, the plan and the picture, and the card as the right column */
body.xf:not(.xf-phone) #xf-body{grid-template-columns:var(--lw) 14px minmax(0,1fr) 14px var(--cw);gap:8px 0}
body.xf:not(.xf-phone) :is(#xf-stage,#xf-nav){grid-column:3}
body.xf-lc:not(.xf-phone) #xf-list,body.xf-cc:not(.xf-phone) #xf-sheet,body.xf-cc.xf-land :is(#xf-sheet,#xf-list,#xf-nav){display:none!important}
/* the dividers of the panes: drag, arrow keys, and a chevron that folds the column */
.xf-dv{display:none;position:relative;min-height:0}
body.xf:not(.xf-phone) .xf-dv{display:block;grid-row:1/3}
body.xf:not(.xf-phone) #xf-dv-l{grid-column:2}
body.xf:not(.xf-phone) #xf-dv-r{grid-column:4}
body.xf-land #xf-dv-r{display:block;position:fixed;z-index:31;width:16px;right:calc(var(--rw) - 8px);top:var(--top);bottom:calc(var(--bar) + var(--sb))}
body.xf-land.xf-cc #xf-dv-r{right:14px}
.xf-dvs{position:absolute;inset:0;cursor:col-resize;touch-action:none}
.xf-dvs::after{content:"";position:absolute;left:50%;top:0;bottom:0;width:2px;margin-left:-1px;border-radius:1px;background:var(--bs);opacity:.55}
.xf-dvs:hover::after,.xf-dv.drag .xf-dvs::after{background:var(--ac);opacity:1}
.xf-dvs:focus-visible{outline:2px solid var(--ac);outline-offset:-1px}
.xf-dv .xf-dvb{position:absolute;left:50%;top:50%;width:16px;height:52px;margin:-26px 0 0 -8px;padding:0;font:600 16px/1 system-ui,sans-serif;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:8px;cursor:pointer;box-sizing:border-box}
.xf-dv .xf-dvb::before{content:"";position:absolute;inset:-4px -6px}
.xf-dv .xf-dvb:hover{border-color:var(--ac);color:var(--ac)}
.xf-dv .xf-dvb:focus-visible{outline:3px solid var(--ac);outline-offset:2px}
body.xf-land #xf-dv-r .xf-dvb{width:44px;height:56px;margin:-28px 0 0 -22px;border:0;background:none;z-index:0}
body.xf-land #xf-dv-r .xf-dvb::before{inset:2px 11px;z-index:-1;background:var(--sf);border:1px solid var(--bs);border-radius:8px}
@media print{.xf-dv{display:none!important}}
/* a phone held up: the height the grip was dragged to */
#xf-grab,#xf-lgrab{touch-action:none}
body.xf-phone:not(.xf-land) #xf-sheet.xf-sized{height:var(--card-h);max-height:none}
body.xf-phone:not(.xf-land) #xf-list.xf-sized{height:var(--list-h)}
body.xf-phone:not(.xf-land) #xf-list.xf-sized .tw{flex:1 1 0;max-height:none}
/* a dispatch page: the tasks first under Do now, the others under If time (while the table is in its own order) */
body.xf #xf-list table:not(:has(th[aria-sort])) tbody tr:is(.xo-task:first-child,.xo-task+.xo-opp) td{grid-row:2}
body.xf #xf-list table:not(:has(th[aria-sort])) tbody tr:is(.xo-task:first-child,.xo-task+.xo-opp)::before{content:"If time";grid-column:1/-1;grid-row:1;align-self:stretch;padding:7px 12px 5px;font-size:12px;font-weight:700;background:var(--bg,#eef1f5);color:var(--mu);border-bottom:1px solid var(--bd);cursor:default}
body.xf #xf-list table:not(:has(th[aria-sort])) tbody tr.xo-task:first-child::before{content:"Do now";color:#b3261e}
body.xf #xf-list tbody tr:is(.xo-task:first-child,.xo-task+.xo-opp){grid-auto-rows:auto minmax(48px,auto)}
/* the numbers of the stops are in the list and on the card; on the plan they cover it */
body.xf .xo-stop{display:none}
#xf-sh-role{align-self:flex-start;font-size:13px;font-weight:600;margin:2px 0 6px;padding:3px 9px;border-radius:12px;background:var(--bd);color:var(--tx)}
#xf-sh-role:empty{display:none}
#xf-sh-role.xf-r-task{background:#b3261e;color:#fff}
#xf-sheet.xf-strip #xf-sh-role{display:none}
body.xf:not(.xf-phone) #xf-sheet{position:static;grid-column:5;grid-row:1/3;width:auto;max-height:none;border-radius:6px;box-shadow:none;border-color:var(--bd);padding-top:12px}
body.xf:not(.xf-phone) #xf-grab{display:none}
body.xf:not(.xf-phone) #xo-pp,body.xf:not(.xf-phone) #xo-dv2{display:none!important}
/* field marks and Send */
#xf-marks{margin:0 0 8px}
#xf-marks[hidden]{display:none}
.xf-mrow{display:grid;grid-template-columns:.85fr 1fr 1.25fr 1fr;gap:6px}
#xf-marks .xf-mk{min-height:56px;padding:4px 1px;font-size:13px;font-weight:700;line-height:1.15}
#xf-marks .xf-mk[aria-pressed=true]{color:#fff;border-color:transparent}
#xf-marks .xf-mk-done[aria-pressed=true]{background:#17703a}
#xf-marks .xf-mk-notdone[aria-pressed=true]{background:#556071}
#xf-marks .xf-mk-constrained[aria-pressed=true]{background:#8a5200}
#xf-marks .xf-mk-question[aria-pressed=true]{background:#1a5fb4}
#xf-why{width:100%;min-height:48px;margin:8px 0 0;font:inherit;font-size:16px;color:var(--tx);background:var(--sf);border:1px solid var(--bs);border-radius:8px;padding:6px 8px}
#xf-why[hidden]{display:none}
#xf-mstat{margin:6px 0 4px;font-size:14px;color:var(--mu)}
#xf-more textarea{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:8px;border:1px solid var(--bs);border-radius:8px;resize:vertical}
.xf-nrow{display:flex;gap:8px;align-items:center;margin:6px 0}
.xf-photo-btn{position:relative;display:inline-flex;align-items:center;justify-content:center;min-height:44px;padding:6px 14px;border:1px solid var(--bs);border-radius:8px;background:var(--sf);cursor:pointer;font-size:16px;box-sizing:border-box}
.xf-photo-btn input{position:absolute;inset:-1px;width:calc(100% + 2px);height:calc(100% + 2px);opacity:0;cursor:pointer;font-size:0}
.xf-photo-btn:focus-within{outline:3px solid var(--ac);outline-offset:2px}
#xf-thumbs{display:flex;flex-wrap:wrap;gap:6px}
.xf-thumb{width:56px;height:56px;object-fit:cover;border-radius:6px;border:1px solid var(--bd)}
#xf-unsent{display:block;font-size:12px;font-weight:500;color:var(--wt)}
#xf-unsent:empty{display:none}
#xf-count{display:flex;flex-direction:column;align-items:flex-end;line-height:1.15;text-align:right}
#xf-top .xf-send.xf-attn{background:var(--ac);border-color:var(--ac);color:var(--oa)}
#xf-lf{padding:8px 12px 0}
#xf-lf .xf-filter{min-height:44px}
.xo-pin.xf-dim{opacity:.28}
tr.xf-dim{display:none}
.xo-pin .xf-badge circle{fill:#fff;stroke:#10151c;stroke-width:1.3}
.xo-pin .xf-badge text{font-size:12px;font-weight:700;text-anchor:middle;fill:#10151c}
.xo-pin:not([class*=xf-m-]) .xf-badge{display:none}
.xo-pin.xf-m-done .xf-badge circle{fill:#1e8e3e}.xo-pin.xf-m-done .xf-badge text{fill:#fff}
.xo-pin.xf-m-constrained .xf-badge circle{fill:#f0a500}
.xo-pin.xf-m-question .xf-badge circle{fill:#1a5fb4}.xo-pin.xf-m-question .xf-badge text{fill:#fff}
tr.xf-m-done td:nth-child(5)::after{content:" \\2713";color:var(--ot);font-weight:700}
tr.xf-m-constrained td:nth-child(5)::after{content:" \\2013";color:var(--wt);font-weight:700}
tr.xf-m-question td:nth-child(5)::after{content:" ?";color:var(--ac);font-weight:700}
#xf-send{position:fixed;z-index:60;left:50%;top:50%;transform:translate(-50%,-50%);width:min(440px,94vw);max-height:90vh;overflow:auto;background:var(--sf);border:1px solid var(--bs);border-radius:12px;box-shadow:0 8px 32px rgba(0,0,0,.4);padding:14px 16px;box-sizing:border-box}
#xf-send[hidden]{display:none}
#xf-send h2{margin:0 0 8px;font-size:18px}
#xf-send p{margin:0 0 10px;font-size:15px}
#xf-send .xf-fine{font-size:14px;color:var(--mu)}
#xf-send .xf-nm{display:flex;gap:8px;align-items:center;min-height:44px;font-size:15px}
#xf-send input[type=checkbox]{width:24px;height:24px}
#xf-send input[type=text]{width:100%;box-sizing:border-box;min-height:44px;font:inherit;font-size:16px;padding:6px 8px;border:1px solid var(--bs);border-radius:8px;margin:0 0 10px}
#xf-send button{font:inherit;min-height:48px;padding:6px 14px;border:1px solid var(--bs);border-radius:8px;background:var(--sf);cursor:pointer;color:var(--tx)}
#xf-send button:disabled{opacity:.5}
#xf-send .xf-srow{display:flex;flex-wrap:wrap;gap:8px}
#xf-send .xf-srow[hidden]{display:none}
#xf-send #xf-send-dl{background:var(--ac);border-color:var(--ac);color:var(--oa)}
@media print{#xf-top,#xf-tools,#xf-nav,#xf-sheet,.xf-fab{display:none}body.xf{height:auto;overflow:visible}}
`;
