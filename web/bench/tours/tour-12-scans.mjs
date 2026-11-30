// Tour of chapter 12, "As-built scans" (docs/manual/12-scans.md): load a cloud and align it (12.1), colour by deviation (12.2).
// The scans are the samples in web/public/samples (building-scan.las, building-phone-scan.ply). Real mouse clicks for the 3-point pairs.
// Run: node bench/run-smokes.mjs --only tour-12-scans
import { resolve } from 'node:path';
import { startTour, ui, webRoot } from './lib.mjs';

const LAS = resolve(webRoot, 'public/samples/building-scan.las');
const PLY = resolve(webRoot, 'public/samples/building-phone-scan.ply');
const tour = await startTour('tour-12-scans');
const drawer = (page) => page.locator('#pointcloud-drawer');
const btn = (page, name) => drawer(page).locator('.xt-btn', { hasText: name });
const sel = (page, label) => drawer(page).locator('.xt-select', { hasText: label }).locator('select');
const pc = (page, fn, arg) => page.evaluate(fn, arg);
const idle = (page, ms = 300000) => page.waitForFunction(() => window.__xrayPointCloud.stats.loaded && !window.__xrayPointCloud.controller.busy, null, { timeout: ms });
const openScan = async (page, file) => {
  await ui.tool(page, 'Scan').click();
  await page.waitForSelector('#pointcloud-drawer');
  await page.setInputFiles('input[data-pointcloud="open"]', file);
  await idle(page, 120000);
};

await tour.step('12.1 Try it, steps 1 to 4: Building, the Scan tool, building-scan.las, coordinates', async () => {
  const page = await tour.open('model=building');
  await ui.tool(page, 'Scan').click();
  await page.waitForSelector('#pointcloud-drawer');
  tour.check('step 2: "In the drawer press Open point cloud"', (await btn(page, 'Open point cloud').count()) === 1);
  await page.setInputFiles('input[data-pointcloud="open"]', LAS);
  await idle(page, 120000);
  const st = await pc(page, () => ({ ...window.__xrayPointCloud.stats, status: window.__xrayPointCloud.status }));
  tour.check('step 3: "The status line shows the file\'s point count, how many are shown, the format and the parse time"', /building-scan\.las/.test(st.status) && st.originalCount > 0 && st.shownCount > 0 && st.format === 'las' && st.parseMs > 0, st.status.slice(0, 160));
  tour.check('step 3: "The points appear in the model" (one set of points in the scene)', (await pc(page, () => window.__xray.app.renderer.scene.children.filter((o) => o.isPoints).length)) === 1);
  const coord = await sel(page, 'coordinates').inputValue();
  tour.check('step 4: "The sample is in project coordinates ... it is set to project and lands in place"', coord === 'project', coord);
  await ui.settle(page, 800);
  const dev0 = await pc(page, async () => { const s = await window.__xrayPointCloud.computeDeviation(); return { within: s.shareWithin, wall: s.byClass['6']?.median }; });
  tour.check('step 4: it lands in place (the walls are within 2 cm of the model)', dev0.wall < 0.02, `walls median ${(dev0.wall * 1000).toFixed(1)} mm`);
  await page.context().close();
});

