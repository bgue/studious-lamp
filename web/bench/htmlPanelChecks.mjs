// Shared by smoke-issue-overhead.mjs and smoke-issue-split.mjs: the browser checks of an exported issue HTML page (file://, no network):
// the properties panel (a click on a pin of the plan or of the 3D picture opens it with the right number, groups collapse, Escape and the
// edge tab, Previous and Next in the table's order, keys), the layout bar (hide the 3D pane, at least one pane stays), the dividers (drag),
// the layout kept in localStorage over a reload, the page without storage, and the phone (stacked panes, the panel a bottom sheet).
// Usage: await htmlPanelChecks({ browser, file, check, errors, has3d, shotsDir, desktopShot, phoneShot, label })
//   file: the absolute path of the exported page. desktopShot / phoneShot: file names for the screenshots (in shotsDir), or omitted.

import { join } from 'node:path';
import { nbOption } from './overheadGear.mjs';
import { blockOf, priorityRank } from './pageData.mjs';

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

/**
 * The Nearby of an exported table page with no GPS and no position: select a pin, "What's nearby", the five nearest in distance order
 * (worked out here from the plan places in the file's own data), a row flips to its issue and the anchor stays, the panel's Next flips,
 * a plain tap on a pin outside the list does not move the anchor and offers "Re-centre here", and that button re-anchors. With a 3D picture
 * the anchor's pin there carries the anchor ring. Phone: the buttons of the group are at least 44 px.
 * Usage: await htmlNearbyChecks({ browser, file, check, errors, has3d, label, shotsDir, shot })
 */
