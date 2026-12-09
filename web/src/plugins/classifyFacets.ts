// The "Facets" folder of the Classification tab: a switch per facet and the facet values of the selected element, each with its
// confidence and source and a picker to set it by hand (source `manual`). Core: classify/facets/*; docs-features/classify.md, "Facets".

import type { ViewerApp } from '../app';
import { FACET_IDS } from '../classify/facets/defs';
import type { FacetId } from '../classify/facets/defs';
import type { ClassifyService } from '../classify/service';
import { button, check, row } from '../tools/ui';
import { el } from '../ui/dom';
import { buildEpdPanel } from './classifyEpd';
import { buildClassTable } from './classifyTable';

const HINT: Record<FacetId, string> = {
  Trade: 'Who builds it',
  Placement: 'Exterior, interior or on the envelope; load-bearing',
  Material: 'What it is made of',
  Phase: 'When in the job it is built',
  Orientation: 'Which way it points (measured)',
  ClassRepair: 'A better IFC class for generic elements (suggestions only)',
};

export interface FacetsFolder {
  root: HTMLElement;
  /** The table of the selected elements (model classes and facets): mounted in the Selected element block. */
  selected: HTMLElement;
  /** The EPD section (links and library): mounted under the table in the Selected element block. */
  epd: HTMLElement;
  update(): void;
}

export function buildFacetsFolder(app: ViewerApp, svc: ClassifyService): FacetsFolder {
  const root = el('div', 'xc-facets', { 'data-testid': 'classify-facets' });
  const switches = el('div', 'xc-chiprow', { 'data-role': 'facet-switches' });
  const widgets: Array<{ update(): void }> = FACET_IDS.map((f) => {
    const w = check(`${f === 'ClassRepair' ? 'Class repair' : f}${f === 'ClassRepair' ? ' (suggestions)' : ''}`, () => svc.facetOn[f], (v) => svc.setFacetEnabled(f, v));
    w.root.title = HINT[f];
    w.root.dataset['facet'] = f;
    switches.appendChild(w.root);
    return w;
  });
  const msg = el('div', 'xt-note');
  const epd = buildEpdPanel(app, svc);
  const table = buildClassTable(app, svc, (t) => { msg.textContent = t; });
  const runRow = row(
    button('Re-run facets: selection', () => run('selection'), { title: 'Work out the facets of the selected elements' }),
    button('Re-run facets: all', () => run('all'), { title: 'Work out the facets of every element' }),
  );
  root.append(switches, runRow, msg); // the selected element's rows (sel) are mounted by the Selected element block of the tab

  const run = (target: 'selection' | 'all'): void => {
    msg.textContent = '';
    if (target === 'selection' && app.selection.length === 0) { msg.textContent = 'Select elements in the model first.'; return; }
    void svc.classifyFacets(target).then(
      (r) => { msg.textContent = r ? `Facets done: ${r.stats.calls} request${r.stats.calls === 1 ? '' : 's'}, ${r.stats.needsReview} need review.` : ''; svc.notify(); },
      (e: unknown) => { msg.textContent = e instanceof Error ? e.message : String(e); },
    );
  };

  const update = (): void => {
    for (const w of widgets) w.update();
    table.update();
    epd.update();
  };
  update();
  return { root, selected: table.root, epd: epd.root, update };
}
