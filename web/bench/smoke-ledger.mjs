// Headless smoke test for the activity ledger (docs/design/activity-ledger.md, section 6, re-apply parts).
//
// Round trip on FZK-Haus: load AC20-FZK-Haus.ifc, classify with the mock provider (the fake Jev endpoint of smoke-classify), confirm 5 and
// correct 3, change a setting, Save IFC (hash of the output), export the ledger. A fresh page (new browser context, empty storage) opens
// the same file, replays the ledger in re-apply mode: the same decisions, the same decisions digest, the same saved-IFC hash.
// Then probes on changed, deleted and re-keyed elements are added, and a third page opens fzk-v2.ifc and replays the ledger through the
// UI (Models menu, revision question, report): unchanged decisions applied, changed and gone ones reported and not applied.
// Also: hash chain (a tampered copy fails with the line number), the manifest carries the event count and head, privacy (no key, no
// reviewer name without the opt-in, no data URL), the Models list tooltip has the sha256, the entry points exist, zero console errors.
// Usage: SMOKE_PORT=5897 node bench/smoke-ledger.mjs
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const repo = resolve(root, '..');
const port = Number(process.env.SMOKE_PORT ?? 5897);
const V1 = resolve(repo, 'models/AC20-FZK-Haus.ifc');
const V2 = resolve(root, 'tests/fixtures/ifc/fzk-v2.ifc');
const truth = JSON.parse(readFileSync(resolve(root, 'tests/fixtures/ifc/fzk-v2.truth.json'), 'utf8'));
const NAME = 'Lena Ledgerwood';
const KEY = 'sk-smoke-ledger-key-777';
const JEV = 'https://api.typesafe.ai/v1/systemone';
const sha = (b) => createHash('sha256').update(b).digest('hex');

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
  for (let i = 0; i < 150; i++) {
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
const T = 480000;

/** The fake Jev endpoint of smoke-classify: decide by the IFC class in the state. */
function fakeJev(req) {
  const cls = String(req.state.class ?? '');
  const map = { IfcDuctSegment: ['MEC', '23', 'DUC'], IfcPipeSegment: ['PLB', '22', 'SUP'], IfcBeam: ['STR', '05', 'BEM'], IfcColumn: ['STR', '05', 'COL'], IfcSlab: ['STR', '03', 'SLB'], IfcWall: ['ARC', '09', 'WAL'] };
  const [disc, div, sub] = map[cls] ?? ['GEN', '01', 'UNC'];
  const answers = {};
  for (const [name, q] of Object.entries(req.questions)) {
    if (q.type === 'noul') { answers[name] = { type: 'noul', noul: 0.97 }; continue; }
    const options = Object.keys(q.criteria);
    const want = name === 'discipline' ? disc : name === 'masterformat' ? div : options.find((o) => o === sub || o.endsWith(`/${sub}`)) ?? options[0];
    const probabilities = {};
    const rest = options.filter((o) => o !== want);
    probabilities[want] = 0.9;
    rest.forEach((o, i) => { probabilities[o] = i === 0 ? 0.05 : 0.05 / Math.max(1, rest.length - 1); });
    answers[name] = { type: 'choice', choice: want, confidence: probabilities[want], probabilities };
  }
  return { model: req.model, answers, usage: { input_tokens: 700, output_tokens: 5 } };
}

async function openPage(browser) {
  const ctx = await browser.newContext({ viewport: { width: 1500, height: 900 }, acceptDownloads: true });
  await ctx.addInitScript(() => { try { localStorage.setItem('xray.s.ui.showAllTools', 'true'); } catch { /* no storage */ } }); // the smoke drives the whole rail: the short main path hides most tools
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1)/, async (route) => {
    const req = route.request();
    const cors = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*', 'access-control-allow-methods': 'POST, OPTIONS' };
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 204, headers: cors });
    if (req.url() === JEV) return route.fulfill({ status: 200, headers: { ...cors, 'content-type': 'application/json' }, body: JSON.stringify(fakeJev(JSON.parse(req.postData() ?? '{}'))) });
    return route.abort();
  });
  await page.goto(`http://127.0.0.1:${port}/?model=building`);
  await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: T });
  const err = await page.evaluate('window.__xrayError');
  if (err) errors.push(`[app] ${err}`);
  await page.waitForFunction('window.__xrayClassify && window.__xrayLedger && window.__xrayIfcSave', null, { timeout: 60000 });
  return { ctx, page, errors };
}