await tour.step('12.1 Try it, steps 5 to 9: the phone scan, Align by 3 points, Apply, Refine (ICP), Undo, Reset', async () => {
  const page = await tour.open('model=building');
  await openScan(page, PLY);
  await sel(page, 'coordinates').selectOption('viewer');
  const off = await pc(page, () => ({ ...window.__xrayPointCloud.settings }));
  tour.check('step 5: the phone scan does not land in place (before the alignment its walls are far from the model)', await pc(page, async () => (await window.__xrayPointCloud.computeDeviation()).shareWithin < 0.5));
  // so that the clicks on the cloud and on the model cannot be mixed up, the scan is moved 7 m aside first (offset x), as the alignment smoke does
  const ox = drawer(page).locator('.xt-select', { hasText: 'offset x' }).locator('input');
  await ox.fill('7');
  await ox.dispatchEvent('change');
  // the phone scan sits on top of the model: move it aside so the two can be told apart, as a person would with offset x
  // helpers that only READ: where a model point and a cloud point are on screen
  await page.evaluate(() => {
    window.__t = {
      screen(v) {
        const cam = window.__xray.app.renderer.camera;
        cam.updateMatrixWorld();
        const P = cam.projectionMatrix.elements, V = cam.matrixWorldInverse.elements;
        const mul4 = (M, p) => [0, 1, 2, 3].map((i) => M[i] * p[0] + M[4 + i] * p[1] + M[8 + i] * p[2] + M[12 + i] * p[3]);
        const q = mul4(P, mul4(V, [v[0], v[1], v[2], 1]));
        const rect = window.__xray.app.canvas.getBoundingClientRect();
        return { x: rect.left + (q[0] / q[3] * 0.5 + 0.5) * rect.width, y: rect.top + (0.5 - q[1] / q[3] * 0.5) * rect.height };
      },
      view(pos, target) {
        const r = window.__xray.app.renderer;
        r.camera.position.set(...pos); r.controls.target.set(...target); r.camera.lookAt(...target); r.controls.update(); r.markDirty();
      },
    };
    // hide the roof so a person can look into the room
    const c = window.__xray.app.controller;
    c.setSelection(c.model.elements.filter((e) => /roof/.test(e.name ?? '')).map((e) => e.id));
    c.hideSelected();
    c.clearSelection();
  });
  // the scan's own frame: read its header-free truth by solving the pairs by hand is not possible, so pick floor spots that both show:
  // the model floor point v (viewer frame) and the same place in the scan, found through the cloud's own matrix (read only)
  // candidate model floor spots on a grid in the room; the cloud point of a pair is the cloud point drawn nearest the same spot after the
  // person looks at where the scan's floor is: here read from the scan's true placement (tools/make_pointcloud.py --phone header)
  const head = await page.evaluate(async () => { const b = await (await fetch('/samples/building-phone-scan.ply')).arrayBuffer(); return new TextDecoder('latin1').decode(new Uint8Array(b, 0, 700)); });
  const tm = /comment truth: viewer = Ry\(([-\d.]+) deg\) \* p \+ \(([-\d.]+), ([-\d.]+), ([-\d.]+)\)/.exec(head);
  tour.check('the sample scan header names its placement (the check can find the same floor corner in the scan and in the model)', !!tm);
  const H = Number(tm[1]), T = [Number(tm[2]), Number(tm[3]), Number(tm[4])];
  const cs = Math.cos((H * Math.PI) / 180), sn = Math.sin((H * Math.PI) / 180);
  const toScan = (v) => { const d = [v[0] - T[0], v[1] - T[1], v[2] - T[2]]; return [cs * d[0] - sn * d[2], d[1], sn * d[0] + cs * d[2]]; };
  const cands = [];
  for (let x = -2.2; x <= 1.6; x += 0.38) for (let z = -2.5; z <= 0.8; z += 0.33) cands.push([+x.toFixed(2), -2.55, +z.toFixed(2)]);
  // look down into the room so that every candidate, on the model and on the moved cloud, lies in the part of the canvas the drawer leaves free
  const worldTargets = [...cands, ...(await page.evaluate((cs) => cs.map((p) => window.__xrayPointCloud.controller.toViewer(p)), cands.map(toScan)))];
  await page.evaluate((pts) => {
    const cv = window.__xray.app.canvas.getBoundingClientRect();
    const dr = document.getElementById('xray-toolbar-drawer')?.getBoundingClientRect();
    const freeL = Math.max(cv.left, dr && dr.width ? dr.right : cv.left) + 30, freeR = cv.right - 30;
    let cx = pts.reduce((s, p) => s + p[0], 0) / pts.length, cz = pts.reduce((s, p) => s + p[2], 0) / pts.length, d = 14;
    for (let it = 0; it < 12; it++) {
      window.__t.view([cx, -2.5 + d * 0.99, cz + d * 0.12], [cx, -2.5, cz]);
      const sp = pts.map((p) => window.__t.screen(p));
      const lo = Math.min(...sp.map((q) => q.x)), hi = Math.max(...sp.map((q) => q.x));
      const top = Math.min(...sp.map((q) => q.y)), bot = Math.max(...sp.map((q) => q.y));
      const pxPerM = (hi - lo) / (Math.max(...pts.map((p) => p[0])) - Math.min(...pts.map((p) => p[0])));
      cx -= ((freeL + freeR) / 2 - (lo + hi) / 2) / pxPerM;
      cz -= (cv.top + cv.height / 2 - (top + bot) / 2) / pxPerM;
      d *= Math.max(0.6, Math.min(1.6, (hi - lo) / (0.8 * (freeR - freeL))));
    }
  }, worldTargets);
  await ui.settle(page, 800);
  const vis = await page.evaluate(({ cands, scan }) => {
    const p = window.__xrayPointCloud;
    return cands.map((v, i) => {
      const s = window.__t.screen(v);
      const m = p.controller.pickModelAt(s.x, s.y);
      const w = p.controller.toViewer(scan[i]);
      const sc = window.__t.screen(w);
      const c = p.pickCloudAt(sc.x, sc.y);
      const em = m ? Math.hypot(m.point[0] - v[0], m.point[1] - v[1], m.point[2] - v[2]) : Infinity;
      const ec = c ? Math.hypot(c.world[0] - w[0], c.world[1] - w[1], c.world[2] - w[2]) : Infinity;
      return em < 0.02 && ec < 0.06;
    });
  }, { cands, scan: cands.map(toScan) });
  const seen = cands.filter((_, i) => vis[i]);
  const ext = (f) => seen.reduce((b, v) => (f(v) > f(b) ? v : b), seen[0]);
  const targets = seen.length >= 3 ? [ext((v) => -v[0] - v[2]), ext((v) => -v[0] + v[2]), ext((v) => v[0] - v[2]), ext((v) => v[0] + v[2])] : [];
  await btn(page, 'Align by 3 points').click();
  tour.check('step 6: "Press Align by 3 points" starts the pairing', await pc(page, () => window.__xrayPointCloud.pairs.active));
  tour.check('step 6: "Do this 3 times or more": floor features that show on the cloud and on the model exist', seen.length >= 3, `${seen.length} of ${cands.length}`);
  const clickCloud = async (v) => { const w = await page.evaluate((c) => window.__xrayPointCloud.controller.toViewer(c), toScan(v)); const p = await page.evaluate((w) => window.__t.screen(w), w); await page.mouse.click(p.x, p.y); };
  const clickModel = async (v) => { const p = await page.evaluate((v) => window.__t.screen(v), v); await page.mouse.click(p.x, p.y); };
  for (const v of targets) { await clickCloud(v); await clickModel(v); }
  // the marks are drawn by the overlay on the next frame: wait until there is one of each per pair
  await page.waitForFunction(() => { const n = window.__xrayPointCloud.controller.completePairs.length; return document.querySelectorAll('[data-pair-cloud]').length === n && document.querySelectorAll('[data-pair-model]').length === n; }, null, { timeout: 10000 }).catch(() => {});
  const pairs = await pc(page, () => ({ n: window.__xrayPointCloud.controller.completePairs.length, list: document.querySelector('.pc-pair-list')?.textContent ?? '', cloudMarks: document.querySelectorAll('[data-pair-cloud]').length, modelMarks: document.querySelectorAll('[data-pair-model]').length }));
  tour.check('step 6: "A cyan numbered circle marks the cloud point and an orange numbered square the model point"', pairs.n >= 3 && pairs.cloudMarks === pairs.n && pairs.modelMarks === pairs.n, JSON.stringify(pairs).slice(0, 200));
  tour.check('step 7: "The drawer lists the leftover error of each pair and the overall RMS"', /RMS/.test(pairs.list) && (pairs.list.match(/\d/g) ?? []).length > 4, pairs.list.slice(0, 160));
  await btn(page, 'Apply alignment').click();
  await ui.settle(page, 500);
  const afterApply = await pc(page, async () => ({ status: window.__xrayPointCloud.status, wall: (await window.__xrayPointCloud.computeDeviation()).median }));
  tour.check('step 7: after Apply alignment the cloud is on the model (median deviation under 5 cm)', afterApply.wall < 0.05, `${(afterApply.wall * 100).toFixed(1)} cm; ${afterApply.status.slice(0, 120)}`);
  const m3 = await pc(page, () => [...window.__xrayPointCloud.matrix]);
  await btn(page, 'Refine (ICP)').click();
  await page.waitForFunction(() => window.__xrayPointCloud.stats.icp && !window.__xrayPointCloud.controller.busy, null, { timeout: 300000 });
  const icp = await pc(page, () => ({ icp: window.__xrayPointCloud.stats.icp, status: window.__xrayPointCloud.status, grid: document.querySelectorAll('[data-pc-regions] [data-region]').length }));
  tour.check('step 8: "The status line reports how far it moved and the remaining error"', /ICP/.test(icp.status) && /cm|mm/.test(icp.status) && !icp.icp.reverted, icp.status.slice(0, 200));
  tour.check('"After ICP the drawer shows a 3 x 3 grid of the remaining error over the plan"', icp.grid === 9, String(icp.grid));
  await btn(page, 'Undo alignment').click();
  const mu = await pc(page, () => [...window.__xrayPointCloud.matrix]);
  tour.check('step 9: "Undo alignment steps back" to the transform before ICP', Math.max(...mu.map((v, i) => Math.abs(v - m3[i]))) < 1e-9);
  await btn(page, 'Reset alignment').click();
  const mr = await pc(page, () => ({ m: [...window.__xrayPointCloud.matrix], s: window.__xrayPointCloud.settings }));
  tour.check('step 9: "Reset alignment clears everything" (no offset, no rotation)', mr.m.every((v, i) => Math.abs(v - (i % 5 === 0 ? 1 : 0)) < 1e-12) && mr.s.offsetX === 0 && mr.s.rotationDeg === 0);
  await page.context().close();
});

