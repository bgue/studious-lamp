// The Concrete tool (experimental): the concrete sets (XR_Concrete*) and the rebar mapping round trip, out of the general Classification
// flow. The drawer holds the switch, the two run buttons, the stats of the last run, the element id block (identity.ts) and the Concrete
// rows of the selected element. Core: classify/concrete/*, identity/*; docs-features/classify.md, "Concrete tool".
// APIs unchanged: window.__xrayClassify.concrete and window.__xrayIdentity.

import type { AppPlugin, ViewerApp } from '../app';
import { classifyService } from './classify';
import { buildIdentityBlock, disposeIdentityBlock, refreshIdentityBlocks } from './identity';
import { CONCRETE_FACET_IDS, METHOD_CODES, REINFORCEMENT_CODES, ROLE_CODES } from '../classify/concrete/defs';
import type { ConcreteCode, ConcreteFacetId } from '../classify/concrete/defs';
import type { ClassifyService } from '../classify/service';
import { registerTool } from '../tools/registry';
import { ICONS } from '../tools/icons';
import { button, check, note, row, section } from '../tools/ui';
import { el } from '../ui/dom';

const PICK: Partial<Record<ConcreteFacetId, readonly ConcreteCode[]>> = { ConcreteElement: ROLE_CODES, ConcreteMethod: METHOD_CODES, ConcreteReinforcement: REINFORCEMENT_CODES };
const SHOW: Record<ConcreteFacetId, readonly string[]> = {
  ConcreteGeometry: ['Volume', 'FormworkArea', 'Thickness', 'SectionShape'], ConcreteElement: ['Mark', 'HostGroup'], ConcreteMethod: [],
  ConcreteSpec: ['ExposureClass', 'CoverNominal'], ConcreteReinforcement: ['Scheme', 'RatioEstimate'],
};

const CSS = `
[data-testid="concrete-tool"] .xcn-row{display:grid;grid-template-columns:minmax(0,1fr);gap:2px;padding:5px 0;border-top:1px solid var(--sb-line,#262d3a)}
[data-testid="concrete-tool"] .xcn-row .xc-facet-name{font-weight:600}
[data-testid="concrete-tool"] .xcn-row .xc-review{color:#e0a526}
[data-testid="concrete-tool"] .xcn-pick{justify-self:start;max-width:100%;background:#0e1218;color:var(--sb-fg,#dfe6ee);color-scheme:dark;border:1px solid #2d3748;border-radius:3px;padding:2px 4px;font:inherit}
[data-testid="concrete-tool"] .xc-identity-host{margin-top:2px}
`;
let styled = false;
function ensureStyle(): void {
  if (styled || document.getElementById('xray-concrete-style')) return;
  styled = true;
  const st = document.createElement('style');
  st.id = 'xray-concrete-style';
  st.textContent = CSS;
  document.head.appendChild(st);
}

