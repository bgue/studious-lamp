// Tour of chapter 18B, "Concrete elements" (docs/manual/18b-concrete.md): the Concrete switch, the Bodenplatte's role and mark, the queries over the
// XR_Concrete* sets. Picture: `concrete-sets`.
// Run: node bench/run-smokes.mjs --only tour-18b-concrete
import { startTour, ui } from './lib.mjs';

const tour = await startTour('tour-18b-concrete');
const pane = (page) => page.locator('#dk-pane-classification');
const search = async (page, text) => {
  await page.keyboard.press('Escape');
  await page.mouse.move(900, 500);
  await page.keyboard.press('/');
  await page.keyboard.press('Control+a');
  await page.keyboard.type(text);
  await page.waitForTimeout(1000);
  return (await page.locator('.ab-pop').innerText().catch(() => '')).replace(/\n+/g, ' / ');
};

await tour.step('18B.1 Try it: the Concrete tool, Run: all, the Bodenplatte, the queries', async () => {
  const page = await tour.open('model=fzk-haus');
  // step 1: Concrete is its own experimental tool in the tool strip, off by default
  const drawer = page.locator('#xray-toolbar-drawer [data-testid="concrete-tool"]');
  await ui.tool(page, 'Concrete').click();
  await drawer.waitFor({ timeout: 15000 });
  const conc = drawer.getByLabel('Work out concrete sets');
  tour.check('step 1: "Click the Concrete button in the tool strip ... tick Work out concrete sets" (off by default)', (await conc.count()) === 1 && !(await conc.isChecked()));
  await conc.check();
  await drawer.getByRole('button', { name: 'Run: all' }).click();
  await page.waitForFunction(() => window.__xrayClassify.concrete.stats() !== null, null, { timeout: 180000 });
  await page.waitForTimeout(1500);
  const stats = await drawer.locator('[data-role="concrete-stats"]').innerText();
  tour.check('step 1: "press Run: all": the drawer reports the run', /concrete element/.test(stats), stats);
  const q0 = await search(page, "count where ConcreteElement = 'SLAB_ON_GRADE'");
  tour.check('step 1: "Concrete runs after the facets": the concrete sets are queryable', /\b[1-9]\d* (elements|slabs?)/.test(q0) || /SUMMARY \/ [1-9]/.test(q0), q0.slice(0, 120));
  // step 2: select the Bodenplatte
  const sr = await search(page, 'Bodenplatte');
  tour.check('the search finds the Bodenplatte', /Bodenplatte/.test(sr), sr.slice(0, 100));
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await ui.waitStill(page, 15000);
  const sel = await ui.selection(page);
  tour.check('step 2: "Select the ground slab, named Bodenplatte"', sel.length === 1 && /Bodenplatte/.test(sel[0].name ?? ''), JSON.stringify(sel));
  if (!(await drawer.isVisible())) await ui.tool(page, 'Concrete').click();   // the drawer may have closed when the element was picked
  await drawer.waitFor({ timeout: 15000 });
  await page.waitForTimeout(1200);
  const rows = await drawer.locator('.xc-facet-row').allInnerTexts();
  const txt = rows.map((r) => r.replace(/\s+/g, ' ')).join(' | ');
  tour.check('step 2: "In the Concrete panel read its concrete sets: role SLAB_ON_GRADE, mark SG0-01"', /SLAB_ON_GRADE/.test(txt) && /SG0-01/.test(txt), txt.slice(0, 400));
  tour.check('"Volume" and "FormworkArea" show for the geometry set', /Volume/.test(txt) && /FormworkArea/.test(txt), txt.slice(0, 400));
  await page.mouse.move(700, 120);
  await page.waitForTimeout(600);
  await tour.picture('concrete-sets', { page, element: '#xray-toolbar-drawer' });
  const t3 = await search(page, "count where ConcreteElement = 'SLAB_ON_GRADE'");
  tour.check('step 3: "count where ConcreteElement = \'SLAB_ON_GRADE\'"', /\b\d+\b/.test(t3) && !/^QUERY \/ 0 /.test(t3), t3.slice(0, 140));
  const t4 = await search(page, 'sum XR_ConcreteGeometry.Volume by Storey');
  tour.check('step 4: "sum XR_ConcreteGeometry.Volume by Storey totals the measured concrete per storey"', /Σ Volume|Σ volume|m³/i.test(t4), t4.slice(0, 200));
  const t5 = await search(page, 'where XR_ConcreteSpec.NeedsReview = TRUE');
  tour.check('step 5: "where XR_ConcreteSpec.NeedsReview = TRUE" counts the suggested specs', /elements? match/.test(t5), t5.slice(0, 140));
  const t6 = await search(page, "where XR_ConcreteSpec.ExposureClass contains 'XD'");
  tour.check('"contains tests text: where XR_ConcreteSpec.ExposureClass contains \'XD\'" parses', /elements? match|0 elements/.test(t6) && !/Expected/.test(t6), t6.slice(0, 140));
  await page.keyboard.press('Escape');
  // method and reinforcement
  const t7 = await search(page, "count where ConcreteMethod = 'CAST_IN_PLACE'");
  tour.check('"ConcreteMethod stands for XR_ConcreteMethod.Code": foundations are cast in place', /\b\d+\b/.test(t7), t7.slice(0, 140));
  await page.keyboard.press('Escape');
});

await tour.finish();