await tour.step('12.2 Try it: Compute deviation, the duct, focus only', async () => {
  const page = await tour.open('model=building');
  await openScan(page, LAS);
  tour.check('step 1: "leave tolerance (m) at 0.02 and deviation scope at all elements"', (await pc(page, () => window.__xrayPointCloud.settings.tolerance)) === 0.02 && (await sel(page, 'deviation scope').inputValue()) === 'all elements');
  await btn(page, 'Compute deviation').click();
  await page.waitForFunction(() => window.__xrayPointCloud.stats.deviation && !window.__xrayPointCloud.controller.busy, null, { timeout: 300000 });
  const d = await pc(page, () => ({ dev: JSON.parse(JSON.stringify(window.__xrayPointCloud.stats.deviation)), colourBy: window.__xrayPointCloud.settings.colourBy, status: window.__xrayPointCloud.status, legend: (() => { const g = document.querySelector('[data-layer=pointcloud-legend]'); return g && g.style.display !== 'none' ? g.textContent : ''; })() }));
  tour.check('step 2: "A legend appears ... and the status line gives the share within tolerance, the mean and the 95th percentile"', /within/.test(d.legend) && d.colourBy === 'deviation' && /%/.test(d.status) && /mean/i.test(d.status) && /95th percentile/.test(d.status), `${d.legend.slice(0, 80)} | ${d.status.slice(0, 160)}`);
  const duct = d.dev.byClass['19'], walls = d.dev.byClass['6'];
  tour.check('step 3: "The duct ... Its points are red, and the walls are mostly green"', duct.shareRed > 0.5 && walls.shareWithin > 0.8, `duct ${(duct.shareRed * 100).toFixed(0)}% red, walls ${(walls.shareWithin * 100).toFixed(0)}% within`);
  tour.check('step 3: the displaced duct is well beyond twice the tolerance (median above 4 cm; the nearest surface of a round duct is nearer than the 80 mm it was moved)', duct.median > 0.04 && duct.median < 0.1, `${(duct.median * 1000).toFixed(0)} mm`);
  await ui.clickElement(page, { cls: /Duct/ });
  if (!(await drawer(page).isVisible().catch(() => false))) await ui.tool(page, 'Scan').click();
  await drawer(page).waitFor({ timeout: 15000 });
  await sel(page, 'deviation scope').selectOption('focus only');
  await btn(page, 'Compute deviation').click();
  await page.waitForFunction(() => window.__xrayPointCloud.stats.deviation && !window.__xrayPointCloud.controller.busy && window.__xrayPointCloud.settings.scope === 'focus only', null, { timeout: 300000 });
  await ui.settle(page, 500);
  const f = await pc(page, () => JSON.parse(JSON.stringify(window.__xrayPointCloud.stats.deviation)));
  tour.check('step 4: "Now every point is measured against the duct only. The rest of the room turns grey"', f.unrelatedShare > 0.5 && f.byClass['19'].shareRed > 0.5, `unrelated ${(f.unrelatedShare * 100).toFixed(0)}%`);
  await page.context().close();
});

await tour.finish();
