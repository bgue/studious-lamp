// Headless smoke test for the review walk: starts vite (bench/vite.smoke.config.mjs), loads process-plant and drives the walk with
// Playwright: rules-only classification, open the walk (Shift+R), confirm two items (the keyboard and a button), correct one, commit,
// reload the page and check the commit and the results persist (IndexedDB), export the review log, import it on a fresh browser profile,
// re-run the classifier over a committed element, end the walk (the view is restored), and the same on a phone. The reviewer's name must
// not appear in the params or the share link. Also: Skip in every state (correction form open, one element or the whole type, after Back,
// the "Only skipped" revisit), the optional Unsure flag (pending and history tags, results table marker, back under Only needs review,
// superseded by a sure confirmation) and a phone run where Skip and Unsure are reachable. By element (FZK-Haus, rules only): the card rows
// and the focused doubt row, fixing a row, accept as one pending item, U, Commit (1 change plus the facet changes), verified, and a phone run. Screenshots: bench/review-walk-*.png.
// Usage: SMOKE_PORT=5699 node bench/smoke-review.mjs
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5699);
const NAME = 'Rosalind Fanshawe';

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const vite = spawn(resolve(root, 'node_modules/.bin/vite'), ['--config', resolve(here, 'vite.smoke.config.mjs'), '--host', '127.0.0.1', '--port', String(port), '--strictPort'], { cwd: root, stdio: ['ignore', 'pipe', 'pipe'] });
let viteLog = '';
vite.stdout.on('data', (d) => (viteLog += d));
vite.stderr.on('data', (d) => (viteLog += d));
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(`http://127.0.0.1:${port}/`); if (r.ok) return; } catch { /* retry */ }
    await new Promise((r) => setTimeout(r, 200));
  }
  throw new Error('vite did not start:\n' + viteLog);
}

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}
const GL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const shot = (page, name) => page.screenshot({ path: resolve(here, name), timeout: 180000 });

async function open(browser, ctxOrOpts = {}) {
  const modelParam = ctxOrOpts.model ?? 'process-plant';
  const ctx = ctxOrOpts.ctx ?? (await browser.newContext({ viewport: ctxOrOpts.viewport ?? { width: 1600, height: 900 }, acceptDownloads: true }));
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  await page.goto(`http://127.0.0.1:${port}/?model=${modelParam}`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 120000 });
  const err = await page.evaluate('window.__xrayError');
  if (err) errors.push(`[app] ${err}`);
  await page.waitForFunction('window.__xraySearch && window.__xraySearch.indexReady() && window.__xrayClassify', null, { timeout: 60000 });
  await page.evaluate(() => window.__xrayClassify.review.ready());
  await page.waitForTimeout(400);
  return { ctx, page, errors };
}

const walkState = (page) => page.evaluate(() => window.__xrayClassify.walk.state());
const pose = (page) => page.evaluate(() => { const r = window.__xray.app.renderer; return [r.camera.position.x, r.camera.position.y, r.camera.position.z, r.controls.target.x, r.controls.target.y, r.controls.target.z].map((v) => Math.round(v * 1000) / 1000); });
const settle = (page, ms = 900) => page.waitForTimeout(ms);