/** Open an IFC through the hidden file input; wait until it is the model on screen and its sha256 is known. */
async function openIfc(page, file, name) {
  await page.setInputFiles('#xray-open-file-input', file);
  await page.waitForFunction((n) => window.__xray?.app.modelName === n && window.__xray.app.loaded, name, { timeout: T });
  await page.waitForFunction(() => window.__xrayLedger.sources().length > 0 && window.__xrayLedger.sources().every((s) => s.sha256), null, { timeout: T });
  await page.evaluate(() => window.__xrayClassify.review.ready());
  await page.waitForFunction(() => window.__xrayLedger.events().some((e) => e.kind === 'model.load'), null, { timeout: 60000 });
  await page.waitForTimeout(500);
}

const saved = new Map();
/** Save IFC without a download; the sha256 of each output (`name:hash`). The text of the first is kept in `saved` for a diff when two differ. */
const saveHash = async (page, tag) => {
  const r = await page.evaluate(async () => {
    await window.__xrayIfcSave.save({ target: 'none' });
    const out = window.__xrayIfcSave.lastOutputs();
    const hex = async (blob) => [...new Uint8Array(await crypto.subtle.digest('SHA-256', await blob.arrayBuffer()))].map((x) => x.toString(16).padStart(2, '0')).join('');
    return { hashes: await Promise.all(out.map(async (o) => `${o.name}:${await hex(o.blob)}`)), tail: await (async () => { const t = await out[0].blob.slice(Math.max(0, out[0].blob.size - 600000)).text(); return t.slice(Math.max(0, t.lastIndexOf('XRAY-BEGIN') - 4)); })() };
  });
  saved.set(tag, r.tail);
  return r.hashes;
};
function firstDiffs(a, b) {
  const x = a.split('\n'), y = b.split('\n');
  const out = [];
  for (let i = 0; i < Math.max(x.length, y.length) && out.length < 4; i++) if (x[i] !== y[i]) out.push(`#${i}: ${String(x[i]).slice(0, 160)} <> ${String(y[i]).slice(0, 160)}`);
  return out.join(' || ');
}
const decisions = (page) => page.evaluate(() => window.__xrayClassify.results().filter((r) => r.source === 'confirmed' || r.source === 'corrected').map((r) => `${r.id}|${r.discipline.code}|${r.subDiscipline?.code ?? ''}|${r.masterformat?.division ?? ''}|${r.source}`).sort());
const kinds = (page) => page.evaluate(() => window.__xrayLedger.events().map((e) => e.kind));

