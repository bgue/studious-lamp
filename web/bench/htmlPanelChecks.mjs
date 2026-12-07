// Shared by smoke-issue-overhead.mjs and smoke-issue-split.mjs: the browser checks of an exported issue HTML page (file://, no network):
// the properties panel (a click on a pin of the plan or of the 3D picture opens it with the right number, groups collapse, Escape and the
// edge tab, Previous and Next in the table's order, keys), the layout bar (hide the 3D pane, at least one pane stays), the dividers (drag),
// the layout kept in localStorage over a reload, the page without storage, and the phone (stacked panes, the panel a bottom sheet).
// Usage: await htmlPanelChecks({ browser, file, check, errors, has3d, shotsDir, desktopShot, phoneShot, label })
//   file: the absolute path of the exported page. desktopShot / phoneShot: file names for the screenshots (in shotsDir), or omitted.

import { join } from 'node:path';

export async function htmlPanelChecks({ browser, file, check, errors, has3d, shotsDir, desktopShot, phoneShot, label = 'page' }) {
  const L = (s) => `${label}: ${s}`;
  const url = `file://${file}`;
  const ctx = await browser.newContext({ viewport: { width: 1300, height: 900 } });
  const p = await ctx.newPage();
  p.on('console', (m) => { if (m.type() === 'error') errors.push(`[${label}] ${m.text()}`); });
  p.on('pageerror', (e) => errors.push(`[${label} pageerror] ${e.message}`));
  await p.goto(url);
  await p.waitForSelector('#xo-pp', { state: 'attached' });
  const ppState = () => p.evaluate(() => {
    const pp = document.getElementById('xo-pp');
    const r = pp.getBoundingClientRect();
    return { open: pp.classList.contains('open'), w: Math.round(r.width), head: document.getElementById('xo-pp-h').textContent, groups: document.querySelectorAll('#xo-pp-c details').length };
  });
  const box = (sel) => p.evaluate((s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, hidden: e.hidden || r.width === 0 }; }, sel);
  const rowsOrder = () => p.evaluate(() => [...document.querySelectorAll('#xo-table tbody tr')].map((r) => Number(r.dataset.n)));
  const selected = () => p.evaluate(() => { const s = document.querySelector('.xo-pin.sel'); return s ? Number(s.dataset.n) : null; });
  const drag = async (sel, dx) => {
    const b = await box(sel);
    const x = b.x + b.w / 2;
    const y = b.y + Math.min(b.h / 2, 120);
    await p.mouse.move(x, y);
    await p.mouse.down();
    await p.mouse.move(x + dx, y, { steps: 8 });
    await p.mouse.up();
    await p.waitForTimeout(150);
  };

  // the start: the default is closed, an edge tab, nothing selected
  const s0 = await ppState();
  const tab0 = await box('#xo-pp-tab');
  check(L('the panel starts collapsed to a thin edge tab'), !s0.open && tab0 && tab0.w < 40 && tab0.w > 10, JSON.stringify({ s0, tab: tab0 }));
  const labels = await p.evaluate(() => [...document.querySelectorAll('#xo-hd button, #xo-pp button, [role=separator]')].filter((e) => !(e.getAttribute('aria-label') || e.textContent.trim())).length);
  check(L('every control of the layout bar and the panel has a label'), labels === 0, String(labels));

  // a pin of the plan opens the panel with that issue
  const order = await rowsOrder();
  const n1 = order[Math.min(2, order.length - 1)];
  const title1 = await p.evaluate((n) => document.getElementById(`xo-r${n}`).cells[4].textContent, n1);
  await p.dispatchEvent(`#xo-p${n1}`, 'click');
  await p.waitForTimeout(250);
  const s1 = await ppState();
  const num1 = await p.evaluate(() => [...document.querySelectorAll('#xo-pp-c dt')].find((t) => t.textContent === 'Number')?.nextSibling?.textContent);
  check(L('a click on a pin of the plan opens the panel with that number and title'), s1.open && s1.head.startsWith(`#${n1} `) && s1.head.includes(title1) && num1 === `#${n1}`, JSON.stringify({ s1, num1, n1, title1 }));
  check(L('the panel is about 300 px wide and shows groups'), Math.abs(s1.w - 300) <= 2 && s1.groups >= 2, `${s1.w} px, ${s1.groups} groups`);
  const kinds = await p.evaluate(() => [...document.querySelectorAll('#xo-pp-c summary')].map((s) => s.textContent));
  check(L('the groups are the issue, its place, dates and property sets'), ['Issue', 'Place'].every((k) => kinds.includes(k)), kinds.join(', '));
  const fill = await p.evaluate((three) => {
    const lay = document.getElementById('xo-lay').getBoundingClientRect();
    const r = (sel) => document.querySelector(sel)?.getBoundingClientRect();
    const pm = r('#xo-pmap');
    const sh = three ? r('#xo-shot') : null;
    const dv = r('#xo-dv2');
    return { lay: Math.round(lay.height), vh: innerHeight, plan: Math.round(pm?.height ?? 0), shot: sh ? Math.round(sh.height) : null, dv: Math.round(dv?.height ?? 0) };
  }, has3d);
  check(L('the visible panes share one height (the viewport minus the bar) and the plan fills its pane'), fill.lay >= 480 && fill.lay <= fill.vh && fill.plan > fill.lay - 150 && fill.dv >= fill.lay - 2 && (fill.shot === null || fill.shot >= fill.lay - 2), JSON.stringify(fill));
  if (desktopShot) {
    if (has3d) await p.waitForSelector('#xo-3dsvg .xo-q', { state: 'attached' });
    await p.evaluate(() => window.scrollTo(0, 0));
    await p.waitForTimeout(250);
    await p.screenshot({ path: join(shotsDir, desktopShot) });
  }

  // a group collapses, and stays collapsed for the next issue
  await p.click('#xo-pp-c summary');
  const collapsed = await p.evaluate(() => document.querySelector('#xo-pp-c details').open);
  await p.click('#xo-pp-next');
  const after = await p.evaluate(() => ({ open: document.querySelector('#xo-pp-c details').open, head: document.getElementById('xo-pp-h').textContent }));
  check(L('a group collapses and stays collapsed on the next issue'), collapsed === false && after.open === false, JSON.stringify(after));
  await p.click('#xo-pp-c summary');

  // Previous and Next follow the table's sort order
  const nA = await selected();
  check(L('Next goes to the next row of the table'), nA === order[(order.indexOf(n1) + 1) % order.length], `${n1} -> ${nA}`);
  await p.click('#xo-table th:nth-child(5) button');
  await p.click('#xo-table th:nth-child(5) button'); // descending by title
  const sorted = await rowsOrder();
  await p.keyboard.press('ArrowRight');
  const nB = await selected();
  const at = sorted.indexOf(nA);
  check(L('after sorting, the right arrow follows the sorted table'), nB === sorted[(at + 1) % sorted.length] && sorted.join() !== order.join(), `${nA} -> ${nB}, sorted ${sorted.slice(0, 4)}`);
  await p.keyboard.press('[');
  check(L('[ goes back one row'), (await selected()) === nA);
  await p.keyboard.press(']');
  check(L('] goes forward one row'), (await selected()) === nB);

  // a pin of the 3D picture
  let sel3 = await selected();
  if (has3d) {
    const n3 = (await p.evaluate(() => [...document.querySelectorAll('#xo-3dsvg .xo-q')].map((q) => Number(q.dataset.n)))).find((n) => n !== nB);
    await p.dispatchEvent(`#xo-q${n3}`, 'click');
    await p.waitForTimeout(250);
    const s3 = await ppState();
    check(L('a click on a pin of the 3D picture opens the panel with that issue'), s3.open && s3.head.startsWith(`#${n3} `), JSON.stringify({ n3, s3 }));
    sel3 = n3;
    const pic = await p.evaluate(() => [...document.querySelectorAll('#xo-pp-c summary')].map((s) => s.textContent).includes('Picture') ? document.querySelector('#xo-pp-c img')?.getAttribute('src')?.slice(0, 10) : null);
    console.log(`INFO ${label}: the panel shows the issue's own picture: ${pic ? 'yes' : 'no (only the area picture exists for it)'}`);
  }

  // a table row opens it too
  const rowN = order.find((n) => n !== sel3) ?? order[0];
  await p.click(`#xo-r${rowN}`);
  await p.waitForTimeout(150);
  const sr = await ppState();
  check(L('a click on a table row selects that issue in the panel'), sr.head.startsWith(`#${rowN} `), sr.head);

  // Escape, the Close button and the edge tab
  await p.keyboard.press('Escape');
  const se = await ppState();
  check(L('Escape closes the panel to its edge tab'), !se.open && se.w < 40, JSON.stringify(se));
  await p.click('#xo-pp-tab');
  check(L('the edge tab opens it again'), (await ppState()).open);
  await p.click('#xo-pp-x');
  const sx = await ppState();
  check(L('the Close button collapses it'), !sx.open && sx.w < 40);
  await p.click('#xo-t-pp');
  check(L('the Properties toggle of the layout bar opens it'), (await ppState()).open);

  // the divider between the panes and the panel
  const w0 = (await ppState()).w;
  await drag('#xo-dv2', -110);
  const w1 = (await ppState()).w;
  await drag('#xo-dv2', -400);
  const w2 = (await ppState()).w;
  await drag('#xo-dv2', 700);
  const w3 = (await ppState()).w;
  check(L('dragging the panel divider resizes the panel within 240 and 480 px'), w1 > w0 + 60 && w2 === 480 && w3 === 240, `${w0} -> ${w1} -> ${w2} (max) -> ${w3} (min)`);
  await drag('#xo-dv2', 70);

  // the divider between the plan and the 3D picture, hiding a pane
  let planW0 = 0;
  let planW1 = 0;
  if (has3d) {
    planW0 = (await box('#xo-c-plan')).w;
    await drag('#xo-dv1', 90);
    planW1 = (await box('#xo-c-plan')).w;
    check(L('dragging the divider between the plan and the 3D picture moves it'), planW1 > planW0 + 50, `${planW0.toFixed(0)} -> ${planW1.toFixed(0)}`);
    await p.click('#xo-t-3d');
    const hid = await p.evaluate(() => ({ c3: document.getElementById('xo-c-3d').hidden, dv1: document.getElementById('xo-dv1').hidden, pressed: document.getElementById('xo-t-3d').getAttribute('aria-pressed') }));
    const planFull = (await box('#xo-c-plan')).w;
    check(L('the layout bar hides the 3D pane and the plan takes its room'), hid.c3 && hid.dv1 && hid.pressed === 'false' && planFull > planW1 + 100, JSON.stringify({ hid, planFull }));
  }
  // at least one pane stays: with the panel hidden too, the only visible pane cannot be hidden
  await p.click('#xo-t-pp');
  const lastOff = await p.evaluate(() => document.getElementById('xo-t-plan').disabled);
  check(L('the last visible pane cannot be hidden'), lastOff === true, String(lastOff));
  await p.click('#xo-t-pp');

  // the layout is remembered over a reload
  const before = await p.evaluate(() => ({ pp: document.getElementById('xo-pp').classList.contains('open'), w: Math.round(document.getElementById('xo-pp').getBoundingClientRect().width), c3: document.getElementById('xo-c-3d')?.hidden ?? null, stored: Object.keys(localStorage).some((k) => k.startsWith('xo-layout/')) }));
  await p.reload();
  await p.waitForSelector('#xo-pp', { state: 'attached' });
  const afterReload = await p.evaluate(() => ({ pp: document.getElementById('xo-pp').classList.contains('open'), w: Math.round(document.getElementById('xo-pp').getBoundingClientRect().width), c3: document.getElementById('xo-c-3d')?.hidden ?? null }));
  check(L('the layout (panel state and width, hidden pane) is kept in this browser over a reload'), before.stored && before.pp === afterReload.pp && Math.abs(before.w - afterReload.w) <= 1 && before.c3 === afterReload.c3, JSON.stringify({ before, afterReload }));
  await p.click('#xo-t-reset');
  const reset = await p.evaluate(() => ({ pp: document.getElementById('xo-pp').classList.contains('open'), c3: document.getElementById('xo-c-3d')?.hidden ?? null, w: Math.round(document.getElementById('xo-pp').getBoundingClientRect().width) }));
  check(L('Reset brings back the starting layout'), !reset.pp && (reset.c3 === null || reset.c3 === false), JSON.stringify(reset));
  await ctx.close();

  // no storage at all: the page still works
  const ns = await browser.newContext({ viewport: { width: 1300, height: 900 } });
  await ns.addInitScript(() => {
    for (const k of ['localStorage', 'sessionStorage']) Object.defineProperty(window, k, { get() { throw new DOMException('denied', 'SecurityError'); } });
  });
  const np = await ns.newPage();
  np.on('pageerror', (e) => errors.push(`[${label} no storage] ${e.message}`));
  await np.goto(url);
  await np.dispatchEvent(`#xo-p${n1}`, 'click');
  await np.waitForTimeout(200);
  await np.click('#xo-pp-c summary');
  await np.keyboard.press('Escape');
  const nst = await np.evaluate(() => ({ open: document.getElementById('xo-pp').classList.contains('open'), head: document.getElementById('xo-pp-h').textContent }));
  check(L('without localStorage the page and the panel still work'), !nst.open && nst.head.startsWith(`#${n1} `), JSON.stringify(nst));
  await ns.close();

  // the phone: panes stacked, the panel a bottom sheet
  const pc = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const pp = await pc.newPage();
  pp.on('pageerror', (e) => errors.push(`[${label} phone pageerror] ${e.message}`));
  await pp.goto(url);
  await pp.waitForSelector('#xo-pp', { state: 'attached' });
  const bar0 = await pp.evaluate(() => { const r = document.getElementById('xo-pp').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, w: r.width, iw: innerWidth, ih: innerHeight, pos: getComputedStyle(document.getElementById('xo-pp')).position }; });
  check(L('phone: the closed panel is a bar at the bottom edge'), bar0.pos === 'fixed' && Math.abs(bar0.bottom - bar0.ih) < 2 && bar0.w >= bar0.iw - 1, JSON.stringify(bar0));
  await pp.dispatchEvent(`#xo-p${n1}`, 'click');
  await pp.waitForTimeout(250);
  const sheet = await pp.evaluate(() => { const e = document.getElementById('xo-pp'); const r = e.getBoundingClientRect(); return { open: e.classList.contains('open'), bottom: r.bottom, h: r.height, w: r.width, iw: innerWidth, ih: innerHeight, head: document.getElementById('xo-pp-h').textContent, sideways: document.documentElement.scrollWidth > innerWidth + 1 }; });
  check(L('phone: a tap on a pin opens the panel as a bottom sheet with that issue'), sheet.open && Math.abs(sheet.bottom - sheet.ih) < 2 && sheet.w >= sheet.iw - 1 && sheet.h <= sheet.ih * 0.6 && sheet.h > 150 && sheet.head.startsWith(`#${n1} `) && !sheet.sideways, JSON.stringify(sheet));
  const dvs = await pp.evaluate(() => [...document.querySelectorAll('.xo-dv')].every((d) => getComputedStyle(d).display === 'none'));
  const stack = await pp.evaluate((three) => {
    const a = document.querySelector('#xo-c-plan').getBoundingClientRect();
    const b = three ? document.querySelector('#xo-c-3d').getBoundingClientRect() : null;
    return { planWide: a.width > 340, stacked: b ? b.top >= a.bottom - 1 : true };
  }, has3d);
  check(L('phone: the panes stack, the dividers are gone'), dvs && stack.planWide && stack.stacked, JSON.stringify({ dvs, stack }));
  if (phoneShot) await pp.screenshot({ path: join(shotsDir, phoneShot) });
  await pp.click('#xo-pp-x');
  const sc = await pp.evaluate(() => ({ open: document.getElementById('xo-pp').classList.contains('open'), h: document.getElementById('xo-pp').getBoundingClientRect().height }));
  check(L('phone: Close puts the sheet back to its bar'), !sc.open && sc.h < 70, JSON.stringify(sc));
  await pc.close();
}
