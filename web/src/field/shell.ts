// The page shell of the field page (docs/design/field-export-review.md H1, H2, H7, H9, H14, H11).
// The page script builds the map, the table and the panel as one long document; the shell turns that into an app that never scrolls:
//   - a top bar (title, "7 of 20", menu) with the plan filling the rest of the screen; metadata, legend, privacy text, calibration and the
//     progress block live behind "About this file"; the table is the "List" (a column on a desktop, a sheet on a phone);
//   - controls float on the plan: one locate button with three states (show me, follow me, heading up) and Fit; messages are toasts;
//   - the selected issue is a bottom sheet (peek, half, full), on a landscape phone a column beside the plan;
//   - one Next bar (nav.ts).
// It moves the existing nodes (keeping their ids and listeners) and adds classes; CSS is in src/field/css.ts. No node is created from text.

import { $, Movable, button, el, media } from './dom';
import { mountNav } from './nav';
import type { NavBar } from './nav';
import { metaLine, moreControl, readGroups } from './reader';
import type { PropGroup } from './reader';
import { plural } from './text';
import type { XoApi } from './xo';

/** A phone, or a window that narrow, or a phone on its side. The CSS keys on the classes this sets, not on the query. */
const PHONE_Q = '(max-width:900px), (max-height:500px) and (pointer:coarse)';
const LAND_Q = '(min-aspect-ratio:1/1) and (max-height:520px)';

export interface Shell {
  nav: NavBar;
  setCount(main: string, sub?: string): void;
  /** Put a control in the top bar, before the menu. */
  addTop(node: HTMLElement): void;
  /** Put a control above the list. */
  addList(node: HTMLElement): void;
  /** Put the marks block where the selected issue's details are: the sheet, or the panel on a desktop. */
  placeMarks(root: HTMLElement): void;
  /** Pan the plan so that the issue is not under the sheet. */
  reveal(n: number): void;
  phone(): boolean;
  /** Called when the sheet or the layout changes (marks re-read the selection). */
  onLayout(f: () => void): void;
}

type Ov = 'list' | 'about' | null;
type SheetState = 'peek' | 'half' | 'full';