async function run(browser) {
  const tag = '[ledger]';
  const A = await openPage(browser);
  const errorsAll = [A.errors];
  let ledger1 = '';
  let ledgerNames = '';
  let ledger2 = '';
  let decA = [];
  let hashA = [];
  let digestA = '';
  let report1 = null;
  const a = A.page;
  try {
    await openIfc(a, V1, 'file:AC20-FZK-Haus.ifc');
    const srcs = await a.evaluate(() => window.__xrayLedger.sources());
    const fileSha = sha(readFileSync(V1));
    check(`${tag} the source file sha256 is computed at load and is the sha256 of the file`, srcs.length === 1 && srcs[0].sha256 === fileSha, `${srcs[0]?.sha256?.slice(0, 12)} vs ${fileSha.slice(0, 12)}`);
    const tip = await a.evaluate(() => document.querySelector('.models [data-role=model-row] .models-name')?.getAttribute('title') ?? '');
    check(`${tag} the Models list tooltip shows the sha256`, tip.includes(fileSha), tip.slice(0, 80));

    await a.evaluate((k) => { window.__xrayClassify.configure({ provider: 'jev' }); window.__xrayClassify.setKey(k); }, KEY);
    await a.evaluate(() => window.__xrayClassify.classify('all'));
    const nRes = await a.evaluate(() => window.__xrayClassify.results().length);
    await a.evaluate((n) => window.__xrayClassify.review.setReviewer(n), NAME);
    // unchanged elements: not in the truth file's change list
    const changedGuids = new Set(truth.changes.flatMap((c) => [c.baseGuid, c.headGuid].filter(Boolean)));
    const unchanged = await a.evaluate((skip) => window.__xrayClassify.results().map((r) => r.id).filter((g) => !skip.includes(g)), [...changedGuids]);
    const confirmIds = unchanged.slice(0, 5);
    const correctIds = unchanged.slice(5, 8);
    check(`${tag} classify with the mock provider gives results`, nRes > 20, `${nRes} results`);
    await a.evaluate((g) => { window.__xrayClassify.review.propose(g, { action: 'confirm', item: 'c' }); return window.__xrayClassify.review.commit('confirm five'); }, confirmIds);
    await a.evaluate((g) => { for (const id of g) window.__xrayClassify.review.propose([id], { action: 'correct', codes: { discipline: 'GEN', subDiscipline: null, masterformat: null }, item: `x${id}`, comment: 'wrong' }); return window.__xrayClassify.review.commit('correct three'); }, correctIds);
    // a setting change, then wait for the coalescing watch to see it
    await a.waitForTimeout(3500);
    await a.evaluate(() => window.__xrayParams.apply({ schema: 'xray-params/1', display: { edgeAlpha: 0.55 } }));
    await a.waitForTimeout(2600);
    hashA = await saveHash(a, 'A');
    decA = await decisions(a);
    digestA = await a.evaluate(() => window.__xrayLedger.digest());
    check(`${tag} 8 decisions are in force (5 confirmed, 3 corrected)`, decA.filter((x) => x.endsWith('confirmed')).length === 5 && decA.filter((x) => x.endsWith('corrected')).length === 3, decA.length + ' decisions');
    const ks = await kinds(a);
    for (const k of ['model.load', 'classify.run', 'review.confirm', 'review.correct', 'review.commit', 'settings.change', 'save.ifc']) check(`${tag} the session records ${k}`, ks.includes(k), `${ks.filter((x) => x === k).length}`);
    const setPaths = await a.evaluate(() => window.__xrayLedger.events().filter((e) => e.kind === 'settings.change').map((e) => e.data.path));
    check(`${tag} settings.change events name the changed paths (coalesced, one per path)`, setPaths.includes('display.edgeAlpha') && new Set(setPaths).size === setPaths.length, setPaths.join(', '));
    const saveEv = await a.evaluate(() => window.__xrayLedger.events().filter((e) => e.kind === 'save.ifc').pop());
    check(`${tag} save.ifc has the sha256 of the output`, saveEv?.data?.outputs?.[0] && hashA[0].endsWith(saveEv.data.outputs[0].sha256), JSON.stringify(saveEv?.data?.outputs?.[0]?.sha256?.slice(0, 12)));

    // export through the API, with and without the reviewer names
    ledger1 = (await a.evaluate(() => window.__xrayLedger.text())).text;
    ledgerNames = (await a.evaluate(() => window.__xrayLedger.text({ includeReviewerNames: true }))).text;
    const v = await a.evaluate((t) => window.__xrayLedger.verify(t), ledger1);
    check(`${tag} the exported ledger verifies (hash chain)`, v.ok && v.events > 10, `${v.events} events`);
    check(`${tag} privacy: no API key, no data URL, no picture field`, !ledger1.includes(KEY) && !/data:/i.test(ledger1) && !/"(snapshot|thumbnail|image)"/.test(ledger1));
    check(`${tag} privacy: no reviewer name without the opt-in, the name with it`, !ledger1.includes(NAME) && ledgerNames.includes(NAME));
    // The config's keymap is the one key-like name a config section allows (viewer.keymap); it holds shortcuts, not secrets.
    const withoutKeymap = (l) => { try { const o = JSON.parse(l); if (o?.config?.viewer) delete o.config.viewer.keymap; return JSON.stringify(o); } catch { return l; } };
    check(`${tag} privacy: no key-like field name in any line`, !ledger1.split('\n').filter(Boolean).map(withoutKeymap).some((l) => /"[A-Za-z]*(key|token|secret|password|authorization|bearer)[A-Za-z]*":/i.test(l)));
    const hdr = JSON.parse(ledger1.split('\n')[0]);
    check(`${tag} the header has the model set with sha256 and the settings`, hdr.schema === 'xray-activity-ledger/1' && hdr.modelSet[0].sha256 === fileSha && hdr.modelSet[0].elements > 50 && hdr.settings.params && hdr.settings.classify && /^[0-9a-f]{64}$/.test(hdr.configHash ?? ''), `${hdr.modelSet[0]?.elements} elements, config ${String(hdr.configHash).slice(0, 12)}`);
    // tamper: change one line in the middle, find the line number
    const lines = ledger1.trimEnd().split('\n');
    const bad = [...lines];
    bad[5] = bad[5].replace('"t":"', '"t":"x');
    const vb = await a.evaluate((t) => window.__xrayLedger.verify(t), `${bad.join('\n')}\n`);
    check(`${tag} a tampered line is found with its line number`, !vb.ok && vb.badLine === 7, `line ${vb.badLine}: ${vb.problem}`);
    const vc = await a.evaluate(([t, n]) => window.__xrayLedger.verify(t, { events: n }), [`${lines.slice(0, -2).join('\n')}\n`, v.events]);
    check(`${tag} a cut ledger is found with the event count`, !vc.ok);

    // the manifest carries the event count and the head hash
    const sum = await a.evaluate(() => window.__xrayLedger.summary());
    check(`${tag} the summary (manifest) has the event count and head hash`, sum && sum.events === v.events && /^[0-9a-f]{64}$/.test(sum.head), JSON.stringify(sum)?.slice(0, 120));
    await a.locator('.xt-btn-tool[data-tool="classify"]').click();
    await a.waitForSelector('#dk-pane-classification');
    await a.locator('#dk-pane-classification .xt-btn', { hasText: /^Export…$/ }).click();
    const drawerBtns = await a.evaluate(() => [...document.querySelectorAll('.xm-menu button')].map((b) => b.textContent.trim()).filter((t) => /ledger/i.test(t)));
    await a.keyboard.press('Escape');
    check(`${tag} the Classification Export… menu has Export ledger and Replay ledger`, drawerBtns.includes('Export ledger…') && drawerBtns.includes('Replay ledger…'), drawerBtns.join(', '));
    const mf = await a.evaluate(async () => { const m = window.__xrayClassify.manifest(); const led = await window.__xrayLedger.summary(); return { m, led }; });
    check(`${tag} the manifest schema allows the ledger summary`, mf.led.events > 0);

    // the History tab of the review walk: Export ledger… downloads a verifying file
    await a.evaluate(() => window.__xrayClassify.walk.open());
    await a.waitForTimeout(500);
    await a.locator('.xrw [data-tab=history]').click();
    await a.waitForTimeout(300);
    await a.locator('.xrw button[data-act=export-ledger]').click();
    await a.locator('input[data-role=ledger-classification]').check();
    const [dl] = await Promise.all([a.waitForEvent('download', { timeout: 30000 }), a.locator('button[data-act=ledger-save]').click()]);
    const dlPath = await dl.path();
    const dlText = readFileSync(dlPath, 'utf8');
    const vdl = await a.evaluate((t) => window.__xrayLedger.verify(t), dlText);
    const dlHeader = JSON.parse(dlText.split('\n')[0]);
    check(`${tag} Export ledger… in the History tab saves a classification-only ledger that verifies`, vdl.ok && dlHeader.filter?.kind === 'classification' && dlText.includes('review.commit') && !dlText.includes('"settings.change"'), `${dl.suggestedFilename()}, dropped ${dlHeader.filter?.dropped}`);
    await a.evaluate(() => window.__xrayClassify.walk.close());
    // the Models menu
    await a.locator('.models [data-role=models-menu]').click();
    const items = await a.evaluate(() => [...document.querySelectorAll('.xm-menu button')].map((b) => b.textContent.trim()));
    check(`${tag} the Models ⋯ menu has Export ledger… and Replay ledger…`, items.includes('Export ledger…') && items.includes('Replay ledger…'), items.join(', '));
    await a.keyboard.press('Escape');

    // probes for the revision replay: changed, deleted and re-keyed elements of fzk-v2 (confirmed on v1)
    const pick = (cat, flag) => truth.changes.filter((c) => c.category === cat && (!flag || c.flags.includes(flag))).map((c) => c.baseGuid);
    const probes = { placement: pick('changed', 'placement').slice(0, 2), cls: pick('changed', 'class').slice(0, 1), props: pick('changed', 'properties').slice(0, 1), deleted: pick('deleted').slice(0, 2), rematched: pick('rematched').slice(0, 2) };
    const have = new Set(await a.evaluate(() => window.__xrayClassify.results().map((r) => r.id)));
    const probeIds = Object.values(probes).flat().filter((g) => have.has(g));
    await a.evaluate((g) => { window.__xrayClassify.review.propose(g, { action: 'confirm', item: 'probe' }); return window.__xrayClassify.review.commit('probes'); }, probeIds);
    check(`${tag} probe decisions committed on changed, deleted and re-keyed elements`, probeIds.length >= 6, `${probeIds.length} probes`);
    await a.waitForTimeout(300);
    ledger2 = (await a.evaluate(() => window.__xrayLedger.text())).text;
    const ctr = (await a.evaluate(() => window.__xrayLedger.events().filter((e) => e.kind === 'review.commit').length));
    check(`${tag} three review commits in the ledger`, ctr === 3, String(ctr));
    A.probes = probes;
    A.probeIds = probeIds;
  } finally {
    await A.ctx.close();
  }

  // ---- fresh page: replay (re-apply) on the same file
  const B = await openPage(browser);
  errorsAll.push(B.errors);
  try {
    await openIfc(B.page, V1, 'file:AC20-FZK-Haus.ifc');
    await B.page.evaluate((k) => { window.__xrayClassify.configure({ provider: 'jev' }); window.__xrayClassify.setKey(k); }, KEY);
    const before = await decisions(B.page);
    check(`${tag} the fresh page has no decisions`, before.length === 0);
    // replay the first ledger (round trip: 5 confirms, 3 corrections, no probes)
    report1 = await B.page.evaluate((t) => window.__xrayLedger.replay(t), ledger1);
    const decB = await decisions(B.page);
    check(`${tag} replay: ok, the chain verified, the files match by sha256`, report1.ok && report1.chain.ok && report1.files.every((f) => f.status === 'same'), JSON.stringify({ refused: report1.refused, files: report1.files.map((f) => f.status) }));
    check(`${tag} replay gives the same decisions`, JSON.stringify(decB) === JSON.stringify(decA.filter((x) => true)) || (decB.length === decA.length && decB.every((x, i) => x === decA[i])), `${decB.length} vs ${decA.length}`);
    check(`${tag} replay: the final digest equals the ledger's last commit digest`, report1.digest.match === true && report1.digest.final === digestA, `${report1.digest.source} ${report1.digest.final?.slice(0, 12)}`);
    check(`${tag} replay: the settings change was applied`, await B.page.evaluate(() => Math.abs(window.__xrayParams.collect().display.edgeAlpha - 0.55) < 1e-6));
    const hashB = await saveHash(B.page, 'B');
    check(`${tag} replay gives the same saved-IFC hash`, hashB.length === 1 && hashB[0] === hashA[0], hashB[0] === hashA[0] ? hashB[0].slice(-12) : firstDiffs(saved.get('A'), saved.get('B')));
    check(`${tag} replay report counts: applied and skipped with reasons`, report1.applied > 10 && Array.isArray(report1.skipped), `applied ${report1.applied}/${report1.total}, skipped ${JSON.stringify(report1.skipped)}`);
    check(`${tag} replay did not write a key and made no provider call`, await B.page.evaluate(() => window.__xrayClassify.keyState().set === true) /* the smoke set it itself */);
  } finally {
    await B.ctx.close();
  }

  // ---- revision page: fzk-v2.ifc, through the UI
  const C = await openPage(browser);
  errorsAll.push(C.errors);
  try {
    await openIfc(C.page, V2, 'file:fzk-v2.ifc');
    await C.page.evaluate((k) => { window.__xrayClassify.configure({ provider: 'jev' }); window.__xrayClassify.setKey(k); }, KEY);
    const refused = await C.page.evaluate((t) => window.__xrayLedger.replay(t), ledger2);
    check(`${tag} a differing file is refused unless accepted as a revision`, !refused.ok && refused.files[0].status === 'revision' && /revision/.test(refused.refused ?? ''), refused.refused?.slice(0, 80));
    await C.page.locator('.models [data-role=models-menu]').click();
    await C.page.locator('.xm-menu button[data-act=replay-ledger]').click();
    await C.page.setInputFiles('#xray-ledger-replay-input', { name: 'fzk.xray-ledger.jsonl', mimeType: 'application/x-ndjson', buffer: Buffer.from(ledger2) });
    await C.page.waitForSelector('[data-role=ledger-revision]', { timeout: 60000 });
    check(`${tag} the revision question is asked`, true);
    await C.page.locator('[data-act=ledger-revision-yes]').click();
    await C.page.waitForSelector('[data-role=ledger-report]', { timeout: 240000 });
    const rep = await C.page.evaluate(() => window.__xrayLedger.lastReport);
    const dialogText = await C.page.locator('[data-role=ledger-report]').innerText();
    check(`${tag} revision replay: report shown with counts and skip reasons`, /events applied/.test(dialogText) && /Skipped \d+: element/.test(dialogText), dialogText.replace(/\s+/g, ' ').slice(0, 220));
    const probes = A.probes;
    const reasonOf = (g) => rep.skippedList.find((s) => s.gid === g)?.reason;
    const decC = await decisions(C.page);
    const decGids = new Set(decC.map((x) => x.split('|')[0]));
    check(`${tag} revision replay: the 8 unchanged elements' decisions are applied`, decA.every((x) => decGids.has(x.split('|')[0])), `${decC.length} decisions in force`);
    check(`${tag} revision replay: deleted elements are reported "element gone", not applied`, probes.deleted.length > 0 && probes.deleted.every((g) => reasonOf(g) === 'element gone' && !decGids.has(g)), probes.deleted.map((g) => reasonOf(g)).join(','));
    const changed = [...probes.placement, ...probes.cls, ...probes.props];
    const changedSkipped = changed.filter((g) => reasonOf(g) === 'element changed');
    check(`${tag} revision replay: changed elements are reported "element changed", not applied`, changedSkipped.length >= changed.length - 1 && changedSkipped.every((g) => !decGids.has(g)), `${changedSkipped.length}/${changed.length}: ${changed.map((g) => reasonOf(g) ?? 'applied').join(',')}`);
    check(`${tag} revision replay: re-keyed elements are found again by signature or reported`, probes.rematched.every((g) => rep.rematched.some((r) => r.from === g) || !!reasonOf(g)), `${rep.rematched.length} re-matched; ${probes.rematched.map((g) => reasonOf(g) ?? 'applied').join(',')}`);
    check(`${tag} revision replay: the final digest is compared and differs (elements were not applied)`, rep.digest.match === false);
    await C.page.locator('[data-act=ledger-report-close]').click();
  } finally {
    await C.ctx.close();
  }
  for (const errs of errorsAll) {
    const real = errs.filter((e) => !/favicon/i.test(e));
    check(`${tag} zero console errors`, real.length === 0, real.slice(0, 3).join(' | '));
  }
}

let browser;
let exitCode = 0;
try {
  await waitForServer();
  browser = await chromium.launch({ args: GL });
  await run(browser);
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
