// Shared by the overhead and split smokes: the controls that live in the gear popover of the overhead bar and the "Plan & split" tool
// of the left strip. Selectors stay the same (data-field=overhead-*, data-act=overhead-*); only their popover has to be open.

/** Open the gear popover of the overhead bar (no-op when it is open). */
export async function gear(page) {
  if (!(await page.locator('[data-overhead-pop]').isVisible())) await page.click('[data-act=overhead-gear]');
  await page.waitForSelector('[data-overhead-pop]', { state: 'visible' });
}

/** Close the gear popover (Escape closes only the popover, then the view). */
export async function gearClose(page) {
  if (await page.locator('[data-overhead-pop]').isVisible()) await page.keyboard.press('Escape');
}

/** Open the plan from the "Plan & split" tool of the left strip: how = plan-only | plan-split | plan-close. */
export async function planTool(page, how = 'plan-only') {
  await page.click('.xt-btn-tool[data-tool=plan]');
  await page.click(`[data-act=${how}]`);
}

/** Click a control of the Nearby options (radius chips, Near this, Same level): they sit in a popover under the one-row Nearby strip. */
export async function nbOption(page, selector) {
  if (!(await page.locator('[data-overhead-nearby].open').count())) await page.click('[data-act=overhead-nb-opts]');
  await page.click(selector);
  if (await page.locator('[data-overhead-nearby].open').count()) await page.click('[data-act=overhead-nb-opts]');
}