export async function htmlNearbyChecks({ browser, file, check, errors, has3d, shotsDir, shot, label = 'page' }) {
  const L = (s) => `${label}: ${s}`;
  const { readFileSync } = await import('node:fs');
  const text = readFileSync(file, 'utf8');
  // the Nearby of the page takes the places from the public block and the scale from the layout
  const nb = { sc: Number(/id="xo-lay"[^>]*data-sc="([^"]+)"/.exec(text)?.[1] ?? 1) };
  const pins = blockOf(text).issues.map((i) => ({ n: i.n, x: i.position.x, y: i.position.y, rank: priorityRank(i.priority), lv: i.level ?? '' }));
  const distOf = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) * nb.sc;
  const expected = (a, r, same) => pins.filter((q) => q.n !== a.n && distOf(a, q) <= r && !(same && a.lv && q.lv !== a.lv)).map((q) => ({ n: q.n, d: distOf(a, q) })).sort((u, v) => u.d - v.d || pins.find((q) => q.n === u.n).rank - pins.find((q) => q.n === v.n).rank || u.n - v.n);
  // an anchor with several neighbours within 50 m on its level, and a pin farther than 50 m from it
  // the smallest radius chip for which some pin has at least two neighbours on its level and some pin lies farther away
  let R = 100, anchor = pins[0], want50 = [], far;
  for (const r of [10, 25, 50, 100]) {
    const best = [...pins].sort((u, v) => expected(v, r, !!v.lv).length - expected(u, r, !!u.lv).length || u.n - v.n)[0];
    const w = expected(best, r, !!best.lv);
    const f = pins.find((q) => q.n !== best.n && distOf(best, q) > r + 0.5);
    if (w.length >= 2 && f) { R = r; anchor = best; want50 = w; far = f; break; }
  }
  check(L(`nearby: the file has an anchor with at least two neighbours within ${R} m and a pin beyond (test data)`), want50.length >= 2 && !!far, `#${anchor.n}: ${want50.length}`);

  const ctx = await browser.newContext({ viewport: { width: 1300, height: 900 } });
  const p = await ctx.newPage();
  p.on('console', (m) => { if (m.type() === 'error') errors.push(`[${label} nearby] ${m.text()}`); });
  p.on('pageerror', (e) => errors.push(`[${label} nearby pageerror] ${e.message}`));
  await p.goto(`file://${file}`);
  await p.waitForSelector('#xo-pp', { state: 'attached' });
  const selected = () => p.evaluate(() => { const s = document.querySelector('.xo-pin.sel'); return s ? Number(s.dataset.n) : null; });
  const anchorText = () => p.evaluate(() => document.getElementById('xo-nb-anchor')?.textContent ?? '');
  const rowsNow = () => p.evaluate(() => [...document.querySelectorAll('#xo-nb-rows li button')].map((b) => ({ n: Number(b.dataset.n), t: b.lastChild.textContent, cur: b.getAttribute('aria-current') === 'true' })));
  const metres = (t) => { const m = /^([\d.]+) (km|m)/.exec(t); return m ? Number(m[1]) * (m[2] === 'km' ? 1000 : 1) : NaN; };

  await p.dispatchEvent(`#xo-p${anchor.n}`, 'click');
  await p.waitForSelector('#xo-nb-go');
  check(L(`nearby: a selected pin's panel offers "What's nearby" with no position needed`), (await p.textContent('#xo-nb-go')) === "What's nearby" && (await selected()) === anchor.n);
  await p.click('#xo-nb-go');
  check(L('nearby: one click enters Nearby anchored on that pin ("Near #n title"), with the anchor ring on the plan'), new RegExp(`^Near #${anchor.n} \\S`).test(await anchorText()) && (await p.evaluate(() => !!document.querySelector('#xo-nbg circle[r="26"]'))), await anchorText());
  await p.click('#xo-nb-rows', { trial: true }).catch(() => undefined);
  await p.click(`[data-r="${R}"]`);
  const cnt = await p.textContent('#xo-nb-count');
  check(L('nearby: the count reads "N within R m" and matches the plan distances'), cnt.startsWith(`${want50.length} within ${R} m`), `${cnt} vs ${want50.length}`);
  const rows = await rowsNow();
  const top = want50.slice(0, 5).map((x) => x.n);
  check(L('nearby: the panel lists the 5 nearest in distance order, each with "12 m NE"'), JSON.stringify(rows.map((r) => r.n)) === JSON.stringify(top) && rows.every((r) => /^\d+(\.\d)? (m|km) (N|NE|E|SE|S|SW|W|NW)$/.test(r.t)) && rows.every((r, i) => i === 0 || metres(rows[i - 1].t) <= metres(r.t) + 0.51), JSON.stringify([rows, top]));
  if (want50.length > 5) {
    await p.click('#xo-nb-all');
    check(L('nearby: "Show all N within R m" lists them all'), (await rowsNow()).length === want50.length);
    await p.click('#xo-nb-all');
  }
  // a row flips to its issue; the anchor stays
  const second = rows[1] ?? rows[0];
  await p.click(`#xo-nb-rows button[data-n="${second.n}"]`);
  await p.waitForTimeout(200);
  const afterRow = await rowsNow();
  check(L('nearby: clicking a row selects that issue and the anchor stays; the row is marked'), (await selected()) === second.n && new RegExp(`^Near #${anchor.n} `).test(await anchorText()) && afterRow.some((r) => r.n === second.n && r.cur), `${await selected()} ${await anchorText()}`);
  // the panel's Next walks the list
  await p.click('#xo-pp-next');
  await p.waitForTimeout(200);
  const idx = want50.findIndex((x) => x.n === second.n);
  check(L('nearby: Next in the panel flips to the next nearby issue (the table order is not used) and the anchor stays'), (await selected()) === want50[(idx + 1) % want50.length].n && new RegExp(`^Near #${anchor.n} `).test(await anchorText()), `${await selected()} vs ${want50[(idx + 1) % want50.length].n}`);
  if (has3d) {
    const ring = await p.evaluate(() => [...document.querySelectorAll('#xo-3dsvg .xo-q.nba')].map((q) => Number(q.dataset.n)));
    const selNow = await selected();
    check(L('nearby: the 3D picture rings the anchor (blue dashed) and the selected issue (red)'), (ring.length === 0 && (await p.evaluate((n) => !document.getElementById(`xo-q${n}`), anchor.n))) || ring.includes(anchor.n), JSON.stringify(ring));
    check(L('nearby: the selected issue is still marked in the 3D picture'), await p.evaluate((n) => !document.getElementById(`xo-q${n}`) || document.getElementById(`xo-q${n}`).classList.contains('sel'), selNow));
  }
  // a plain tap on a pin that is not in the list does not move the anchor; Re-centre does
  if (far) {
    await p.dispatchEvent(`#xo-p${far.n}`, 'click');
    await p.waitForSelector('#xo-nb-recentre');
    check(L('nearby: a plain tap on a pin outside the list selects it, offers "Re-centre here" and leaves the anchor alone'), (await selected()) === far.n && new RegExp(`^Near #${anchor.n} `).test(await anchorText()), `${await selected()} ${await anchorText()}`);
    await p.click('#xo-nb-recentre');
    check(L('nearby: Re-centre here moves the anchor to that pin, and the ring with it'), new RegExp(`^Near #${far.n} `).test(await anchorText()) && (await p.evaluate((n) => { const c = document.querySelector('#xo-nbg g[transform]'); return !!c && c.getAttribute('transform').startsWith('translate(') && !!document.getElementById('xo-nbg'); }, far.n)));
  }
  if (shotsDir && shot) await p.screenshot({ path: join(shotsDir, shot) });
  await p.click('#xo-nb-off');
  check(L('nearby: Stop leaves Nearby (the ring goes) and What\'s nearby is back'), !(await p.evaluate(() => !!document.getElementById('xo-nbg'))) && !!(await p.$('#xo-nb-go')));
  // the phone: the group's buttons are at least 44 px
  await p.setViewportSize({ width: 360, height: 740 });
  await p.click('#xo-nb-go');
  await p.waitForTimeout(250);
  const small = await p.evaluate(() => [...document.querySelectorAll('#xo-nbx button')].filter((b) => b.getBoundingClientRect().width > 0).map((b) => [b.textContent.slice(0, 20), Math.round(b.getBoundingClientRect().height)]).filter((x) => x[1] < 44));
  check(L('nearby: phone 360 px: every button of the group is at least 44 px high'), small.length === 0, JSON.stringify(small));
  await ctx.close();
}

