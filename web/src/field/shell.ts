// The page shell of the field page (docs/design/field-export-review.md H1, H2, H7, H9, H14, H11).
// The page script builds the map, the table and the panel as one long document; the shell turns that into an app that never scrolls:
//   - a top bar (title, "7 of 20", menu) with the plan filling the rest of the screen; metadata, legend, privacy text, calibration and the
//     progress block live behind "About this file"; the table is the "List" (a column on a desktop, a sheet on a phone);
//   - controls float on the plan: one locate button with three states (show me, follow me, heading up) and Fit; messages are toasts;
//   - the selected issue is a bottom sheet (peek, half, full), on a landscape phone a column beside the plan;
//   - one Next bar (nav.ts).
// It moves the existing nodes (keeping their ids and listeners) and adds classes; CSS is in src/field/css.ts. No node is created from text.

import { $, button, el, media } from './dom';
import { mountNav } from './nav';
import type { NavBar } from './nav';
import { factsLines, gripDrag, gripTap, movedFar, readGroups } from './reader';
import type { CardState, PropGroup } from './reader';
import { plural } from './text';
import type { XoApi } from './xo';

/** A phone, or a window that narrow, or a phone on its side. The CSS keys on the classes this sets, not on the query. */
const PHONE_Q = '(max-width:900px), (max-height:500px) and (pointer:coarse)';
const LAND_Q = '(min-aspect-ratio:1/1) and (max-height:520px)';

export interface Shell {
  nav: NavBar;
  setCount(main: string, sub?: string): void;
  /** Put a control in the top bar, before the tools button. */
  addTop(node: HTMLElement): void;
  /** Put a control above the list. */
  addList(node: HTMLElement): void;
  /** Put the marks block where the selected issue's details are: the sheet, or the panel on a desktop. */
  placeMarks(root: HTMLElement): void;
  /** Pan the plan so that the issue is inside the stage. */
  reveal(n: number): void;
  phone(): boolean;
  /** Called when the sheet or the layout changes (marks re-read the selection). */
  onLayout(f: () => void): void;
}

type Ov = 'about' | null;