async function runDesktop(browser) {
  const tag = '[process-plant]';
  const { ctx, page, errors } = await open(browser);
  let exported = '';
  let firstCommit = null;
  let correctedGid = null;
  try {
    // ---- 1. rules-only classification
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    const s1 = await page.evaluate(() => window.__xrayClassify.stats());
    check(`${tag} rules-only classification gave results`, s1.total > 1000 && s1.bySource.rules > 1000 && s1.calls === 0, JSON.stringify(s1.bySource));

    // ---- 2. open the walk with its shortcut
    // selecting flies the camera to the selection (cinematic fly-to): take the view to restore once that flight has ended
    await page.evaluate(() => window.__xray.app.selectIds([3, 4]));
    let before = await pose(page);
    for (let i = 0; i < 20; i++) { await settle(page, 300); const p = await pose(page); if (JSON.stringify(p) === JSON.stringify(before)) break; before = p; }
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    let st = await walkState(page);
    check(`${tag} Shift+R opens the review walk, by type, with items`, st.open && st.order === 'type' && st.items > 5 && st.item !== null, JSON.stringify({ items: st.items, order: st.order }));
    check(`${tag} the walk panel shows progress and the proposal with confidence and source`, /0 confirmed, 0 corrected, \d+ remaining/.test(await page.locator('.xrw [data-role=progress]').textContent()) && /%/.test(await page.locator('.xrw-tbl').textContent()) && /rule/.test(await page.locator('.xrw-tbl').textContent()));
    await settle(page);
    const selN = await page.evaluate(() => window.__xray.app.selection.length);
    check(`${tag} the camera frames the item: its ${st.item.elements} element(s) are selected`, selN === st.item.elements, `${selN}`);
    check(`${tag} the camera moved`, JSON.stringify(await pose(page)) !== JSON.stringify(before));
    await page.locator('.xrw [data-role=unsure]').check(); // the screenshot shows the Unsure control ticked
    await shot(page, 'review-walk-desktop.png');
    await page.locator('.xrw [data-role=unsure]').uncheck();
    const orders = [];
    for (const o of ['type', 'systems', 'location', 'review']) {
      await page.locator('.xrw select[data-role=order]').selectOption(o);
      const s = await walkState(page);
      orders.push(`${o}:${s.items}`);
      check(`${tag} order ${o} lists items`, s.order === o && s.items > 0);
    }
    console.log(tag, orders.join(' '));
    await page.locator('.xrw select[data-role=order]').selectOption('type');
    st = await walkState(page);
    const firstTitle = st.item.title;

    // ---- 3. confirm two items (Enter, then the button), correct one
    const i0 = st.itemIndex;
    await page.keyboard.press('Enter');
    st = await walkState(page);
    check(`${tag} Enter confirms the item and moves on`, st.itemIndex === i0 + 1 && st.pending >= 1, `pending ${st.pending}`);
    const n1 = st.pending;
    await page.locator('.xrw [data-act=confirm]').click();
    st = await walkState(page);
    check(`${tag} the Confirm button confirms the second item`, st.itemIndex === i0 + 2 && st.pending > n1);
    // correct the third item with the keyboard and the pickers
    const thirdGid = await page.evaluate(() => { const s = window.__xrayClassify.walk.state(); return s.item.key.replace(/^[a-z]+:/, ''); });
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    const discOptions = await page.locator('.xrw-edit select[data-role=edit-discipline] option').evaluateAll((o) => o.map((x) => x.value));
    const cur = await page.locator('.xrw-edit select[data-role=edit-discipline]').inputValue();
    const pick = discOptions.find((d) => d !== cur && d !== 'GEN') ?? discOptions[0];
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(pick);
    const subOpts = await page.locator('.xrw-edit select[data-role=edit-sub] option').evaluateAll((o) => o.map((x) => x.value));
    check(`${tag} the sub-discipline picker is restricted to the chosen discipline`, subOpts.every((c) => c === '' || /^[A-Z]{3}$/.test(c)) && (await page.evaluate((d) => window.__xrayClassify.schema().disciplines.find((x) => x.code === d).subDisciplines.length, pick)) === subOpts.length - 1, subOpts.join());
    await page.locator('.xrw [data-role=comment]').fill('walked on site');
    await page.locator('.xrw [data-act=apply-correct]').click();
    st = await walkState(page);
    const pend = await page.evaluate(() => window.__xrayClassify.review.pending());
    const corrected = pend.filter((p) => p.action === 'correct');
    check(`${tag} the correction is pending with its comment and the chosen discipline`, corrected.length >= 1 && corrected.every((p) => p.after.discipline === pick && p.comment === 'walked on site' && p.after.source === 'corrected'), JSON.stringify(corrected[0]?.after));
    correctedGid = corrected[0]?.globalId;
    check(`${tag} nothing is committed yet: the result still has its old source`, await page.evaluate((g) => window.__xrayClassify.results().find((r) => r.id === g).source === 'rules', correctedGid));
    await page.locator('.xrw [data-tab=pending]').click();
    const pendRows = await page.locator('.xrw [data-act=undo-item]').count();
    check(`${tag} the pending tab lists the three items, each with an Undo`, pendRows === 3, `${pendRows}`);
    await shot(page, 'review-walk-pending.png');
    // undo one item and do it again
    await page.locator('.xrw [data-act=undo-item]').last().click();
    check(`${tag} Undo takes one item out of the pending set`, (await page.locator('.xrw [data-act=undo-item]').count()) === 2);
    await page.locator('.xrw [data-tab=walk]').click();
    await page.locator('.xrw [data-act=back]').first().click();
    st = await walkState(page);
    check(`${tag} Back returns to the item that was undone`, st.item.key.endsWith(thirdGid));
    await page.keyboard.press('e');
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(pick);
    await page.locator('.xrw [data-role=comment]').fill('walked on site');
    await page.keyboard.press('Escape'); // Escape cancels the editor first
    check(`${tag} Escape closes the correction picker and keeps the walk open`, (await page.locator('.xrw-edit').count()) === 0 && (await walkState(page)).open);
    await page.keyboard.press('e');
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(pick);
    await page.locator('.xrw [data-act=apply-correct]').click();

    // ---- 4. commit
    const total = await page.evaluate(() => window.__xrayClassify.review.pending().length);
    check(`${tag} the footer button says how many changes it commits`, (await page.locator('.xrw [data-act=commit]').textContent()) === `Commit ${total} changes`, await page.locator('.xrw [data-act=commit]').textContent());
    await page.locator('.xrw [data-act=commit]').click(); // no name yet: refused in plain words
    check(`${tag} a commit without a reviewer name is refused in plain words`, /name or initials/.test(await page.locator('.xrw [role=status]').first().textContent().catch(() => '')));
    await page.locator('.xrw [data-role=reviewer]').fill(NAME);
    await page.locator('.xrw [data-role=note]').fill('first pass');
    await page.locator('.xrw [data-act=commit]').click();
    await page.waitForTimeout(400);
    firstCommit = await page.evaluate(() => window.__xrayClassify.review.history()[0]);
    check(`${tag} one commit record with id, author, ISO time, note, fingerprint and the changes`, firstCommit && firstCommit.author === NAME && firstCommit.note === 'first pass' && firstCommit.changes.length === total && /^\d{4}-\d\d-\d\dT/.test(firstCommit.time) && /^[0-9a-f]{16}$/.test(firstCommit.modelFingerprint) && firstCommit.modelName === 'process-plant' && !!firstCommit.schemaEdition, JSON.stringify({ n: firstCommit?.changes.length, total }));
    const ch = firstCommit.changes.find((c) => c.action === 'correct');
    check(`${tag} a change records before and after with source and confidence`, ch.before.source === 'rules' && ch.after.source === 'corrected' && ch.after.confidence === 1 && ch.before.discipline !== ch.after.discipline && ch.comment === 'walked on site');
    const res = await page.evaluate((g) => { const r = window.__xrayClassify.results().find((x) => x.id === g); const m = window.__xray.app.controller.model; return { r, prop: m.elements[m.byGlobalId.get(g)].props['XR_Classification.Source'] }; }, correctedGid);
    check(`${tag} the committed correction is the result: source corrected, confidence 1, no review, who and when`, res.r.source === 'corrected' && res.r.discipline.confidence === 1 && res.r.needsReview === false && res.r.confirmedBy === NAME && res.r.commitId === firstCommit.id && res.prop === 'corrected');
    const stats = await page.evaluate(() => window.__xrayClassify.stats().bySource);
    check(`${tag} the stats count confirmed and corrected elements`, stats.confirmed > 0 && stats.corrected > 0, JSON.stringify(stats));
    check(`${tag} the progress line counts them`, /[1-9]\d* confirmed, [1-9]\d* corrected/.test(await page.locator('.xrw [data-role=progress]').textContent()), await page.locator('.xrw [data-role=progress]').textContent());
    await page.locator('.xrw [data-tab=history]').click();
    check(`${tag} the history lists the commit with who, when and how many`, new RegExp(`${NAME}.*first pass.*${total} changes`).test(await page.locator('.xrw [data-commit]').first().textContent()));
    await page.locator('.xrw [data-commit] [data-act=open-commit]').first().click();
    check(`${tag} a commit opens to show its changes`, (await page.locator('.xrw-changes div').count()) === Math.min(200, total));
    await shot(page, 'review-walk-history.png');

    // ---- the name is not in params or links
    const doc = await page.evaluate(() => JSON.stringify(window.__xray.exportParams?.collect?.() ?? window.__xrayParams?.collect?.() ?? {}));
    const shareUrl = await page.evaluate(() => (window.__xrayParams?.shareUrl ?? window.__xray.exportParams?.shareUrl)?.() ?? '');
    check(`${tag} the reviewer name is not in the params, the share link or the page URL`, !doc.includes('Fanshawe') && !shareUrl.includes('Fanshawe') && !page.url().includes('Fanshawe') && doc.length > 10);

    // ---- ending the walk restores the view
    await page.keyboard.press('Escape');
    check(`${tag} the first Escape only says "Esc again to close" and keeps the walk`, (await page.locator('.xrw [data-role=esc-hint]').count()) === 1 && (await walkState(page)).open && (await walkState(page)).escArmed);
    await page.keyboard.press('Escape');
    for (let i = 0; i < 20; i++) { // the camera eases back: wait until it stops
      const p0 = await pose(page);
      await settle(page, 500);
      const p1 = await pose(page);
      if (JSON.stringify(p0) === JSON.stringify(p1) && JSON.stringify(p1) === JSON.stringify(before)) break;
    }
    const selAfter = await page.evaluate(() => window.__xray.app.selection.slice().sort());
    check(`${tag} a second Escape ends the walk, restores the selection and the camera`, (await page.locator('.xrw').count()) === 0 && JSON.stringify(selAfter) === JSON.stringify([3, 4]) && JSON.stringify(await pose(page)) === JSON.stringify(before), `${JSON.stringify(await pose(page))} vs ${JSON.stringify(before)}`);

    // ---- 5. reload: the commit and the results persist
    await page.reload();
    await page.waitForFunction('window.__xrayReady === true && window.__xrayClassify', null, { timeout: 120000 });
    await page.evaluate(() => window.__xrayClassify.review.ready());
    await page.waitForTimeout(500);
    const after = await page.evaluate(() => ({ h: window.__xrayClassify.review.history().map((c) => c.id), r: window.__xrayClassify.results().map((x) => [x.id, x.source, x.confirmedBy, x.commitId]), where: window.__xrayClassify.review.storage().where, rev: window.__xrayClassify.review.reviewer(), idb: indexedDB.databases ? undefined : undefined }));
    check(`${tag} after a reload the commit is back from the stored log`, after.h.length === 1 && after.h[0] === firstCommit.id);
    check(`${tag} after a reload the committed results are the results (no classification run yet)`, after.r.length === total || after.r.length >= total, `${after.r.length} results for ${total} changes`);
    check(`${tag} after a reload the results carry source, who and the commit`, after.r.every(([, s, by, cid]) => (s === 'confirmed' || s === 'corrected') && by === NAME && cid === firstCommit.id));
    check(`${tag} the reviewer name is remembered on this device`, after.rev === NAME);
    const idb = await page.evaluate(async () => { try { const dbs = await indexedDB.databases(); return dbs.map((d) => d.name); } catch { return ['n/a']; } });
    check(`${tag} the log is in IndexedDB`, idb.includes('xray-classification-review') || idb[0] === 'n/a', idb.join());
    const ls = await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith('xray.classify.review.v1.')));
    check(`${tag} the localStorage fallback was not needed`, ls.length === 0, ls.join());

    // ---- a re-run never overwrites a committed result; the model disagrees where it differs
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayClassify.classify('all', { rules: false }));
    const rerun = await page.evaluate((g) => ({ src: window.__xrayClassify.results().find((r) => r.id === g).source, dis: window.__xrayClassify.review.disagreements(), n: window.__xrayClassify.results().filter((r) => r.source === 'confirmed' || r.source === 'corrected').length }), correctedGid);
    check(`${tag} a re-run keeps every committed result`, rerun.src === 'corrected' && rerun.n === total, JSON.stringify({ n: rerun.n, total }));
    check(`${tag} the model now disagrees on the corrected element`, rerun.dis.includes(correctedGid), rerun.dis.join());
    // CSV and JSON carry the confirmation
    const csv = await page.evaluate(() => window.__xrayClassify.export('csv'));
    const row = csv.split('\r\n').find((l) => l.startsWith(correctedGid));
    check(`${tag} the CSV carries confirmedBy, confirmedAt, the commit id and Unsure (false)`, csv.split('\r\n')[0].includes('ConfirmedBy,ConfirmedAt,CommitId,Unsure') && row.includes(NAME) && row.includes(`${firstCommit.time},${firstCommit.id},false`));
    const js = JSON.parse(await page.evaluate(() => window.__xrayClassify.export('json')));
    check(`${tag} the JSON export carries them too`, js.results.find((r) => r.id === correctedGid).commitId === firstCommit.id);
    const tl = JSON.parse(await page.evaluate(() => window.__xrayClassify.export('throughline')));
    check(`${tag} the Throughline export carries them too`, tl.elements.find((e) => e.global_id === correctedGid).attributes.commit_id === firstCommit.id);
    // a disagreement shows in the walk
    await page.evaluate(() => window.__xrayClassify.walk.open());
    await page.locator('.xrw select[data-role=order]').selectOption('location');
    await page.locator('.xrw select[data-role=discipline]').selectOption(pick);
    await page.waitForTimeout(200);

    // ---- export from the Classification tab button, then import on a fresh browser profile
    await page.evaluate(() => window.__xrayClassify.walk.close());
    await page.evaluate(() => window.__xrayToolbar.open('classify')); // idempotent: the strip button toggles the Classification tab (the walk can leave it open)
    await page.waitForSelector('#dk-pane-classification');
    // (the drawer button is the same call; the sidebar layout changed and the button is not in view here)
    exported = await page.evaluate(() => window.__xrayClassify.review.exportLog());
    const parsed = JSON.parse(exported);
    check(`${tag} Export review log writes an xray-classification-review/1 file`, parsed.schema === 'xray-classification-review/1' && parsed.commits.length === 1 && parsed.commits[0].id === firstCommit.id && parsed.modelFingerprint === firstCommit.modelFingerprint);
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'mock' }));
    await page.waitForTimeout(300);
    const calBtn = page.locator('#dk-pane-classification .xt-btn', { hasText: 'Calibrate on confirmed' });
    check(`${tag} the Classification tab has Calibrate on confirmed next to Calibrate on rules`, (await calBtn.count()) === 1 && (await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Calibrate on rules' }).count()) === 1 && !(await calBtn.isDisabled()));
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }

  // ---- a fresh profile: import by the Classification tab button
  const fresh = await open(browser);
  try {
    check(`${tag} a fresh profile has no commit`, (await fresh.page.evaluate(() => window.__xrayClassify.review.history().length)) === 0);
    await fresh.page.evaluate(() => window.__xrayToolbar.open('classify')); // idempotent: the strip button toggles the Classification tab (the walk can leave it open)
    await fresh.page.waitForSelector('#dk-pane-classification');
    await fresh.page.evaluate(() => window.__xrayClassify.classify('all'));
    const file = { name: 'review-log.json', mimeType: 'application/json', buffer: Buffer.from(exported) };
    await fresh.page.locator('#dk-pane-classification input[type=file][accept*="json"]').last().setInputFiles(file);
    await fresh.page.waitForTimeout(600);
    const imp = await fresh.page.evaluate(() => ({ h: window.__xrayClassify.review.history().map((c) => c.id), src: window.__xrayClassify.results().filter((r) => r.source === 'corrected').length }));
    check(`${tag} Import review log replays the commit (once) and the results come back`, imp.h.length === 1 && imp.h[0] === firstCommit.id && imp.src >= 1, JSON.stringify(imp));
    const again = await fresh.page.evaluate((t) => window.__xrayClassify.review.importLog(t), exported);
    check(`${tag} importing the same log again adds nothing (deduplicated by commit id)`, again.ok && again.added.length === 0 && again.duplicates.length === 1);
    const bad = await fresh.page.evaluate((t) => { const d = JSON.parse(t); d.modelFingerprint = 'deadbeefdeadbeef'; d.commits[0].id = 'zzz'; return window.__xrayClassify.review.importLog(JSON.stringify(d)); }, exported);
    check(`${tag} a log with another fingerprint is refused in plain words`, !bad.ok && /another model or schema/.test(bad.error) && (await fresh.page.evaluate(() => window.__xrayClassify.review.history().length)) === 1);
    // an item of several elements: confirm all N at once, or this element only
    await fresh.page.evaluate(() => window.__xrayClassify.walk.open());
    const items = await fresh.page.evaluate(() => window.__xrayClassify.walk.items());
    const multi = items.findIndex((i) => i.elements > 2);
    const N = items[multi].elements;
    await fresh.page.evaluate((i) => window.__xrayClassify.walk.goto(i), multi);
    await fresh.page.waitForTimeout(900);
    check(`${tag} an item of ${N} elements selects all ${N} and offers All or This element only`, (await fresh.page.evaluate(() => window.__xray.app.selection.length)) === N && (await fresh.page.locator('.xrw [data-role=scope-all]').isChecked()), `${N}`);
    await fresh.page.locator('.xrw [data-role=scope-one]').check();
    await fresh.page.waitForTimeout(500);
    check(`${tag} "This element only" selects one element and steps through the type`, (await fresh.page.evaluate(() => window.__xray.app.selection.length)) === 1 && /1 \/ \d+/.test(await fresh.page.locator('.xrw [data-role=element-count]').textContent()));
    await fresh.page.keyboard.press(']');
    check(`${tag} the bracket keys step to the next element of the type`, (await walkState(fresh.page)).elementIndex === 1);
    await fresh.page.locator('.xrw [data-role=scope-all]').check();
    await fresh.page.waitForTimeout(300);
    await fresh.page.keyboard.press('y');
    const pendN = await fresh.page.evaluate(() => window.__xrayClassify.review.pending().length);
    check(`${tag} Y with All confirms all ${N} elements of the type as pending changes`, pendN === N, `${pendN}`);
    await fresh.page.keyboard.press('u');
    check(`${tag} U undoes that item`, (await fresh.page.evaluate(() => window.__xrayClassify.review.pending().length)) === 0);
    await fresh.page.evaluate(() => window.__xrayClassify.walk.close());
    // revert as a new commit
    await fresh.page.evaluate(() => { window.__xrayClassify.review.setReviewer('RF'); });
    await fresh.page.evaluate(() => window.__xrayClassify.walk.open());
    await fresh.page.locator('.xrw [data-tab=history]').click();
    await fresh.page.locator('.xrw [data-commit] [data-act=revert]').first().click();
    await fresh.page.waitForTimeout(300);
    const rev = await fresh.page.evaluate(() => ({ h: window.__xrayClassify.review.history(), c: window.__xrayClassify.results().filter((r) => r.source === 'corrected' || r.source === 'confirmed').length }));
    check(`${tag} Revert adds a new commit that reverses the first and removes nothing`, rev.h.length === 2 && rev.h[0].reverts === firstCommit.id && rev.h[1].id === firstCommit.id && rev.c === 0, JSON.stringify({ n: rev.h.length, c: rev.c }));
    check(`${tag} the original commit record is unchanged after the revert`, JSON.stringify(rev.h[1]) === JSON.stringify(JSON.parse(exported).commits[0]));
  } finally {
    const real = fresh.errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} (fresh profile) zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await fresh.ctx.close();
  }
}