export function mountShell(xo: XoApi): Shell | null {
  const main = document.querySelector('main.xg') as HTMLElement | null;
  const map = $('xo-map');
  if (!main || !map) return null;
  const body = document.body;
  body.classList.add('xf');
  const title = (main.querySelector('h1')?.textContent || document.title).trim();
  const total = xo.pins.length;
  const layoutCbs: Array<() => void> = [];

  // ---- top bar and the menu behind it
  const countEl = el('span', { id: 'xf-count', text: plural(total, 'issue'), attrs: { 'aria-live': 'polite' } });
  const menuBtn = button('xf-menu-btn', 'Menu', 'Menu: the list of issues and about this file', () => toggleMenu());
  menuBtn.setAttribute('aria-haspopup', 'true');
  menuBtn.setAttribute('aria-expanded', 'false');
  const aboutBtn = button('xf-about-btn', 'About this file', null, () => openOv(body.classList.contains('xf-ov-about') ? null : 'about'));
  const has3d = !!$('xo-c-3d');
  const viewSw = has3d
    ? el('div', { id: 'xf-view', attrs: { role: 'group', 'aria-label': 'Plan or 3D picture' } }, [
      button('xf-view-plan', 'Plan', null, () => setSurface('plan'), 'xf-seg'),
      button('xf-view-3d', '3D', null, () => setSurface('3d'), 'xf-seg'),
    ])
    : null;
  const top = el('header', { id: 'xf-top' }, [el('strong', { id: 'xf-title', text: title }), countEl, ...(viewSw ? [viewSw] : []), aboutBtn, menuBtn]);
  const menu = el('div', { id: 'xf-menu', attrs: { role: 'menu', hidden: '' } }, [
    button('xf-menu-list', 'List of issues', null, () => { toggleMenu(false); openOv('list'); }),
    button('xf-menu-about', 'About this file', null, () => { toggleMenu(false); openOv('about'); }),
  ]);
  main.before(top, menu);

  function toggleMenu(open?: boolean): void {
    const o = open ?? menu.hidden;
    menu.hidden = !o;
    menuBtn.setAttribute('aria-expanded', String(o));
  }

  // ---- the list (the table) and "About this file"
  const ovHead = (name: string, label: string): HTMLElement => el('div', { cls: 'xf-ovh' }, [el('strong', { text: label }), button(`xf-close-${name}`, 'Close', `Close ${label.toLowerCase()}`, () => openOv(null))]);
  const listBox = el('section', { id: 'xf-list', attrs: { 'aria-label': 'List of issues' } }, [ovHead('list', 'List')]);
  const aboutBox = el('section', { id: 'xf-about', attrs: { 'aria-label': 'About this file' } }, [ovHead('about', 'About this file')]);
  const h2 = main.querySelector(':scope > h2');
  const tw = main.querySelector(':scope > .tw');
  if (h2) listBox.append(h2);
  if (tw) listBox.append(tw);
  for (const sel of [':scope > .xg-meta', ':scope > .xg-legend', ':scope > #xo-nav', ':scope > #xo-prog', ':scope > .xg-priv', ':scope > p.note']) {
    const n = main.querySelector(sel);
    if (n) aboutBox.append(n);
  }
  function openOv(name: Ov): void {
    body.classList.remove('xf-ov-list', 'xf-ov-about');
    if (name) body.classList.add(`xf-ov-${name}`);
    toggleMenu(false);
    if (name) ($(`xf-close-${name}`) as HTMLElement | null)?.focus();
    for (const f of layoutCbs) f();
  }
  const ovOpen = (): boolean => body.classList.contains('xf-ov-list') || body.classList.contains('xf-ov-about');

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

  // ---- floating controls on the plan
  const locBtn = button('xf-loc', 'Locate', 'Show where I am', () => locate(), 'xf-fabb');
  const fitBtn = button('xf-fit', 'Fit', 'Fit the plan', () => click('xo-fit'), 'xf-fabb');
  map.append(el('div', { cls: 'xf-fab', id: 'xf-fab' }, [fitBtn, locBtn]));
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
  }

  // ---- the sheet: the selected issue
  let sheetState: SheetState = 'peek';
  let dismissed = false;
  let lastSel: number | null = null;
  let dragged = false;
  const grab = button('xf-grab', '', 'Expand or collapse the issue sheet', () => { if (dragged) { dragged = false; return; } setSheet(sheetState === 'peek' ? 'half' : sheetState === 'half' ? 'full' : 'peek'); }, 'xf-grab');
  const shT = el('strong', { id: 'xf-sh-t' });
  const shClose = button('xf-sh-x', 'Close', 'Close the issue sheet', () => { dismissed = true; paintSheet(); });
  const moreBtn = button('xf-sh-more', 'More ▲', null, () => setSheet(moreControl(sheetState).next), 'xf-more-btn');
  moreBtn.setAttribute('aria-expanded', 'false');
  const shSub = el('div', { id: 'xf-sh-sub' });
  // the description is read first: a tap on its excerpt in the peek opens the half sheet
  const shDesc = el('div', { id: 'xf-sh-desc', attrs: { hidden: '' } });
  shDesc.addEventListener('click', () => { if (sheetState === 'peek' && !body.classList.contains('xf-land')) setSheet('half'); });
  const shHost = el('div', { id: 'xf-marks-host' });
  const shBody = el('div', { id: 'xf-sh-body' });
  const hereBtn = button('xf-here', 'I’m at this pin', 'The dot is off: I am standing at this pin', () => click('xo-here'), 'xf-here');
  hereBtn.hidden = true;
  const links = el('div', { id: 'xf-sh-links' }, [hereBtn]);
  shBody.append(links);
  sheet.append(el('div', { cls: 'xf-shead' }, [grab, el('div', { cls: 'xf-sh' }, [shT, moreBtn, shClose])]), shSub, shDesc, shHost, shBody);
  document.body.append(sheet);
  const setSheetH = (): void => { const portrait = body.classList.contains('xf-phone') && !body.classList.contains('xf-land'); body.style.setProperty('--sheet-h', !sheet.hidden && portrait ? `${sheet.offsetHeight}px` : '0px'); };
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(setSheetH).observe(sheet);
  const movables: Movable[] = [];
  const mv = (id: string): Movable | null => { const n = $(id); if (!n) return null; const m = new Movable(n); movables.push(m); return m; };
  const mvContent = mv('xo-pp-c');
  const mvTurn = mv('xo-nav-turn');
  const mvDir = mv('xo-nav-dir');
  const dirLink = $('xo-nav-dir');
  if (dirLink) dirLink.textContent = 'Open in Maps (online)';
  function setSheet(s: SheetState): void {
    sheetState = s;
    paintSheet();
  }
  function rowText(n: number): string {
    const row = $(`xo-r${n}`) as HTMLTableRowElement | null;
    if (!row || row.cells.length < 3) return '';
    return [row.cells[1]!.textContent, row.cells[2]!.textContent].filter((x) => x).join(' · ');
  }
  // what the page script put in the properties block, read as text: the meta line and the description (the block itself stays below, as the details)
  function readProps(): { meta: string; desc: string } {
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
    const n = xo.sel();
    return { meta: metaLine(r, n === null ? '' : rowText(n)), desc: r.desc };
  }
  function paintReader(): void {
    const n = xo.sel();
    if (n === null) { shSub.textContent = 'Tap a pin on the plan, or use Next.'; shDesc.textContent = ''; shDesc.hidden = true; return; }
    const r = readProps();
    shSub.textContent = r.meta;
    shDesc.textContent = r.desc;
    shDesc.hidden = !r.desc;
    shDesc.classList.toggle('xf-tap', sheetState === 'peek');
  }
  const ppc = $('xo-pp-c');
  if (ppc && typeof MutationObserver !== 'undefined') new MutationObserver(() => paintReader()).observe(ppc, { childList: true });
  function paintSheet(): void {
    const n = xo.sel();
    const land = body.classList.contains('xf-land');
    const show = body.classList.contains('xf-sheet') && ((n !== null && !dismissed) || land);
    sheet.hidden = !show;
    sheet.className = `xf-${sheetState}`;
    setSheetH();
    body.classList.toggle('xf-sheet-on', show);
    grab.setAttribute('aria-expanded', String(sheetState !== 'peek'));
    const mc = moreControl(sheetState);
    moreBtn.textContent = mc.label;
    moreBtn.setAttribute('aria-expanded', String(sheetState !== 'peek'));
    moreBtn.setAttribute('aria-label', sheetState === 'peek' ? 'More: open the issue sheet' : sheetState === 'half' ? 'More: open the sheet to full height' : 'Less: close the sheet to a strip');
    paintReader();
    if (n === null) { shT.textContent = 'No issue selected'; hereBtn.hidden = true; return; }
    const pin = xo.pins.find((p) => p.n === n);
    shT.textContent = `#${n} ${pin ? pin.t : ''}`;
    const f = xo.fix();
    hereBtn.hidden = !(f && !f.far && f.acc > 15);
  }

  // ---- the Next bar
  const nav = mountNav(xo, (n) => reveal(n));
  shell.nav = nav;
  xfBody.append(nav.root);

  // ---- where things are, for this width
  let sheetMode = false;
  let marks: HTMLElement | null = null;
  function reveal(n: number): void {
    requestAnimationFrame(() => {
      const portrait = body.classList.contains('xf-phone') && !body.classList.contains('xf-land');
      const covered = portrait && !sheet.hidden ? sheet.offsetHeight : 0;
      xo.reveal(n, 0, covered);
    });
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
  const panel = $('xo-pp');
  const mq = media(PHONE_Q, () => applyMode());
  const ml = media(LAND_Q, () => applyMode());
  function placeMarks(root: HTMLElement | null): void {
    if (!root) return;
    marks = root;
    if (sheetMode) shHost.append(root);
    else {
      const pb = panel?.querySelector('.xo-pb');
      const after = pb?.querySelector('.xo-ph');
      if (pb && after) after.after(root);
    }
  }
  function applyMode(): void {
    const phone = mq.matches();
    const land = phone && ml.matches();
    body.classList.toggle('xf-phone', phone);
    body.classList.toggle('xf-land', land);
    sheetMode = phone || !panel;
    body.classList.toggle('xf-sheet', sheetMode);
    if (sheetMode) { mvContent?.to(shBody); mvTurn?.to(links, links.firstChild); mvDir?.to(links, links.firstChild); }
    else for (const m of movables) m.home();
    if (marks) placeMarks(marks);
    if (phone && has3d) { setSurface('plan'); if (document.readyState !== 'complete') window.addEventListener('load', () => { if (!body.classList.contains('xf-s3d')) setSurface('plan'); }, { once: true }); }
    else surfaceClass('plan');
    paintSheet();
    xo.refit();
    requestAnimationFrame(() => { if (xo.sel() === null) click('xo-fit'); });
    for (const f of layoutCbs) f();
  }

  // ---- events
  xo.on(() => {
    paintLoc();
    const n = xo.sel();
    if (n !== lastSel) { lastSel = n; dismissed = false; sheetState = sheetState === 'full' ? 'half' : sheetState; if (n !== null) reveal(n); }
    paintSheet();
    paintView();
  });
  const tbody = document.querySelector('#xo-table tbody');
  tbody?.addEventListener('click', (e) => {
    const r = (e.target as HTMLElement).closest('tr');
    if (!r || (e.target as HTMLElement).closest('a')) return;
    if (body.classList.contains('xf-phone') && ovOpen()) { openOv(null); const n = Number(r.getAttribute('data-n')); if (xo.sel() === n) reveal(n); }
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') { if (!menu.hidden) toggleMenu(false); else if (ovOpen()) openOv(null); } });
  document.addEventListener('pointerdown', (e) => { if (!menu.hidden && !(e.target as HTMLElement).closest('#xf-menu,#xf-menu-btn')) toggleMenu(false); }, true);
  // a drag on the grip: up opens the sheet, down closes it
  let g: { y: number } | null = null;
  grab.addEventListener('pointerdown', (e) => { g = { y: e.clientY }; });
  grab.addEventListener('pointerup', (e) => {
    if (!g) return;
    const dy = e.clientY - g.y;
    g = null;
    if (dy < -24) { dragged = true; setSheet(sheetState === 'peek' ? 'half' : 'full'); }
    else if (dy > 24) { dragged = true; setSheet(sheetState === 'full' ? 'half' : 'peek'); }
  });
  applyMode();
  requestAnimationFrame(() => click('xo-fit'));
  // the plan keeps filling its stage when the properties column opens or closes, until the person has zoomed or panned it
  const mapEl = document.getElementById('xo-map');
  if (mapEl && typeof ResizeObserver !== 'undefined') {
    let touched = false, w0 = mapEl.clientWidth, h0 = mapEl.clientHeight;
    mapEl.addEventListener('wheel', () => { touched = true; }, { passive: true });
    mapEl.addEventListener('pointermove', (e) => { if (e.buttons) touched = true; }, { passive: true });
    new ResizeObserver(() => {
      const w = mapEl.clientWidth, h = mapEl.clientHeight;
      if (!touched && (Math.abs(w - w0) > 20 || Math.abs(h - h0) > 20)) requestAnimationFrame(() => click('xo-fit'));
      w0 = w; h0 = h;
    }).observe(mapEl);
  }
  paintLoc();
  paintView();
  return {
    nav,
    setCount: (t, sub) => { countEl.textContent = ''; countEl.append(el('span', { text: t }), el('span', { id: 'xf-unsent', text: sub ?? '' })); },
    addTop: (n) => { top.insertBefore(n, aboutBtn); },
    addList: (n) => { listBox.insertBefore(n, listBox.children[1] ?? null); },
    placeMarks,
    reveal,
    phone: () => body.classList.contains('xf-phone'),
    onLayout: (f) => { layoutCbs.push(f); },
  };
}