export function mountShell(xo: XoApi): Shell | null {
  const main = document.querySelector('main.xg') as HTMLElement | null;
  const map = $('xo-map');
  if (!main || !map) return null;
  const body = document.body;
  body.classList.add('xf');
  const title = (main.querySelector('h1')?.textContent || document.title).trim();
  const total = xo.pins.length;
  const layoutCbs: Array<() => void> = [];

  // ---- top bar: the title and one button, the tools behind it (⋯); the count, Send and the Plan / 3D switch (until the inset) join it
  const countEl = el('span', { id: 'xf-count', text: plural(total, 'issue'), attrs: { 'aria-live': 'polite' } });
  const dotsBtn = button('xf-dots', '⋯', 'More: where I am, update this walk and other tools', () => toggleTools());
  dotsBtn.setAttribute('aria-haspopup', 'true');
  dotsBtn.setAttribute('aria-expanded', 'false');
  const dotMark = el('span', { id: 'xf-dotmark', attrs: { 'aria-hidden': 'true', hidden: '' } });
  dotsBtn.append(dotMark);
  const aboutBtn = button('xf-about-btn', 'About this file', null, () => { toggleTools(false); openOv(body.classList.contains('xf-ov-about') ? null : 'about'); });
  const has3d = !!$('xo-c-3d');
  const viewSw = has3d
    ? el('div', { id: 'xf-view', attrs: { role: 'group', 'aria-label': 'Plan or 3D picture' } }, [
      button('xf-view-plan', 'Plan', null, () => setSurface('plan'), 'xf-seg'),
      button('xf-view-3d', '3D', null, () => setSurface('3d'), 'xf-seg'),
    ])
    : null;
  // the ⋯ button sits in the top bar; on a phone on its side (no top bar in Read mode) it moves into the header of the list or of the card
  const dotsAnchor = document.createComment('xf-dots');
  const top = el('header', { id: 'xf-top' }, [el('strong', { id: 'xf-title', text: title }), countEl, ...(viewSw ? [viewSw] : []), dotsAnchor, dotsBtn]);
  main.before(top);

  // ---- the tools (⋯): the one place for everything secondary. The page's own nodes are moved in, so their ids and listeners stay.
  const updSw = el('button', { id: 'xf-upd-sw', cls: 'xf-sw', attrs: { type: 'button', role: 'switch', 'aria-checked': 'false' } }, [el('span', { id: 'xf-upd-t', text: 'Update this walk' }), el('span', { cls: 'xf-swv', text: 'off' })]);
  const sunSw = el('button', { id: 'xf-sun-sw', cls: 'xf-sw', attrs: { type: 'button', role: 'switch', 'aria-checked': 'false' } }, [el('span', { text: 'High contrast (sun)' }), el('span', { cls: 'xf-swv', text: 'off' })]);
  const tools = el('div', { id: 'xf-tools', attrs: { role: 'dialog', 'aria-label': 'More', hidden: '' } });
  document.body.append(tools);
  function sectionHead(t: string): HTMLElement { return el('h3', { cls: 'xf-th', text: t }); }
  function toggleTools(open?: boolean): void {
    const o = open ?? tools.hidden;
    tools.hidden = !o;
    dotsBtn.setAttribute('aria-expanded', String(o));
    if (o) (tools.querySelector('button:not([hidden])') as HTMLElement | null)?.focus();
  }

  // ---- the list (the table) and "About this file". The list is the at-rest card of a phone (3 rows, drag up for all) and the left column of a desktop.
  const ovHead = (name: string, label: string): HTMLElement => el('div', { cls: 'xf-ovh' }, [el('strong', { text: label }), button(`xf-close-${name}`, 'Close', `Close ${label.toLowerCase()}`, () => openOv(null))]);
  let listFull = false;
  const lgrab = button('xf-lgrab', '', 'Show more or fewer issues', () => { if (lDragged) { lDragged = false; return; } setListFull(!listFull); }, 'xf-grab');
  let lDragged = false;
  const lHead = el('div', { id: 'xf-lhead' });
  const listBox = el('section', { id: 'xf-list', attrs: { 'aria-label': 'List of issues' } }, [lgrab, lHead]);
  const aboutBox = el('section', { id: 'xf-about', attrs: { 'aria-label': 'About this file' } }, [ovHead('about', 'About this file')]);
  const h2 = main.querySelector(':scope > h2');
  const tw = main.querySelector(':scope > .tw') as HTMLElement | null;
  if (h2) lHead.append(h2);
  if (tw) listBox.append(tw);
  for (const sel of [':scope > .xg-meta', ':scope > .xg-legend', ':scope > #xo-nav', ':scope > #xo-prog', ':scope > .xg-priv', ':scope > p.note']) {
    const n = main.querySelector(sel);
    if (n) aboutBox.append(n);
  }
  function setListFull(on: boolean): void {
    listFull = on;
    listBox.classList.toggle('xf-lfull', on);
    lgrab.setAttribute('aria-expanded', String(on));
    setSheetH();
  }
  function openOv(name: Ov): void {
    body.classList.remove('xf-ov-about');
    if (name) body.classList.add(`xf-ov-${name}`);
    toggleTools(false);
    if (name) ($(`xf-close-${name}`) as HTMLElement | null)?.focus();
    for (const f of layoutCbs) f();
  }
  const ovOpen = (): boolean => body.classList.contains('xf-ov-about');

  // ---- the stage: the layout block (plan, 3D, panel) or the bare map; the Next bar
  const lay = $('xo-lay');
  const stage = el('div', { id: 'xf-stage' });
  const stageOf = lay || map;
  stageOf.before(stage);
  stage.append(stageOf);
  // the menu of the long-press on a pin sits next to the map when there is no layout block
  const pinMenu = $('xo-nb-menu');
  if (pinMenu && !lay) stage.append(pinMenu);
  const shell: { nav: NavBar | null } = { nav: null };
  const sheet = el('section', { id: 'xf-sheet', attrs: { 'aria-label': 'Selected issue', hidden: '' } });
  const xfBody = el('div', { id: 'xf-body' }, [listBox, stage]);
  // the old bar goes above the body (a desktop keeps its buttons); the messages are toasts on a phone
  main.append(xfBody);
  document.body.append(aboutBox);

  // ---- the locate button (a control of the tools), three states: show me, follow me, heading up
  const locBtn = button('xf-loc', 'Locate', 'Show where I am', () => locate(), 'xf-tb');
  const click = (id: string): void => { ($(id) as HTMLElement | null)?.click(); };
  const stateOf = (): 'off' | 'show' | 'follow' | 'heading' => (!xo.locating() ? 'off' : xo.headingUp() ? 'heading' : xo.following() ? 'follow' : 'show');
  function locate(): void {
    const s = stateOf();
    if (s === 'off') click('xo-gps-btn');
    else if (s === 'show') click('xo-follow');
    else if (s === 'follow' && xo.hasCompass()) click('xo-hup');
    else { if (s === 'heading') click('xo-hup'); click('xo-gps-btn'); }
    paintLoc();
  }
  const LOC: Record<string, [string, string]> = {
    off: ['Locate', 'Show where I am'],
    show: ['Showing', 'Keep me in the middle of the plan'],
    follow: ['Following', 'Turn the plan the way I face'],
    heading: ['Heading up', 'Stop showing where I am'],
  };
  function paintLoc(): void {
    const s = stateOf();
    const [t, l] = LOC[s]!;
    locBtn.textContent = t;
    locBtn.setAttribute('aria-label', l);
    locBtn.setAttribute('data-state', s);
    locBtn.setAttribute('aria-pressed', String(s !== 'off'));
    body.classList.toggle('xf-locating', s !== 'off');
  }

  // ---- the card: the selected issue. Title, two lines of facts, the description in full, then Details (the old property groups, closed) and,
  // in Update mode, "Your update" (marks, note, photo). A grip toggles it to a strip; × clears the selection.
  let cardState: CardState = 'card';
  let lastSel: number | null = null;
  let dragged = false;
  let listScroll = 0;
  const grab = button('xf-grab', '', 'Show or hide the text of the issue', () => { if (dragged) { dragged = false; return; } setCard(gripTap(cardState)); }, 'xf-grab');
  const shT = el('strong', { id: 'xf-sh-t' });
  const shClose = button('xf-sh-x', '×', 'Back to the list of issues', () => xo.clear());
  const shSub = el('div', { id: 'xf-sh-sub' });
  const shSub2 = el('div', { id: 'xf-sh-sub2' });
  const shHint = el('p', { id: 'xf-sh-hint', text: 'Select an issue: click a pin or a row.' });
  const shDesc = el('div', { id: 'xf-sh-desc', attrs: { hidden: '' } });
  const shHost = el('div', { id: 'xf-marks-host' });
  const shBody = el('div', { id: 'xf-sh-body' });
  const details = el('details', { id: 'xf-details' }, [el('summary', { text: 'Details' }), shBody]);
  const shUpd = el('div', { id: 'xf-update' }, [el('h3', { id: 'xf-upd-h', text: 'Your update' }), shHost]);
  const links = el('div', { id: 'xf-sh-links' });
  const hereBtn = button('xf-here', 'I’m at this pin', 'The dot is off: I am standing at this pin', () => click('xo-here'), 'xf-tb');
  hereBtn.hidden = true;
  const shRow = el('div', { cls: 'xf-sh' }, [shT, shClose]);
  sheet.append(el('div', { cls: 'xf-shead' }, [grab, shRow]), shSub, shSub2, links, shHint, shDesc, details, shUpd);
  xfBody.append(sheet);
  // the card (an issue selected) or the list (none) is what the stage of a portrait phone gives its bottom to
  function setSheetH(): void {
    const portrait = body.classList.contains('xf-phone') && !body.classList.contains('xf-land');
    const box = !sheet.hidden ? sheet : body.classList.contains('xf-sel') ? null : listBox;
    body.style.setProperty('--sheet-h', portrait && box ? `${box.offsetHeight}px` : '0px');
  }
  if (typeof ResizeObserver !== 'undefined') { const ro = new ResizeObserver(setSheetH); ro.observe(sheet); ro.observe(listBox); }
  const ppBlock = $('xo-pp-c'), turn = $('xo-nav-turn');
  if (ppBlock) shBody.append(ppBlock);
  if (turn) links.append(turn);
  function setCard(s: CardState): void {
    cardState = s;
    paintSheet();
  }
  function rowText(n: number): string {
    const row = $(`xo-r${n}`) as HTMLTableRowElement | null;
    if (!row || row.cells.length < 3) return '';
    return [row.cells[1]!.textContent, row.cells[2]!.textContent].filter((x) => x).join(' · ');
  }
  // what the page script put in the properties block, read as text; the block itself stays below, behind Details
  function readProps(n: number): { lines: [string, string]; desc: string } {
    const c = $('xo-pp-c');
    const groups: PropGroup[] = [];
    if (c) {
      for (const d of Array.from(c.querySelectorAll(':scope > details.xo-g'))) {
        const title = (d.querySelector(':scope > summary')?.textContent || '').trim();
        const rows: Array<[string, string]> = [];
        d.querySelectorAll(':scope > dl > dt').forEach((dt) => rows.push([(dt.textContent || '').trim(), (dt.nextElementSibling?.textContent || '').trim()]));
        groups.push({ title, rows, text: d.querySelector(':scope > p')?.textContent || '' });
        d.classList.toggle('xf-dup', title === 'Description');
        d.classList.toggle('xf-pic', title === 'Picture');
      }
    }
    const r = readGroups(groups);
    return { lines: factsLines(r, rowText(n)), desc: r.desc };
  }
  function paintReader(): void {
    const n = xo.sel();
    if (n === null) { shT.textContent = ''; shSub.textContent = ''; shSub2.textContent = ''; shDesc.textContent = ''; shDesc.hidden = true; return; }
    const pin = xo.pins.find((p) => p.n === n);
    shT.textContent = `#${n} ${pin ? pin.t : ''}`;
    const r = readProps(n);
    shSub.textContent = r.lines[0];
    shSub2.textContent = r.lines[1];
    shDesc.textContent = r.desc;
    shDesc.hidden = !r.desc;
  }
  const ppc = $('xo-pp-c');
  if (ppc && typeof MutationObserver !== 'undefined') new MutationObserver(() => paintReader()).observe(ppc, { childList: true });
  function placeDots(): void {
    const side = body.classList.contains('xf-land') && !body.classList.contains('xf-upd');
    if (!side) { if (dotsBtn.parentElement !== top) dotsAnchor.after(dotsBtn); }
    else if (xo.sel() === null) { if (dotsBtn.parentElement !== lHead) lHead.append(dotsBtn); }
    else if (dotsBtn.parentElement !== shRow) shRow.insertBefore(dotsBtn, shClose);
  }
  // the card shows with an issue selected (a phone shows the list at rest); a desktop shows it as a column, with a hint at rest
  function paintSheet(): void {
    const n = xo.sel();
    const show = n !== null || !body.classList.contains('xf-phone');
    sheet.hidden = !show;
    body.classList.toggle('xf-sel', n !== null);
    sheet.className = `xf-${cardState}${n === null ? ' xf-none' : ''}`;
    setSheetH();
    body.classList.toggle('xf-sheet-on', show);
    grab.setAttribute('aria-expanded', String(cardState !== 'strip'));
    paintReader();
    placeDots();
    const f = xo.fix();
    hereBtn.hidden = !(n !== null && f && !f.far && f.acc > 15);
  }

  // ---- the Next bar
  const nav = mountNav(xo, (n) => reveal(n));
  shell.nav = nav;
  xfBody.append(nav.root);

  // ---- where things are, for this width
  // the stage ends where the card begins, so nothing of the plan is under it: a pin only has to be inside the stage
  function reveal(n: number): void {
    requestAnimationFrame(() => xo.reveal(n, 0, 0));
  }
  function setSurface(which: 'plan' | '3d'): void {
    const want3 = which === '3d';
    surfaceClass(which);
    const pressed = (id: string): boolean => $(id)?.getAttribute('aria-pressed') === 'true';
    if (want3) { if (!pressed('xo-t-3d')) click('xo-t-3d'); if (pressed('xo-t-plan')) click('xo-t-plan'); }
    else { if (!pressed('xo-t-plan')) click('xo-t-plan'); if (pressed('xo-t-3d')) click('xo-t-3d'); }
    paintView();
  }
  function paintView(): void {
    if (!viewSw) return;
    const three = $('xo-t-3d')?.getAttribute('aria-pressed') === 'true' && $('xo-t-plan')?.getAttribute('aria-pressed') !== 'true';
    $('xf-view-plan')?.setAttribute('aria-pressed', String(!three));
    $('xf-view-3d')?.setAttribute('aria-pressed', String(three));
  }
  // portrait phone: one picture at a time, by this class (the CSS hides the other); the page's own toggles are kept in step by clicks
  function surfaceClass(which: 'plan' | '3d'): void { body.classList.toggle('xf-s3d', which === '3d'); }
  const mq = media(PHONE_Q, () => applyMode());
  const ml = media(LAND_Q, () => applyMode());
  function placeMarks(root: HTMLElement | null): void {
    if (root) shHost.append(root);
  }
  function applyMode(): void {
    const phone = mq.matches();
    const land = phone && ml.matches();
    body.classList.toggle('xf-phone', phone);
    body.classList.toggle('xf-land', land);
    if (phone && has3d) { setSurface('plan'); if (document.readyState !== 'complete') window.addEventListener('load', () => { if (!body.classList.contains('xf-s3d')) setSurface('plan'); }, { once: true }); }
    else surfaceClass('plan');
    paintSheet();
    xo.refit();
    requestAnimationFrame(() => { if (xo.sel() === null) click('xo-fit'); });
    for (const f of layoutCbs) f();
  }

  // ---- Update mode (body.xf-upd): the marking workflow, off by default; the choice is kept per page, and #update on the link turns it on
  const canUpd = !!xo.page.marks;
  const updKey = `xf-upd/${xo.page.id}`;
  let unsent = '';
  let upd = false;
  try { upd = localStorage.getItem(updKey) === '1'; } catch { /* storage off */ }
  if (/#update$/.test(location.hash)) upd = true;
  if (!canUpd) upd = false;
  function paintUpd(): void {
    body.classList.toggle('xf-upd', upd);
    placeDots();
    updSw.setAttribute('aria-checked', String(upd));
    (updSw.lastChild as HTMLElement).textContent = upd ? 'on' : 'off';
    (updSw.firstChild as HTMLElement).textContent = unsent && !upd ? `Update this walk · ${unsent}` : 'Update this walk';
    dotMark.hidden = !(unsent && !upd);
    updSw.hidden = !canUpd;
  }
  function setUpd(on: boolean): void {
    upd = on;
    try { localStorage.setItem(updKey, on ? '1' : '0'); } catch { /* storage off */ }
    paintUpd();
    for (const f of layoutCbs) f();
  }
  updSw.addEventListener('click', () => setUpd(!upd));
  // a desktop keeps at least one of the plan and the 3D picture (the properties toggle is gone, so the page's own rule no longer holds)
  $('xo-hd')?.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest('button');
    const other = b?.id === 'xo-t-plan' ? 'xo-t-3d' : b?.id === 'xo-t-3d' ? 'xo-t-plan' : '';
    if (other && !body.classList.contains('xf-phone') && $(other) && $(other)!.getAttribute('aria-pressed') !== 'true') e.stopPropagation();
  }, true);
  window.addEventListener('hashchange', () => { if (canUpd && /#update$/.test(location.hash)) { upd = true; paintUpd(); for (const f of layoutCbs) f(); } });

  // ---- the sun switch: the page's own #xo-sun (it comes after this script) stays in the DOM, hidden; this row clicks it
  const sunBtn = (): HTMLElement | null => $('xo-sun');
  function paintSun(): void {
    const on = sunBtn()?.getAttribute('aria-pressed') === 'true';
    sunSw.setAttribute('aria-checked', String(on));
    (sunSw.lastChild as HTMLElement).textContent = on ? 'on' : 'off';
  }
  sunSw.addEventListener('click', () => { sunBtn()?.click(); paintSun(); });
  const watchSun = (): void => { const b = sunBtn(); sunSw.hidden = !b; if (b && typeof MutationObserver !== 'undefined') new MutationObserver(paintSun).observe(b, { attributes: true, attributeFilter: ['aria-pressed'] }); paintSun(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', watchSun); else watchSun();

  // ---- fill the tools
  for (const n of [updSw, sectionHead('Where am I'), locBtn, main.querySelector(':scope > .xg-bar'), main.querySelector(':scope > #xo-nb'), hereBtn, sunSw, $('xo-hd'), $('xo-nav-dir'), aboutBtn]) if (n) tools.append(n);
  const dirLink = $('xo-nav-dir');
  if (dirLink) dirLink.textContent = 'Open in Maps (online)';
  paintUpd();

  // ---- events
  xo.on(() => {
    paintLoc();
    const n = xo.sel();
    if (n !== lastSel) {
      if (lastSel === null && tw) listScroll = tw.scrollTop;
      lastSel = n;
      if (cardState !== 'card') cardState = 'card';
      if (n !== null) { details.open = false; reveal(n); }
    }
    paintSheet();
    if (n === null && tw && tw.scrollTop !== listScroll) tw.scrollTop = listScroll;
    paintView();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { if (!tools.hidden) { toggleTools(false); dotsBtn.focus(); } else if (ovOpen()) openOv(null); } });
  document.addEventListener('pointerdown', (e) => { if (!tools.hidden && !(e.target as HTMLElement).closest('#xf-tools,#xf-dots')) toggleTools(false); }, true);
  // a drag on the grip: up opens the card, down makes it a strip
  let g: { y: number } | null = null;
  grab.addEventListener('pointerdown', (e) => { g = { y: e.clientY }; });
  grab.addEventListener('pointerup', (e) => {
    if (!g) return;
    const to = gripDrag(cardState, e.clientY - g.y);
    g = null;
    if (to) { dragged = true; setCard(to); }
  });
  let lg: { y: number } | null = null;
  lgrab.addEventListener('pointerdown', (e) => { lg = { y: e.clientY }; });
  lgrab.addEventListener('pointerup', (e) => {
    if (!lg) return;
    const dy = e.clientY - lg.y;
    lg = null;
    if (Math.abs(dy) >= 24) { lDragged = true; setListFull(dy < 0); }
  });
  applyMode();
  requestAnimationFrame(() => click('xo-fit'));
  // the plan keeps filling its stage when the card or the window changes it, until the person has zoomed or panned it; the selected pin stays inside
  const mapEl = document.getElementById('xo-map');
  if (mapEl && typeof ResizeObserver !== 'undefined') {
    let touched = false, w0 = mapEl.clientWidth, h0 = mapEl.clientHeight, down: [number, number] | null = null, timer = 0;
    mapEl.addEventListener('wheel', () => { touched = true; }, { passive: true });
    mapEl.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; }, { passive: true });
    mapEl.addEventListener('pointermove', (e) => { if (e.buttons && down && movedFar(down[0], down[1], e.clientX, e.clientY)) touched = true; }, { passive: true });
    new ResizeObserver(() => {
      const w = mapEl.clientWidth, h = mapEl.clientHeight;
      if (w < 40 || h < 40 || (Math.abs(w - w0) <= 20 && Math.abs(h - h0) <= 20)) return;
      w0 = w; h0 = h;
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (!touched) click('xo-fit');
        const n = xo.sel();
        if (n !== null) xo.reveal(n, 0, 0);
      }, 100);
    }).observe(mapEl);
  }
  paintLoc();
  paintView();
  return {
    nav,
    setCount: (t, sub) => { countEl.textContent = ''; countEl.append(el('span', { text: t }), el('span', { id: 'xf-unsent', text: sub ?? '' })); unsent = sub ?? ''; paintUpd(); },
    addTop: (n) => { top.insertBefore(n, dotsAnchor); },
    addList: (n) => { lHead.append(n); },
    placeMarks,
    reveal,
    phone: () => body.classList.contains('xf-phone'),
    onLayout: (f) => { layoutCbs.push(f); },
  };
}