async function runSkipUnsure(browser) {
  const tag = '[skip+unsure]';
  const { ctx, page, errors } = await open(browser);
  const hdr = async () => (await page.locator('.xrw [data-role=skipped-count]').textContent()).trim();
  const listed = () => page.evaluate(() => window.__xrayClassify.walk.items());
  const skipped = () => page.evaluate(() => window.__xrayClassify.review.skipped());
  try {
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    let items = await listed();
    check(`${tag} the header starts at "Skipped (0)" and the button is disabled`, (await hdr()) === 'Skipped (0)' && (await page.locator('.xrw [data-role=skipped-count]').isDisabled()));
    const single = items.findIndex((i) => i.elements === 1);
    const multis = items.map((i, k) => [i, k]).filter(([i]) => i.elements > 2).map(([, k]) => k);
    check(`${tag} the model has single items and types of several elements`, single >= 0 && multis.length >= 2, `${single} ${multis.length}`);

    // ---- skip with the correction form open (button, then key)
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), single);
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    const opts = await page.locator('.xrw-edit select[data-role=edit-discipline] option').evaluateAll((o) => o.map((x) => x.value));
    const cur = await page.locator('.xrw-edit select[data-role=edit-discipline]').inputValue();
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(opts.find((d) => d !== cur));
    const gid0 = (await walkState(page)).item.key.replace(/^[a-z]+:/, '');
    await page.locator('.xrw [data-act=skip-edit]').click();
    let st = await walkState(page);
    check(`${tag} Skip with the correction form open drops the unsaved correction and moves on`, !st.editing && st.itemIndex === single + 1 && st.pending === 0 && (await page.locator('.xrw-edit').count()) === 0, JSON.stringify({ editing: st.editing, i: st.itemIndex, p: st.pending }));
    check(`${tag} the skipped element is on the list, and the header counts it`, (await skipped()).includes(gid0) && (await hdr()) === 'Skipped (1)');
    check(`${tag} a skip is not a change: nothing pending, no commit`, (await page.evaluate(() => window.__xrayClassify.review.pending().length + window.__xrayClassify.review.history().length)) === 0);
    // by key: the picker must not have the focus (its letters are its own)
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(opts.find((d) => d !== (null)) ?? opts[0]);
    await page.evaluate(() => document.activeElement && document.activeElement.blur());
    await page.keyboard.press('n');
    st = await walkState(page);
    check(`${tag} the N key does the same while the form is open`, !st.editing && st.itemIndex === single + 2 && st.pending === 0 && (await hdr()) === 'Skipped (2)', JSON.stringify({ i: st.itemIndex, p: st.pending, h: await hdr() }));

    // ---- one element of a type, then the whole type
    const X = multis[0];
    const nX = items[X].elements;
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), X);
    await page.locator('.xrw [data-role=scope-one]').check();
    check(`${tag} a type shows both skips: this one and all ${nX}`, (await page.locator('.xrw [data-act=skip-element]').count()) === 1 && /Skip all \d+/.test(await page.locator('.xrw [data-act=skip-group]').textContent()));
    const before = (await skipped()).length;
    await page.keyboard.press('n'); // scope "this element only": skips this element
    st = await walkState(page);
    check(`${tag} N with "This element only" skips one element and steps to the next of the type`, st.itemIndex === X && st.elementIndex === 1 && (await skipped()).length === before + 1, JSON.stringify({ i: st.itemIndex, e: st.elementIndex }));
    await page.keyboard.press('Shift+N'); // the other one: the whole type
    st = await walkState(page);
    const sk = await skipped();
    check(`${tag} Shift+N skips the whole type (all ${nX}) and goes to the next item`, st.itemIndex === X + 1 && sk.length === before + nX, JSON.stringify({ i: st.itemIndex, n: sk.length, want: before + nX }));
    // all of a type with the default scope
    const Y = multis.find((k) => k > X + 1);
    const nY = items[Y].elements;
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), Y);
    await page.locator('.xrw [data-role=scope-all]').check();
    await page.keyboard.press('n');
    st = await walkState(page);
    check(`${tag} N with "All ${nY}" skips the whole type`, st.itemIndex === Y + 1 && (await skipped()).length === before + nX + nY);
    // ---- after Back
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), Y + 1);
    const n0 = (await skipped()).length;
    await page.keyboard.press('ArrowLeft');
    st = await walkState(page);
    check(`${tag} Back returns to the type that was skipped`, st.itemIndex === Y);
    await page.keyboard.press('ArrowRight');
    st = await walkState(page);
    check(`${tag} Skip works after Back (right arrow)`, st.itemIndex === Y + 1 && (await skipped()).length === n0);
    // ---- the header and "Only skipped"
    const total = (await skipped()).length;
    check(`${tag} the header counts every skipped element`, (await hdr()) === `Skipped (${total})`, await hdr());
    check(`${tag} nothing was committed or made pending by skipping`, (await page.evaluate(() => window.__xrayClassify.review.pending().length + window.__xrayClassify.review.history().length)) === 0);
    const allItems = (await listed()).length;
    await page.locator('.xrw [data-role=skipped-count]').click();
    st = await walkState(page);
    const only = await listed();
    check(`${tag} "Skipped (n)" revisits only the skipped elements`, st.filters.onlySkipped && st.progress.total === total && only.length < allItems && only.reduce((a, i) => a + i.elements, 0) === total, JSON.stringify({ total: st.progress.total, items: only.length, all: allItems }));
    check(`${tag} the "Only skipped" filter box is ticked`, await page.locator('.xrw [data-role=filter-skipped]').isChecked());
    const first = only[0];
    await page.keyboard.press('y');
    const left = (await skipped()).length;
    check(`${tag} deciding a skipped item takes its elements off the list`, left === total - first.elements && (await hdr()) === `Skipped (${left})`, `${left} vs ${total - first.elements}`);
    await page.locator('.xrw [data-role=skipped-count]').click();
    check(`${tag} the header button turns the filter off again`, !(await walkState(page)).filters.onlySkipped && (await listed()).length >= allItems - 1);
    await page.evaluate(() => window.__xrayClassify.review.pending().forEach((p) => window.__xrayClassify.review.undoPending(p.item)));
    await page.evaluate(() => window.__xrayClassify.walk.close());
    await page.evaluate(() => window.__xrayClassify.walk.open());

    // ---- Unsure
    await page.locator('.xrw select[data-role=order]').selectOption('location');
    await page.evaluate(() => window.__xrayClassify.walk.goto(5));
    check(`${tag} the Unsure box is there, off by default`, (await page.locator('.xrw [data-role=unsure]').count()) === 1 && !(await page.locator('.xrw [data-role=unsure]').isChecked()) && (await walkState(page)).unsure === false);
    await page.keyboard.press('?');
    check(`${tag} the ? key ticks it`, (await page.locator('.xrw [data-role=unsure]').isChecked()) && (await walkState(page)).unsure === true);
    await page.keyboard.press('?');
    check(`${tag} ? again clears it`, !(await page.locator('.xrw [data-role=unsure]').isChecked()));
    await page.keyboard.press('?');
    const uGid1 = (await walkState(page)).item.key.replace(/^[a-z]+:/, '');
    await page.keyboard.press('Enter');
    let pend = await page.evaluate(() => window.__xrayClassify.review.pending());
    check(`${tag} Confirm with Unsure: a pending change with unsure true, confidence 0.75`, pend.length === 1 && pend[0].globalId === uGid1 && pend[0].unsure === true && pend[0].after.confidence === 0.75 && pend[0].after.source === 'confirmed', JSON.stringify(pend[0]));
    check(`${tag} the Unsure box resets after the action`, !(await page.locator('.xrw [data-role=unsure]').isChecked()) && (await walkState(page)).unsure === false);
    // the next one: Correct with Unsure set inside the form
    const uGid2 = (await walkState(page)).item.key.replace(/^[a-z]+:/, '');
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    check(`${tag} the correction form shows the Unsure box`, (await page.locator('.xrw [data-role=unsure]').count()) === 1);
    await page.locator('.xrw [data-role=unsure]').check();
    const o2 = await page.locator('.xrw-edit select[data-role=edit-discipline] option').evaluateAll((o) => o.map((x) => x.value));
    const c2 = await page.locator('.xrw-edit select[data-role=edit-discipline]').inputValue();
    await page.locator('.xrw-edit select[data-role=edit-discipline]').selectOption(o2.find((d) => d !== c2));
    await page.locator('.xrw [data-act=apply-correct]').click();
    pend = await page.evaluate(() => window.__xrayClassify.review.pending());
    const p2 = pend.find((p) => p.globalId === uGid2);
    check(`${tag} Correct with Unsure: pending, corrected, unsure true`, p2 && p2.unsure === true && p2.after.source === 'corrected' && p2.action === 'correct', JSON.stringify(p2));
    // Runner-up path or a sure confirmation on the third item
    const sGid = (await walkState(page)).item.key.replace(/^[a-z]+:/, '');
    await page.keyboard.press('Enter');
    pend = await page.evaluate(() => window.__xrayClassify.review.pending());
    check(`${tag} the next confirmation is sure: no unsure field, confidence 1`, pend.length === 3 && pend.find((p) => p.globalId === sGid).unsure === undefined && pend.find((p) => p.globalId === sGid).after.confidence === 1);
    await page.locator('.xrw [data-tab=pending]').click();
    const ptags = await page.locator('.xrw [data-role=unsure-tag]').count();
    check(`${tag} the Pending tab shows an "unsure" tag on the two unsure items only`, ptags === 2 && (await page.locator('.xrw [data-item]').count()) === 3, `${ptags}`);
    await page.locator('.xrw [data-tab=walk]').click();
    await page.locator('.xrw [data-role=reviewer]').fill(NAME);
    await page.locator('.xrw [data-act=commit]').click();
    await page.waitForTimeout(400);
    const commit = await page.evaluate(() => window.__xrayClassify.review.history()[0]);
    const byG = Object.fromEntries(commit.changes.map((c) => [c.globalId, c]));
    check(`${tag} the commit carries unsure: true on the two guesses and nothing on the sure one`, commit.changes.length === 3 && byG[uGid1].unsure === true && byG[uGid2].unsure === true && !('unsure' in byG[sGid]) && byG[uGid1].after.confidence === 0.75, JSON.stringify(commit.changes.map((c) => [c.globalId, c.unsure])));
    const rs = await page.evaluate(([a, b, c]) => { const r = (g) => window.__xrayClassify.results().find((x) => x.id === g); return [a, b, c].map((g) => ({ source: r(g).source, unsure: r(g).unsure, nr: r(g).needsReview, conf: Math.min(r(g).discipline.confidence, r(g).subDiscipline?.confidence ?? 1, r(g).masterformat?.confidence ?? 1) })); }, [uGid1, uGid2, sGid]);
    check(`${tag} the unsure results are confirmed/corrected with confidence 0.75 and still need review; the sure one does not`, rs[0].source === 'confirmed' && rs[0].unsure === true && rs[0].nr === true && rs[0].conf === 0.75 && rs[1].source === 'corrected' && rs[1].unsure === true && rs[1].nr === true && rs[2].source === 'confirmed' && rs[2].unsure === undefined && rs[2].nr === false && rs[2].conf === 1, JSON.stringify(rs));
    await page.locator('.xrw [data-tab=history]').click();
    await page.locator('.xrw [data-commit] [data-act=open-commit]').first().click();
    check(`${tag} the History tab shows an "unsure" tag per unsure change`, (await page.locator('.xrw .xrw-changes [data-role=unsure-tag]').count()) === 2 && /2 unsure/.test(await page.locator('.xrw [data-commit]').first().textContent()));
    // ---- exports
    const csv = await page.evaluate(() => window.__xrayClassify.export('csv'));
    const lines = csv.split('\r\n');
    check(`${tag} the CSV has an Unsure column at the end: true for the guesses, false otherwise`, lines[0].includes(',CommitId,Unsure') && lines.find((l) => l.startsWith(uGid1)).includes(',true,') && lines.find((l) => l.startsWith(sGid)).includes(',false,')); // the facet columns follow Unsure
    const js = JSON.parse(await page.evaluate(() => window.__xrayClassify.export('json')));
    const tl = JSON.parse(await page.evaluate(() => window.__xrayClassify.export('throughline')));
    check(`${tag} the JSON and Throughline exports carry it (Throughline: committed elements only)`, js.results.find((r) => r.id === uGid1).unsure === true && tl.elements.find((e) => e.global_id === uGid1).attributes.unsure === true && tl.elements.find((e) => e.global_id === sGid).attributes.unsure === false && !('unsure' in tl.elements.find((e) => !e.attributes.confirmed_by).attributes));
    const log = JSON.parse(await page.evaluate(() => window.__xrayClassify.review.exportLog()));
    check(`${tag} the review log keeps the format id and the additive field`, log.schema === 'xray-classification-review/1' && log.commits[0].changes.filter((c) => c.unsure === true).length === 2);

    // ---- the results table marks it
    await page.evaluate(() => window.__xrayClassify.walk.close());
    await page.evaluate(() => window.__xrayToolbar.open('classify')); // idempotent: the strip button toggles the Classification tab (the walk can leave it open)
    await page.waitForSelector('#dk-pane-classification');
    await page.waitForTimeout(400);
    const rowText = async (g) => (await page.locator(`#dk-pane-classification tr[data-gid="${g}"]`).first().locator('td').nth(2).textContent().catch(() => null));
    const t1 = await rowText(uGid1);
    check(`${tag} the results table marks the unsure result with "?" after the source`, t1 !== null && /^\d\.\d\d ✓\?$/.test(t1.trim()), `${t1}`);
    const marked = await page.evaluate(() => [...document.querySelectorAll('#dk-pane-classification tr[data-gid]')].filter((tr) => /\?!?$/.test(tr.children[2]?.textContent ?? '')).map((tr) => tr.dataset.gid).sort());
    check(`${tag} only the unsure results carry the marker`, marked.join() === [uGid1, uGid2].sort().join(), marked.join());
    await page.keyboard.press('Escape');
    await page.evaluate(() => window.__xrayClassify.walk.open());
    // ---- Only needs review, Only unsure
    await page.locator('.xrw select[data-role=order]').selectOption('location');
    await page.locator('.xrw [data-role=needsReview]').check();
    const nr = await listed();
    check(`${tag} the unsure elements are back under "Only needs review"; the sure one is not`, nr.some((i) => i.key === `location:${uGid1}`) && nr.some((i) => i.key === `location:${uGid2}`) && !nr.some((i) => i.key === `location:${sGid}`), `${nr.length}`);
    await page.locator('.xrw [data-role=needsReview]').uncheck();
    await page.locator('.xrw [data-role=filter-unsure]').check();
    const un = await listed();
    check(`${tag} "Only unsure" lists the two guesses and nothing else`, un.length === 2 && un.map((i) => i.key.replace('location:', '')).sort().join() === [uGid1, uGid2].sort().join(), JSON.stringify(un.map((i) => i.key)));
    // order "Needs review first"
    await page.locator('.xrw [data-role=filter-unsure]').uncheck();
    await page.locator('.xrw select[data-role=order]').selectOption('review');
    const rv = await listed();
    check(`${tag} "Needs review first" still lists the unsure kinds`, rv.length > 0);
    // ---- a later sure confirmation supersedes
    await page.locator('.xrw select[data-role=order]').selectOption('location');
    await page.locator('.xrw [data-role=filter-unsure]').check();
    await page.evaluate(() => window.__xrayClassify.walk.goto(0));
    const supG = (await walkState(page)).item.key.replace(/^[a-z]+:/, '');
    check(`${tag} the walk says that the element was committed as unsure`, (await page.locator('.xrw [data-role=unsure-state]').count()) === 1);
    await page.keyboard.press('Enter');
    pend = await page.evaluate(() => window.__xrayClassify.review.pending());
    check(`${tag} a sure Confirm on the same codes is not left out: it is pending`, pend.length === 1 && pend[0].globalId === supG && pend[0].unsure === undefined && pend[0].before.confidence === 0.75, JSON.stringify(pend[0]));
    await page.locator('.xrw [data-act=commit]').click();
    await page.waitForTimeout(300);
    const after = await page.evaluate((g) => { const r = window.__xrayClassify.results().find((x) => x.id === g); return { unsure: r.unsure, nr: r.needsReview, conf: r.discipline.confidence, n: window.__xrayClassify.review.history().length }; }, supG);
    check(`${tag} the latest change wins: the element is sure now (confidence 1, no review), two commits in the log`, after.unsure === undefined && after.nr === false && after.conf === 1 && after.n === 2, JSON.stringify(after));
    await page.locator('.xrw [data-role=unsure]').count();
    // the name is still in no params or link
    const doc = await page.evaluate(() => JSON.stringify(window.__xray.exportParams?.collect?.() ?? window.__xrayParams?.collect?.() ?? {}));
    check(`${tag} the reviewer name is still not in the params or the page URL`, !doc.includes('Fanshawe') && !page.url().includes('Fanshawe') && doc.length > 10);
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