/** The panel of the tool: returns its cleanup. */
export function buildConcretePanel(container: HTMLElement, app: ViewerApp, svc: ClassifyService): () => void {
  ensureStyle();
  container.setAttribute('data-testid', 'concrete-tool');
  const sw = check('Work out concrete sets', () => svc.concreteOn, (v) => svc.setConcreteEnabled(v));
  sw.root.title = 'The XR_Concrete* sets of concrete elements: role, method, spec, reinforcement, measured geometry';
  sw.root.dataset['facet'] = 'Concrete';
  const msg = el('div', 'xt-note', { role: 'status', 'data-role': 'concrete-message' });
  const stats = el('div', 'xt-status', { 'data-role': 'concrete-stats' });
  const run = (target: 'selection' | 'all'): void => {
    msg.textContent = '';
    if (!svc.concreteOn) { msg.textContent = 'Turn on "Work out concrete sets" first.'; return; }
    if (target === 'selection' && app.selection.length === 0) { msg.textContent = 'Select elements in the model first.'; return; }
    void svc.classifyFacets(target).then(
      (r) => { msg.textContent = r ? 'Done.' : ''; svc.notify(); },
      (e: unknown) => { msg.textContent = e instanceof Error ? e.message : String(e); },
    );
  };
  const bSel = button('Run: selection', () => run('selection'), { title: 'Work out the concrete sets of the selected elements' });
  const bAll = button('Run: all', () => run('all'), { title: 'Work out the concrete sets of every element' });
  const identity = buildIdentityBlock();
  const sel = el('div', 'xc-facet-sel', { 'data-role': 'facet-selected' });
  container.append(
    note('Experimental: results and file formats may change.'),
    sw.root, row(bSel, bAll), msg, stats,
    identity,
    section('Selected element'), sel,
  );

  const paintStats = (): void => {
    const s = svc.lastConcreteStats;
    stats.textContent = !svc.concreteOn ? 'Off. Nothing is written to the model.'
      : !s ? 'No run yet.'
        : `${s.elements} concrete element${s.elements === 1 ? '' : 's'}, ${s.calls} request${s.calls === 1 ? '' : 's'}, ${s.needsReview} need review${s.errors.length ? `, ${s.errors.length} error${s.errors.length === 1 ? '' : 's'}` : ''}.`;
    stats.title = s?.errors.join('\n') ?? '';
  };
  const paintSelected = (): void => {
    sel.replaceChildren();
    const ids = app.selection;
    if (ids.length !== 1) { sel.appendChild(el('div', 'xt-note', undefined, ids.length === 0 ? 'Select one element to see its concrete sets.' : 'Select a single element to see its concrete sets.')); return; }
    if (!svc.concreteOn) { sel.appendChild(el('div', 'xt-note', undefined, 'Turn on "Work out concrete sets" and run to see them.')); return; }
    const id = ids[0]!;
    const set = svc.concreteOf(id);
    let any = false;
    for (const f of CONCRETE_FACET_IDS) {
      const r = set[f];
      if (!r) continue;
      any = true;
      const line = el('div', 'xc-facet-row xcn-row', { 'data-facet': f });
      line.appendChild(el('span', 'xc-facet-name', undefined, f.replace('Concrete', 'Concrete ')));
      const extra = SHOW[f].filter((k) => r.fields[k] !== undefined).map((k) => `${k} ${r.fields[k]}`).join(', ');
      line.appendChild(el('span', `xc-facet-val${r.needsReview ? ' xc-review' : ''}`, { 'data-role': 'value' }, `${r.code}${extra ? ` (${extra})` : ''}`));
      line.appendChild(el('span', 'xt-note', { 'data-role': 'meta' }, `${Math.round(r.confidence * 100)}% ${r.source}${r.model ? ` ${r.model}` : ''}${r.needsReview ? ', review' : ''}`));
      const list = PICK[f];
      if (list) {
        const s = el('select', 'xcn-pick', { 'aria-label': `Set ${f} by hand`, 'data-role': 'override' }) as HTMLSelectElement;
        s.appendChild(el('option', undefined, { value: '' }, 'Set by hand...'));
        for (const c of list) s.appendChild(el('option', undefined, { value: c.code }, `${c.code} ${c.label}`));
        s.addEventListener('change', () => {
          if (!s.value) return;
          void svc.overrideConcrete(id, f as 'ConcreteElement' | 'ConcreteMethod' | 'ConcreteReinforcement', s.value).then(() => { msg.textContent = ''; }, (e: unknown) => { msg.textContent = e instanceof Error ? e.message : String(e); });
        });
        line.appendChild(s);
      }
      sel.appendChild(line);
    }
    if (!any) sel.appendChild(el('div', 'xt-note', undefined, 'This element has no concrete sets.'));
  };
  let seen = '';
  const update = (): void => {
    sw.update(); paintStats(); paintSelected();
    const now = `${svc.concreteOn}:${svc.concreteResults().size}:${svc.lastConcreteStats?.calls ?? -1}`;
    if (now !== seen) { seen = now; refreshIdentityBlocks(); } // the export button depends on the number of concrete elements
  };
  const off = svc.onChange(update);
  document.addEventListener('xray-selection', paintSelected);
  update();
  return () => {
    off();
    document.removeEventListener('xray-selection', paintSelected);
    disposeIdentityBlock(identity);
  };
}

export const concretePlugin: AppPlugin = {
  name: 'concrete',

  install(): void {
    registerTool({
      id: 'concrete', label: 'Concrete', title: 'Concrete sets and rebar mapping (experimental)', icon: ICONS.concrete, order: 116, drawerWidth: 360, experimental: true,
      panel: (container, app) => {
        const svc = classifyService();
        if (!svc) { container.appendChild(note('The classifier is not available in this viewer.')); return; }
        return buildConcretePanel(container, app, svc);
      },
    });
  },
};