/**
 * The Nearby of the viewer's plan with no GPS: select a pin, press Nearby (the selected pin is the anchor), flip, and Properties follows
 * while the anchor stays; a pin outside the list selected by a plain tap leaves the anchor alone and "Re-centre here" moves it; the Issue
 * details' "What's nearby" anchors on the issue it shows. Works with the plan alone or docked in the split screen.
 * Usage: await viewerNearbyChecks({ page, check, label })
 */
export async function viewerNearbyChecks({ page, check, label = 'viewer' }) {
  const L = (s) => `${label}: ${s}`;
  const rank = (v) => ({ critical: 0, high: 1, medium: 2, low: 3 })[String(v ?? '').toLowerCase()] ?? 9;
  const d = await page.evaluate(() => { const dd = window.__xrayField.overhead.view.data(); return { sc: dd.geo ? dd.geo.scale : 1, pins: dd.pins.map((p) => ({ n: p.n, x: p.x, y: p.y, guid: p.guid, title: p.title, lv: p.level || '', pr: p.priority })) }; });
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) * d.sc;
  const want = (a, r) => d.pins.filter((q) => q.n !== a.n && dist(a, q) <= r && !(a.lv && q.lv !== a.lv)).map((q) => ({ n: q.n, d: dist(a, q), p: rank(q.pr) })).sort((u, v) => u.d - v.d || u.p - v.p || u.n - v.n);
  let R = 100, anchor = d.pins[0], list = [], far;
  for (const r of [10, 25, 50, 100]) {
    const best = [...d.pins].sort((u, v) => want(v, r).length - want(u, r).length || u.n - v.n)[0];
    const w = want(best, r);
    const f = d.pins.find((q) => q.n !== best.n && dist(best, q) > r + 0.5);
    if (w.length >= 2 && f) { R = r; anchor = best; list = w; far = f; break; }
  }
  check(L(`nearby (no GPS): the plan has an anchor with two neighbours within ${R} m and a pin beyond (test data)`), list.length >= 2 && !!far, `#${anchor.n}: ${list.length}`);
  const st = () => page.evaluate(() => ({ on: !document.querySelector('[data-overhead-nearby]').hidden, label: document.querySelector('[data-overhead-nearby] .xo-nba').textContent, count: document.querySelector('[data-overhead-nearby] .xo-nbc').textContent, sel: Number(document.querySelector('.xo-pin.sel')?.dataset.n), this: document.querySelector('[data-act=overhead-nb-this]').textContent }));
  if ((await st()).on) await page.click('[data-act=overhead-nearby]');
  await page.evaluate((g) => window.__xrayField.overhead.view.setSelected(g, false), anchor.guid);
  await page.click('[data-act=overhead-nearby]');
  const s0 = await st();
  check(L('nearby (no GPS): a selected pin, then Nearby: it is the anchor ("Near #n title")'), s0.on && new RegExp(`^Near #${anchor.n} \\S`).test(s0.label), JSON.stringify(s0));
  await nbOption(page, `[data-overhead-nearby] .xo-chips button[data-r="${R}"]`);
  const s1 = await st();
  check(L('nearby (no GPS): the count is "N within R m" from the plan distances'), s1.count === `${list.length} within ${R} m`, `${s1.count} vs ${list.length}`);
  await page.click('[data-act=overhead-nb-next]');
  const f1 = await st();
  await page.click('[data-act=overhead-nb-next]');
  const f2 = await st();
  check(L('nearby (no GPS): flipping selects the nearest first, then the next, and the anchor stays'), f1.sel === list[0].n && f2.sel === list[1].n && f2.label === s0.label, JSON.stringify([f1.sel, f2.sel, list.slice(0, 2).map((x) => x.n)]));
  const shownTitle = d.pins.find((q) => q.n === f2.sel).title;
  const tab = await page.evaluate(() => document.querySelector('[data-issue-title]')?.textContent ?? '');
  check(L('nearby (no GPS): Properties shows the flipped issue'), tab.includes(shownTitle), `${tab} vs ${shownTitle}`);
  // a plain tap on a pin that is not part of the flip: selected, the anchor stays, Re-centre here is offered
  await page.evaluate((g) => window.__xrayField.overhead.view.setSelected(g, false), far.guid);
  const t1 = await st();
  check(L('nearby (no GPS): a pin outside the list is selected without moving the anchor, and the button says "Re-centre here"'), t1.sel === far.n && t1.label === s0.label && t1.this === 'Re-centre here', JSON.stringify(t1));
  await nbOption(page, '[data-act=overhead-nb-this]');
  const t2 = await st();
  check(L('nearby (no GPS): Re-centre here moves the anchor to that pin'), new RegExp(`^Near #${far.n} `).test(t2.label), t2.label);
  // the issue details' What's nearby anchors on the issue it shows
  await page.click('[data-act=overhead-nb-next]');
  const shown = await st();
  const hasBtn = await page.evaluate(() => !!document.querySelector('[data-act=fi-near-this]') && document.querySelector('[data-act=fi-near-this]').textContent === "What's nearby");
  check(L(`nearby (no GPS): the issue details in Properties offer "What's nearby"`), hasBtn);
  if (hasBtn) {
    await page.click('[data-act=fi-near-this]');
    await page.waitForTimeout(250);
    const t3 = await st();
    check(L('nearby (no GPS): What\'s nearby in the issue details anchors on the issue shown there'), new RegExp(`^Near #${shown.sel} `).test(t3.label), `${t3.label} vs #${shown.sel}`);
  }
  await page.click('[data-act=overhead-nearby]');
  check(L('nearby (no GPS): Nearby turns off'), !(await st()).on);
}