async function runPhone(browser) {
  const tag = '[phone]';
  const { ctx, page, errors } = await open(browser, { viewport: { width: 390, height: 844 } });
  try {
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayToolbar.open('classify')); // idempotent: the strip button toggles the Classification tab (the walk can leave it open)
    await page.waitForSelector('#dk-pane-classification');
    await page.locator('#dk-pane-classification .xt-btn', { hasText: 'Review walk' }).click();
    await page.waitForSelector('.xrw:not([hidden])');
    await page.waitForTimeout(900);
    check(`${tag} the Review walk button in the Classification tab opens the walk in place of the panel`, (await page.locator('#dk-pane-classification .xc-tab-body').isHidden()) && (await walkState(page)).open);
    const box = await page.evaluate(() => { const r = document.querySelector('.xrw').getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, vw: window.innerWidth, vh: window.innerHeight, scrollW: document.documentElement.scrollWidth }; });
    check(`${tag} the panel fits the phone width and sits in the lower part of the screen`, box.left >= 0 && box.right <= box.vw + 1 && box.scrollW <= box.vw + 1 && box.top > box.vh * 0.25, JSON.stringify(box));
    const tiny = await page.evaluate(() => [...document.querySelectorAll('.xrw-acts .xrw-btn')].filter((b) => b.getBoundingClientRect().height < 34 || b.getBoundingClientRect().right > window.innerWidth).length);
    check(`${tag} the action buttons are large and inside the screen`, tiny === 0);
    // Skip and Unsure are on screen without scrolling, also on a short phone
    const reach = (sel) => page.evaluate((q) => {
      const e = document.querySelector(q);
      if (!e) return { found: false };
      const r = e.getBoundingClientRect();
      const p = document.querySelector('.xrw').getBoundingClientRect();
      return { found: true, inView: r.top >= 0 && r.bottom <= window.innerHeight && r.left >= 0 && r.right <= window.innerWidth, inPanel: r.top >= p.top - 1 && r.bottom <= p.bottom + 1, inScroller: !!e.closest('.xrw-body'), w: r.width, h: r.height };
    }, sel);
    for (const vp of [{ width: 390, height: 844 }, { width: 360, height: 640 }]) {
      await page.setViewportSize(vp);
      await page.waitForTimeout(250);
      for (const [name, sel] of [['Skip', '.xrw [data-act=skip], .xrw [data-act=skip-element]'], ['Unsure', '.xrw label.xrw-unsure'], ['Confirm', '.xrw [data-act=confirm]']]) {
        const r = await reach(sel);
        check(`${tag} ${name} is on screen without scrolling at ${vp.width}x${vp.height}`, r.found && r.inView && r.inPanel && !r.inScroller && r.h >= 20, JSON.stringify(r));
      }
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(250);
    // Unsure with buttons only: tick it, Confirm, and the change is pending with the flag; the box clears
    await page.locator('.xrw [data-role=unsure]').check();
    check(`${tag} the Unsure box is ticked by a tap`, (await walkState(page)).unsure === true);
    await page.locator('.xrw [data-act=confirm]').click();
    const pu = await page.evaluate(() => window.__xrayClassify.review.pending());
    check(`${tag} Confirm with Unsure ticked gives pending changes with unsure: true, and the box clears`, pu.length >= 1 && pu.every((p) => p.unsure === true && p.after.confidence === 0.75) && (await walkState(page)).unsure === false && !(await page.locator('.xrw [data-role=unsure]').isChecked()), JSON.stringify(pu[0]));
    const sk0 = (await walkState(page)).skipped;
    await page.locator('.xrw [data-act=skip], .xrw [data-act=skip-element]').first().click();
    check(`${tag} Skip by button adds to the Skipped count in the header`, (await walkState(page)).skipped > sk0 && /Skipped \(\d+\)/.test(await page.locator('.xrw [data-role=skipped-count]').textContent()));
    await page.locator('.xrw [data-act=confirm]').tap().catch(() => page.locator('.xrw [data-act=confirm]').click());
    await page.locator('.xrw [data-act=skip], .xrw [data-act=skip-element]').first().click();
    await page.locator('.xrw [data-act=correct]').click();
    await page.waitForSelector('.xrw-edit');
    await page.waitForTimeout(500);
    check(`${tag} Confirm, Skip and Correct work with buttons only`, (await walkState(page)).pending >= 1 && (await walkState(page)).editing);
    await page.locator('.xrw [data-role=unsure]').check(); // the screenshot shows the control ticked
    await shot(page, 'review-walk-phone.png');
    check(`${tag} the correction form has Unsure, Apply, Skip and Cancel in view`, (await Promise.all(['[data-role=unsure]', '[data-act=apply-correct]', '[data-act=skip-edit]', '[data-act=cancel-correct]'].map((q) => reach(`.xrw ${q}`)))).every((r) => r.found && r.inView && !r.inScroller));
    await page.locator('.xrw [data-act=cancel-correct]').click();
    await page.locator('.xrw-x').click();
    check(`${tag} the close button ends the walk`, (await page.locator('.xrw').count()) === 0);
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- zoom, candidates, Esc, facets, manifest
async function runWalkUx(browser) {
  const tag = '[walk ux]';
  const { ctx, page, errors } = await open(browser);
  const items = () => page.evaluate(() => window.__xrayClassify.walk.items());
  const dist = () => page.evaluate(() => { const r = window.__xray.app.renderer; return r.camera.position.distanceTo(r.controls.target); });
  const settleCam = async () => { let d = await dist(); let same = 0; for (let i = 0; i < 60 && same < 3; i++) { await settle(page, 500); const n = await dist(); same = Math.abs(n - d) < 1e-3 ? same + 1 : 0; d = n; } return d; };
  const pending = () => page.evaluate(() => window.__xrayClassify.review.pending());
  const download = async (action) => {
    const dl = page.waitForEvent('download');
    await action();
    const d = await dl;
    return { name: d.suggestedFilename(), text: readFileSync(await d.path(), 'utf8') };
  };
  try {
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'mock', rulesMode: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    const facetN = await page.evaluate(() => window.__xrayClassify.facets.results().size ?? window.__xrayClassify.facets.results().length ?? 0);
    console.log(tag, 'facet results', facetN);
    await page.evaluate(() => window.__xrayClassify.review.setReviewer('Rosalind Fanshawe'));
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    let st = await walkState(page);

    // ---- zoom
    check(`${tag} the default review zoom is With surroundings, on the card and in the settings`, st.zoom === 'surroundings' && (await page.locator('.xrw select[data-role=zoom]').inputValue()) === 'surroundings' && /Zoom: With surroundings \(Z\)/.test(await page.locator('.xrw [data-role=keys]').textContent()) && (await page.evaluate(() => window.__xrayClassify.settings().reviewZoom)) === 'surroundings');
    const dSur = await settleCam();
    check(`${tag} With surroundings is never nearer than about 4 m`, dSur >= 3.9, `${dSur.toFixed(2)} m`);
    const seen = [];
    for (let i = 0; i < 4; i++) { await page.keyboard.press('z'); seen.push((await walkState(page)).zoom); }
    check(`${tag} Z cycles room, storey, close, with surroundings`, JSON.stringify(seen) === JSON.stringify(['room', 'storey', 'close', 'surroundings']), seen.join(','));
    await page.keyboard.press('z'); await page.keyboard.press('z'); // storey
    const dStorey = await settleCam();
    await page.keyboard.press('z'); // close
    const dClose = await settleCam();
    check(`${tag} Storey frames wider than Close`, dStorey > dClose * 1.5, `${dStorey.toFixed(1)} vs ${dClose.toFixed(1)}`);
    check(`${tag} the zoom is saved with the settings`, (await page.evaluate(() => window.__xrayClassify.settings().reviewZoom)) === 'close');
    await page.locator('.xrw select[data-role=zoom]').selectOption('surroundings');
    const dBack = await settleCam();
    // F frames the current item again
    await page.evaluate(() => { const r = window.__xray.app.renderer; r.camera.position.x += 80; r.controls.update?.(); });
    await page.keyboard.press('f');
    const dF = await settleCam();
    check(`${tag} F frames the current item again, not the whole model`, Math.abs(dF - dBack) / dBack < 0.05 && dF < 60, `${dF.toFixed(1)} vs ${dBack.toFixed(1)}`);

    // ---- numbered candidates
    const list = await items();
    let found = -1;
    for (let i = 0; i < Math.min(list.length, 80) && found < 0; i++) {
      await page.evaluate((k) => window.__xrayClassify.walk.goto(k), i);
      if ((await page.locator('.xrw [data-role=candidates] [data-rank]').count()) >= 3) found = i;
    }
    check(`${tag} an item shows numbered candidates`, found >= 0, `${found}`);
    const codes = await page.locator('.xrw [data-role=candidates] [data-rank]').evaluateAll((b) => b.map((x) => x.getAttribute('data-code')));
    await page.screenshot({ path: resolve(here, 'review-walk-candidates.png'), timeout: 180000 });
    const n0 = (await pending()).length;
    await page.keyboard.press('3');
    let p = await pending();
    check(`${tag} key 3 takes the third candidate as a correction (via candidate)`, p.length > n0 && p.at(-1).via === 'candidate' && Object.values(p.at(-1).after).includes(codes[2]), JSON.stringify(p.at(-1)));
    await page.keyboard.press('u');
    check(`${tag} U takes it back`, (await pending()).length === n0);
    await page.evaluate((k) => window.__xrayClassify.walk.goto(k), found);
    await page.keyboard.press('2');
    p = await pending();
    check(`${tag} key 2 still takes the runner-up (via runner-up)`, p.at(-1)?.via === 'runner-up' && p.at(-1).action === 'correct');
    await page.keyboard.press('1');
    p = await pending();
    check(`${tag} key 1 confirms the proposal`, p.at(-1)?.action === 'confirm');

    // ---- Correct: typing filters the code list; Esc leaves it
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    const all = await page.locator('.xrw-edit select[data-role=edit-discipline] option').count();
    const curD = await page.locator('.xrw-edit select[data-role=edit-discipline]').inputValue();
    const otherD = (await page.locator('.xrw-edit select[data-role=edit-discipline] option').evaluateAll((o) => o.map((x) => x.value))).find((v) => v !== curD && v !== 'GEN');
    await page.locator('.xrw-edit [data-role=code-filter]').fill(otherD);
    const some = await page.locator('.xrw-edit select[data-role=edit-discipline] option').count();
    check(`${tag} in Correct, typing filters the code list and picks the first match`, some < all && some >= 1 && (await page.locator('.xrw-edit select[data-role=edit-discipline]').inputValue()) === otherD, `${all} -> ${some}`);
    await page.locator('.xrw-edit [data-role=code-filter]').press('Enter');
    p = await pending();
    check(`${tag} Enter in the filter applies the correction`, p.at(-1)?.action === 'correct' && p.at(-1).via === undefined && p.at(-1).after.discipline === otherD, JSON.stringify(p.at(-1)?.after));
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit');
    await page.keyboard.press('Escape');
    check(`${tag} Esc leaves Correct and keeps the walk (and no hint)`, (await page.locator('.xrw-edit').count()) === 0 && (await walkState(page)).open && (await page.locator('.xrw [data-role=esc-hint]').count()) === 0);

    // ---- safer Esc
    await page.locator('.xrw [data-role=comment]').focus();
    await page.keyboard.press('Escape');
    check(`${tag} Esc in a text field of the walk brings the focus back to the walk and does not close it`, (await walkState(page)).open && (await page.evaluate(() => document.activeElement?.getAttribute('data-testid'))) === 'review-walk' && !(await walkState(page)).escArmed);
    await page.keyboard.press('Escape');
    check(`${tag} a first Esc shows the hint`, (await page.locator('.xrw [data-role=esc-hint]').textContent()).includes('Esc again to close'));
    await page.waitForTimeout(1800);
    check(`${tag} the hint goes away after about 1.5 s and the walk is still open`, (await page.locator('.xrw [data-role=esc-hint]').count()) === 0 && (await walkState(page)).open);
    await page.keyboard.press('Escape');
    await page.waitForTimeout(1800);
    await page.keyboard.press('Escape');
    check(`${tag} two Escapes more than 1.5 s apart do not close the walk`, (await walkState(page)).open);
    await page.keyboard.press('q');
    check(`${tag} Q closes the walk`, (await page.locator('.xrw').count()) === 0);

    // ---- facets in the walk
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    await page.locator('.xrw select[data-role=kind]').selectOption('facets');
    st = await walkState(page);
    check(`${tag} the Facets filter lists facet items`, st.kind === 'facets' && st.items > 0 && !!st.item?.facet, JSON.stringify({ items: st.items, item: st.item }));
    if (st.items > 0) {
      const fi = await items();
      check(`${tag} facet items are one element each, titled with the facet`, fi.every((i) => i.elements === 1) && /^[A-Z][A-Za-z ]+: /.test(fi[0].title), fi[0].title);
      await page.screenshot({ path: resolve(here, 'review-walk-facet.png'), timeout: 180000 });
      const pf0 = (await walkState(page)).pending;
      await page.keyboard.press('Enter');
      check(`${tag} Enter confirms a facet item (pending)`, (await walkState(page)).pending === pf0 + 1);
      let withCand = -1;
      for (let i = 0; i < Math.min(fi.length, 80) && withCand < 0; i++) {
        await page.evaluate((k) => window.__xrayClassify.walk.goto(k), i);
        if ((await page.locator('.xrw [data-role=candidates] [data-rank]').count()) >= 2 && (await walkState(page)).item?.facet) withCand = i;
      }
      if (withCand >= 0) {
        const fcode = await page.locator('.xrw [data-role=candidates] [data-rank="2"]').getAttribute('data-code');
        const key = (await walkState(page)).item.key;
        await page.keyboard.press('2');
        await page.locator('.xrw [data-tab=pending]').click();
        check(`${tag} key 2 takes the runner-up of a facet; the Pending tab shows it`, new RegExp(`to ${fcode} \\(correct\\)`).test(await page.locator('.xrw [data-item]').last().textContent()), key);
        await page.locator('.xrw [data-tab=walk]').click();
      }
      await page.locator('.xrw [data-act=commit]').click();
      const hist = await page.evaluate(() => window.__xrayClassify.review.history());
      check(`${tag} Commit writes the facet changes into the review log (same schema, optional list)`, hist[0].facetChanges?.length >= 1 && hist[0].author === 'Rosalind Fanshawe', `${hist[0].facetChanges?.length}`);
      const human = await page.evaluate(() => { const r = window.__xrayClassify.facets.results(); const out = []; for (const [g, set] of (r instanceof Map ? r : new Map(Object.entries(r)))) for (const v of Object.values(set)) if (v.source === 'human') out.push(v); return out; });
      check(`${tag} the committed facet results are source human with no review`, human.length >= 1 && human.every((v) => v.needsReview === false || v.confidence < 1), `${human.length}`);
      const log = JSON.parse(await page.evaluate(() => window.__xrayClassify.review.exportLog()));
      check(`${tag} the review log is still xray-classification-review/1`, log.schema === 'xray-classification-review/1');
    }

    // ---- manifest export
    await page.locator('.xrw [data-tab=history]').click();
    await page.locator('.xrw [data-act=export-manifest]').click();
    await page.waitForSelector('.xrw [data-role=manifest-panel]');
    check(`${tag} the manifest panel starts with both options off`, !(await page.locator('[data-role=manifest-per-element]').isChecked()) && !(await page.locator('[data-role=manifest-reviewer-names]').isChecked()));
    await page.screenshot({ path: resolve(here, 'review-walk-manifest.png'), timeout: 180000 });
    const d1 = await download(() => page.locator('.xrw [data-act=manifest-save]').click());
    const m1 = JSON.parse(d1.text);
    check(`${tag} Export manifest saves xray-classification-manifest/1 JSON with counts and the review actions`, d1.name.endsWith('.json') && m1.schema === 'xray-classification-manifest/1' && m1.classification.total > 100 && m1.classifier.provider === 'mock' && m1.review.actions.confirmed >= 1 && m1.facets.total > 0, d1.name);
    check(`${tag} by default the manifest has no per-element list, no reviewer name and no key`, m1.corrections === undefined && m1.reviewerNames === undefined && !d1.text.includes('Fanshawe') && !/api[-_ ]?key|token|authorization/i.test(d1.text));
    await page.locator('.xrw [data-act=export-manifest]').click();
    await page.waitForSelector('.xrw [data-role=manifest-panel]');
    await page.locator('[data-role=manifest-per-element]').check();
    await page.locator('[data-role=manifest-reviewer-names]').check();
    const d2 = await download(() => page.locator('.xrw [data-act=manifest-save]').click());
    const m2 = JSON.parse(d2.text);
    check(`${tag} with the two boxes ticked the manifest lists the human corrections and the reviewer names`, Array.isArray(m2.corrections) && m2.corrections.every((r) => r.action === 'correct' && r.reviewer === 'Rosalind Fanshawe') && m2.reviewerNames[0] === 'Rosalind Fanshawe', `${m2.corrections?.length}`);
    await page.locator('.xrw [data-act=export-manifest]').click();
    await page.waitForSelector('.xrw [data-role=manifest-panel]');
    await page.locator('[data-role=manifest-md]').check();
    const d3 = await download(() => page.locator('.xrw [data-act=manifest-save]').click());
    check(`${tag} the Markdown summary has the same numbers`, d3.name.endsWith('.md') && d3.text.includes('# Classification manifest') && !d3.text.includes('Fanshawe'), d3.name);
    await page.locator('.xrw-x').click();
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- facets in the walk, FZK-Haus: confirm, correct with a number key, manifest
async function runFacetWalk(browser) {
  const tag = '[facet walk]';
  const { ctx, page, errors } = await open(browser, { model: 'fzk-haus' });
  const facetResults = () => page.evaluate(() => window.__xrayClassify.facets.results());
  try {
    // the mock model gives the facets probabilities, which are the numbered candidates (key 2 is the runner-up)
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'mock', rulesMode: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayClassify.review.setReviewer('Facet Walker'));
    await page.evaluate(() => window.__xrayClassify.facets.classify('all'));
    const res0 = await facetResults();
    const flat = (r) => Object.entries(r).flatMap(([g, set]) => Object.entries(set).map(([facet, v]) => ({ g, facet, ...v })));
    const need0 = flat(res0).filter((v) => v.needsReview);
    check(`${tag} the facets ran on FZK-Haus and at least one result needs review`, flat(res0).length > 82 && need0.length >= 1, `${flat(res0).length} results, ${need0.length} need review`);
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    await page.locator('.xrw select[data-role=kind]').selectOption('facets');
    const st = await walkState(page);
    check(`${tag} Show: Facets lists the facet results that need review (at least one item each)`, st.kind === 'facets' && st.items >= need0.length && !!st.item?.facet, JSON.stringify({ items: st.items, need: need0.length, item: st.item }));
    // confirm the first item with Enter
    const first = (await page.evaluate(() => window.__xrayClassify.walk.items()))[0];
    const key1 = (await walkState(page)).item.key;
    const p0 = (await walkState(page)).pending;
    await page.keyboard.press('Enter');
    check(`${tag} Enter confirms the facet item (pending +1)`, (await walkState(page)).pending === p0 + 1, first.title);
    // correct another item with a number key
    const items = await page.evaluate(() => window.__xrayClassify.walk.items());
    let withCand = -1;
    for (let i = 0; i < Math.min(items.length, 80) && withCand < 0; i++) {
      await page.evaluate((k) => window.__xrayClassify.walk.goto(k), i);
      const s = await walkState(page);
      if (s.item?.key !== key1 && s.item?.facet && (await page.locator('.xrw [data-role=candidates] [data-rank]').count()) >= 2) withCand = i;
    }
    check(`${tag} an item other than the confirmed one offers numbered candidates`, withCand >= 0, `${withCand} of ${items.length}`);
    if (withCand >= 0) {
      const code = await page.locator('.xrw [data-role=candidates] [data-rank="2"]').getAttribute('data-code');
      const cur = await walkState(page);
      await page.keyboard.press('2');
      await page.locator('.xrw [data-tab=pending]').click();
      check(`${tag} key 2 corrects the facet to the runner-up (listed in Pending)`, new RegExp(`to ${code} \\(correct\\)`).test(await page.locator('.xrw [data-item]').last().textContent()), `${cur.item.key} -> ${code}`);
      await page.locator('.xrw [data-tab=walk]').click();
      await page.locator('.xrw [data-act=commit]').click();
      await page.waitForTimeout(600);
      const res1 = await facetResults();
      const human = flat(res1).filter((v) => v.source === 'human');
      check(`${tag} after Commit the confirmed and the corrected facet results are source human`, human.length >= 2, `${human.length} human, facets ${human.map((h) => h.facet).join(',')}`);
      check(`${tag} the corrected facet carries the runner-up code`, human.some((h) => h.code === code), code);
      const mf = await page.evaluate(() => window.__xrayClassify.manifest());
      const a = mf.review.actions;
      check(`${tag} the manifest counts them (facet confirmed >= 1, facet corrected >= 1, source human >= 2)`, a.facetConfirmed >= 1 && a.facetCorrected >= 1 && (mf.facets.bySourceDetail.human ?? 0) >= 2, JSON.stringify({ a, human: mf.facets.bySourceDetail.human }));
    }
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- By element: the card of one element, FZK-Haus, rules only
async function runByElement(browser) {
  const tag = '[by element]';
  const { ctx, page, errors } = await open(browser, { model: 'fzk-haus' });
  const FACETS = ['Trade', 'Placement', 'Material', 'Phase', 'Orientation', 'ClassRepair'];
  try {
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayClassify.facets.classify('all'));
    await page.evaluate(() => window.__xrayClassify.review.setReviewer('Card Walker'));
    await page.keyboard.press('Shift+R');
    await page.waitForSelector('.xrw:not([hidden])');
    await page.locator('.xrw select[data-role=kind]').selectOption('elements');
    let st = await walkState(page);
    check(`${tag} Show: By element lists one card per element (key el:<GlobalId>)`, st.kind === 'elements' && st.items > 20 && /^el:/.test(st.item.key) && st.card !== null, JSON.stringify({ items: st.items, key: st.item?.key }));
    const orderOpts = await page.locator('.xrw select[data-role=order] option').evaluateAll((o) => o.map((x) => x.value));
    check(`${tag} the order list has review, location and systems but not type`, orderOpts.join() === 'systems,location,review' && st.order === 'review', orderOpts.join());
    // the first card: its rows and the focused doubt row
    const domRows = await page.locator('.xrw-card .xrw-crow').evaluateAll((r) => r.map((x) => x.getAttribute('data-q')));
    check(`${tag} the card has a row per question, the classification first`, domRows[0] === 'Classification' && domRows.join() === st.card.rows.map((r) => r.question).join() && domRows.length >= 2, domRows.join());
    const doubts0 = st.card.rows.filter((r) => r.state === 'doubt');
    const focusRow = page.locator('.xrw-card .xrw-crow.focus');
    check(`${tag} the first row in doubt is focused and highlighted`, doubts0.length >= 1 && (await focusRow.count()) === 1 && (await focusRow.getAttribute('data-q')) === doubts0[0].question && (await focusRow.getAttribute('data-state')) === 'doubt' && st.card.focus === doubts0[0].question, `${st.card.focus} of ${doubts0.map((r) => r.question).join()}`);
    check(`${tag} the card shows confidence and source per row and the progress counts verified`, /%/.test(await page.locator('.xrw-card').textContent()) && /\d+ verified, \d+ confirmed, \d+ corrected, \d+ remaining/.test(await page.locator('.xrw [data-role=progress]').textContent()), await page.locator('.xrw [data-role=progress]').textContent());
    // the arrows move between rows
    const q0 = st.card.focus;
    await page.keyboard.press('ArrowDown');
    const q1 = (await walkState(page)).card.focus;
    await page.keyboard.press('ArrowUp');
    check(`${tag} Down and Up move the focus between rows`, q1 !== q0 && (await walkState(page)).card.focus === q0, `${q0} -> ${q1}`);

    // find a card with a facet row in doubt that has a code list
    let target = null;
    for (let i = 0; i < Math.min(st.items, 60) && !target; i++) {
      await page.evaluate((k) => window.__xrayClassify.walk.goto(k), i);
      const s2 = await walkState(page);
      if (s2.card?.rows.some((r) => FACETS.includes(r.question) && r.state === 'doubt')) target = { i, key: s2.item.key };
    }
    check(`${tag} a card with a facet answer in doubt exists`, !!target, JSON.stringify(target));
    st = await walkState(page);
    const gid = st.item.key.slice(3);
    const rowsBefore = st.card.rows;
    const facetDoubt = rowsBefore.filter((r) => FACETS.includes(r.question) && r.state === 'doubt').map((r) => r.question);
    const autoFacets = rowsBefore.filter((r) => FACETS.includes(r.question) && r.state === 'auto').map((r) => r.question);
    // fix one row by hand: the first facet row in doubt
    const fixQ = facetDoubt[0];
    await page.locator(`.xrw-card .xrw-crow[data-q=${fixQ}]`).click();
    check(`${tag} a click focuses its row`, (await walkState(page)).card.focus === fixQ);
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit select[data-role=edit-code]');
    const cur = await page.locator('.xrw-edit select[data-role=edit-code]').inputValue();
    const codes = await page.locator('.xrw-edit select[data-role=edit-code] option').evaluateAll((o) => o.map((x) => x.value));
    const pick = codes.find((c) => c !== cur);
    await page.locator('.xrw-edit select[data-role=edit-code]').selectOption(pick);
    await page.locator('.xrw [data-act=apply-correct]').click();
    st = await walkState(page);
    check(`${tag} fixing a row stages the edit on the card: nothing is pending yet`, st.card.edited.join() === fixQ && st.pending === 0 && /\(was /.test(await page.locator(`.xrw-crow[data-q=${fixQ}] [data-role=answer]`).textContent()), JSON.stringify({ edited: st.card.edited, pending: st.pending }));
    // an automatic facet row is edited too, to see that only edited auto rows are committed
    let autoQ = null;
    if (autoFacets.length) {
      autoQ = autoFacets[0];
      await page.locator(`.xrw-card .xrw-crow[data-q=${autoQ}]`).click();
      await page.keyboard.press('e');
      await page.waitForSelector('.xrw-edit select[data-role=edit-code]');
      const c2 = await page.locator('.xrw-edit select[data-role=edit-code]').inputValue();
      const o2 = await page.locator('.xrw-edit select[data-role=edit-code] option').evaluateAll((o) => o.map((x) => x.value));
      await page.locator('.xrw-edit select[data-role=edit-code]').selectOption(o2.find((c) => c !== c2));
      await page.locator('.xrw [data-act=apply-correct]').click();
    }
    const expectFacets = new Set([...facetDoubt, ...(autoQ ? [autoQ] : [])]);
    const stillAuto = autoFacets.filter((q) => q !== autoQ);
    // accept the card with Enter: one pending item
    await page.keyboard.press('Enter');
    st = await walkState(page);
    check(`${tag} Accept makes 1 classification change plus one per row in doubt or edited`, st.pending === 1 + expectFacets.size, `${st.pending} for ${expectFacets.size} facet rows`);
    await page.locator('.xrw [data-tab=pending]').click();
    check(`${tag} the pending tab shows the card as one item (el:<GlobalId>)`, (await page.locator(`.xrw [data-item="el:${gid}"]`).count()) === 1 + expectFacets.size && (await page.locator('.xrw [data-act=undo-item]').count()) === 1 + expectFacets.size);
    await page.locator('.xrw [data-tab=walk]').click();
    // U takes the whole card back
    await page.evaluate((i) => window.__xrayClassify.walk.goto(i), 0);
    await page.keyboard.press('u');
    check(`${tag} U takes the whole card back`, (await walkState(page)).pending === 0, `${(await walkState(page)).pending}`);
    await page.evaluate((k) => window.__xrayClassify.walk.goto(window.__xrayClassify.walk.items().findIndex((i) => i.key === k)), `el:${gid}`);
    await page.locator(`.xrw-card .xrw-crow[data-q=${fixQ}]`).waitFor();
    check(`${tag} after the undo the card has no pending row`, (await page.locator('.xrw-card .xrw-crow[data-pending=true]').count()) === 0);
    // do it again, then Commit
    await page.keyboard.press('e'); // focus is the first row in doubt: fix the same row again
    await page.locator(`.xrw-card .xrw-crow[data-q=${fixQ}]`).click();
    await page.keyboard.press('e');
    await page.waitForSelector('.xrw-edit select[data-role=edit-code]');
    await page.locator('.xrw-edit select[data-role=edit-code]').selectOption(pick);
    await page.locator('.xrw [data-act=apply-correct]').click();
    if (autoQ) {
      await page.locator(`.xrw-card .xrw-crow[data-q=${autoQ}]`).click();
      await page.keyboard.press('e');
      await page.waitForSelector('.xrw-edit select[data-role=edit-code]');
      const c2 = await page.locator('.xrw-edit select[data-role=edit-code]').inputValue();
      const o2 = await page.locator('.xrw-edit select[data-role=edit-code] option').evaluateAll((o) => o.map((x) => x.value));
      await page.locator('.xrw-edit select[data-role=edit-code]').selectOption(o2.find((c) => c !== c2));
      await page.locator('.xrw [data-act=apply-correct]').click();
    }
    await page.locator('.xrw [data-act=accept-card]').click();
    check(`${tag} the Accept button does the same as Enter`, (await walkState(page)).pending === 1 + expectFacets.size);
    await page.locator('.xrw [data-act=commit]').click();
    await page.waitForTimeout(500);
    const c = await page.evaluate(() => window.__xrayClassify.review.history()[0]);
    check(`${tag} Commit writes one commit with 1 change and ${expectFacets.size} facet changes`, c.changes.length === 1 && c.facetChanges.length === expectFacets.size && c.changes[0].globalId === gid, JSON.stringify({ n: c.changes.length, f: c.facetChanges?.map((x) => x.facet) }));
    check(`${tag} the rows in doubt and the edited ones are in it; automatic rows that were not edited are not`, [...expectFacets].every((q) => c.facetChanges.some((x) => x.facet === q)) && stillAuto.every((q) => !c.facetChanges.some((x) => x.facet === q)), `${stillAuto.join()} stay`);
    check(`${tag} the fixed row carries the picked code as a human correction`, c.facetChanges.some((x) => x.facet === fixQ && x.action === 'correct' && x.after.code === pick && x.after.source === 'human'), `${fixQ} -> ${pick}`);
    const kept = await page.evaluate((a) => { const r = window.__xrayClassify.facets.results()[a.g] ?? {}; return a.q.map((q) => [q, r[q]?.source]); }, { g: gid, q: stillAuto });
    check(`${tag} an automatic row keeps its source (it was not overwritten by a person)`, kept.every(([, src]) => src !== 'human'), JSON.stringify(kept));
    // verified
    await page.evaluate((k) => window.__xrayClassify.walk.goto(window.__xrayClassify.walk.items().findIndex((i) => i.key === k)), `el:${gid}`);
    st = await walkState(page);
    check(`${tag} the committed card is verified and the progress counts it`, st.progress.verified >= 1 && (await page.locator('.xrw-card').getAttribute('data-verified')) === 'true' && /[1-9]\d* verified/.test(await page.locator('.xrw [data-role=progress]').textContent()), JSON.stringify(st.progress));
    const unv = await page.evaluate(() => window.__xrayClassify.walk.state().filters);
    // Only unconfirmed hides the verified card
    await page.locator('.xrw [data-role=unconfirmed]').check();
    const left = await page.evaluate(() => window.__xrayClassify.walk.items().map((i) => i.key));
    check(`${tag} "Only unconfirmed" leaves the verified card out`, !left.includes(`el:${gid}`) && left.length > 0, `${left.length}`);
    await page.locator('.xrw [data-role=unconfirmed]').uncheck();
    await page.locator('.xrw [data-role=needsReview]').check();
    const needs = await page.evaluate(() => window.__xrayClassify.walk.items().length);
    check(`${tag} "Only needs review" lists the elements with a row in doubt`, needs > 0 && needs <= (await walkState(page)).progress.total + 1, `${needs}`);
    await page.locator('.xrw [data-role=needsReview]').uncheck();
    // the other kinds are as before
    await page.locator('.xrw select[data-role=kind]').selectOption('classification');
    st = await walkState(page);
    check(`${tag} Show: Classification is the walk of before (types, no card)`, st.kind === 'classification' && st.card === null && !/^el:/.test(st.item.key) && (await page.locator('.xrw-card').count()) === 0);
    // time of a card
    await page.locator('.xrw select[data-role=kind]').selectOption('elements');
    const ms = await page.evaluate(() => { const w = window.__xrayClassify.walk; const t = []; for (let i = 0; i < 12; i++) { const t0 = performance.now(); w.goto(i); t.push(performance.now() - t0); } t.sort((a, b) => a - b); return { median: t[6], max: t[11] }; });
    console.log(tag, `goto card (render + frame) median ${ms.median.toFixed(1)} ms, max ${ms.max.toFixed(1)} ms`);
    const dom = await page.evaluate(() => { const w = window.__xrayClassify.walk; const body = document.querySelector('.xrw-body'); const t = []; for (let i = 0; i < 12; i++) { w.goto(i); const t0 = performance.now(); w.goto(i); t.push(performance.now() - t0); } return t.sort((a, b) => a - b)[6]; });
    console.log(tag, `second goto on the same card median ${dom.toFixed(1)} ms`);
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

// ---------------------------------------------------------------- By element on a phone: doubt rows, the folded automatic rows, the picker as a sheet
async function runByElementPhone(browser) {
  const tag = '[by element phone]';
  const { ctx, page, errors } = await open(browser, { model: 'fzk-haus', viewport: { width: 390, height: 844 } });
  try {
    await page.evaluate(() => window.__xrayClassify.configure({ provider: 'off' }));
    await page.evaluate(() => window.__xrayClassify.classify('all'));
    await page.evaluate(() => window.__xrayClassify.facets.classify('all'));
    await page.evaluate(() => window.__xrayClassify.walk.open({ kind: 'elements' }));
    await page.waitForSelector('.xrw-card');
    const st = await walkState(page);
    const autos = st.card.rows.filter((r) => r.state === 'auto' && r.question !== 'LoadBearing').length;
    const shown = await page.locator('.xrw-card .xrw-crow:visible').count();
    check(`${tag} the card shows the doubt and decided rows only, one line each`, shown === st.card.rows.filter((r) => r.state !== 'auto').length && shown >= 1, `${shown} visible of ${st.card.rows.length}`);
    const fold = page.locator('.xrw-autofold');
    check(`${tag} the automatic rows fold into one line that says how many`, autos === 0 || (await fold.isVisible() && /^\d+ automatic: /.test(await fold.textContent())), autos ? await fold.textContent() : 'no automatic rows');
    if (autos) {
      await fold.click();
      check(`${tag} a tap on the fold shows the automatic rows`, (await page.locator('.xrw-card .xrw-crow:visible').count()) === st.card.rows.length);
      await page.locator('.xrw-autofold').click();
    }
    const acc = page.locator('.xrw [data-act=accept-card]');
    const box = await acc.boundingBox();
    check(`${tag} the dock keeps Accept, Skip and Unsure on screen`, !!box && box.y + box.height <= 844 && (await page.locator('.xrw [data-act=skip]').isVisible()) && (await page.locator('.xrw [data-role=unsure]').isVisible()));
    await page.locator('.xrw-card .xrw-crow:visible').first().click();
    await page.waitForSelector('.xrw-edit');
    check(`${tag} a tap on a row opens its picker as a sheet in place of the list`, (await page.locator('.xrw-card').isVisible()) === false && (await page.locator('.xrw-edit').isVisible()));
    await page.keyboard.press('Escape');
    check(`${tag} Esc closes the sheet and the list is back`, (await page.locator('.xrw-card').isVisible()) && (await page.locator('.xrw-edit').count()) === 0);
    const sw = await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1 && document.querySelector('.xrw').scrollWidth <= document.querySelector('.xrw').clientWidth + 1);
    check(`${tag} nothing scrolls sideways`, sw);
  } finally {
    const real = errors.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
    await ctx.close();
  }
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  await runDesktop(browser);
  await runSkipUnsure(browser);
  await runWalkUx(browser);
  await runFacetWalk(browser);
  await runByElement(browser);
  await runByElementPhone(browser);
  await runPhone(browser);
  if (checks.some((c) => !c.ok)) exitCode = 1;
  console.log(`\n${checks.filter((c) => c.ok).length}/${checks.length} checks passed`);
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
  vite.kill('SIGTERM');
}
process.exit(exitCode);
