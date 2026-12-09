// The table of the Classification tab for the selected elements: "From the model" (IFC class, predefined type, file material,
// classification references) and "Facets (XR_)" in one grid, so the columns line up in every row. Core: classify/facetTable.ts.
// Docs: docs/manual/18a-facets.md, "One table".

import type { ViewerApp } from '../app';
import type { FacetId } from '../classify/facets/defs';
import { buildRows, GROUP_TITLE } from '../classify/facetTable';
import type { RowGroup, TableElement, TableRow } from '../classify/facetTable';
import type { ClassifyService } from '../classify/service';
import { el } from '../ui/dom';

/** Columns: name, code, label, source, action. `display:contents` rows put every cell in the one grid, so a column has one left edge. */
export const TABLE_CSS = `
.xct{container-type:inline-size;display:grid;grid-template-columns:minmax(58px,78px) minmax(64px,1.5fr) minmax(40px,1fr) minmax(50px,66px) minmax(60px,84px);column-gap:6px;row-gap:0;align-items:center;font-size:12px;min-width:0}
.xct-row,.xct-head{display:contents}
.xct-head>*{font-size:10px;font-weight:600;letter-spacing:.05em;text-transform:uppercase;color:var(--sb-dim,#8d99a8);padding:2px 0 3px;border-bottom:1px solid var(--sb-line,#262d3a);min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xct-grp{grid-column:1/-1;font-size:10px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--sb-dim,#8d99a8);padding:8px 0 2px}
.xct-c{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:3px 0;border-bottom:1px solid #1a212c}
.xct-name{font-weight:600}
.xct-code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px}
.xct-dim{color:var(--sb-dim,#8d99a8)}
.xct-mixed{color:#e0b252}
.xct-review{color:#e0b252}
.xct-act{display:flex;gap:4px;align-items:center;overflow:visible}
.xct-act select{flex:1 1 auto;min-width:0;width:100%;background:#0e1218;color:var(--sb-fg,#dfe6ee);border:1px solid var(--sb-line,#262d3a);border-radius:3px;height:22px;padding:0 3px;font:inherit;font-size:11px}
.xct-act button{flex:0 0 auto;background:transparent;border:1px solid #2d3748;color:var(--sb-dim,#8d99a8);border-radius:3px;height:22px;padding:0 5px;cursor:pointer;font:inherit;font-size:11px}
.xct-act button:hover{color:#fff;border-color:#3a4a66}
.xct-empty{grid-column:1/-1;color:var(--sb-dim,#8d99a8);padding:4px 0}
@container (max-width:380px){
  .xct{grid-template-columns:minmax(52px,70px) minmax(0,1fr) minmax(46px,60px) minmax(60px,80px)}
  .xct-label,.xct-lblh{display:none}
}
@media (max-width:700px){.xct-act select,.xct-act button{height:30px;font-size:13px}.xct{font-size:13px}}
`;

export interface ClassTable {
  root: HTMLElement;
  update(): void;
}

/** Cells of a table row, in column order. */
export const COLUMNS = ['Name', 'Code', 'Label', 'Source', 'Action'] as const;

/** Add a row of five cells to a grid. `act` is the content of the action cell (or nothing). */
export function addRow(grid: HTMLElement, cells: { name: string; code: string; label: string; source: string; title?: string; mixed?: boolean; review?: boolean; act?: HTMLElement | null; attrs?: Record<string, string>; codeLink?: HTMLElement }): HTMLElement {
  const row = el('div', 'xct-row', { role: 'row', ...(cells.attrs ?? {}) });
  const cell = (cls: string, text: string, role: string, extra?: string): HTMLElement => {
    const c = el('span', `xct-c ${cls}`, { role: 'cell', 'data-role': role }, text);
    if (text) c.title = extra ?? text;
    return c;
  };
  const code = cell(`xct-code${cells.mixed ? ' xct-mixed' : ''}${cells.review ? ' xct-review' : ''}`, cells.code, 'value', cells.title ?? cells.code);
  const src = cell(`xct-srcc xct-dim`, cells.source, 'meta', cells.source);
  const act = el('span', 'xct-c xct-act xct-actc', { role: 'cell', 'data-role': 'action' });
  if (cells.act) act.appendChild(cells.act);
  row.append(cell('xct-name', cells.name, 'name'), code, cell('xct-label', cells.label, 'label'), src, act);
  grid.appendChild(row);
  return row;
}

export function addHead(grid: HTMLElement): void {
  const h = el('div', 'xct-head', { role: 'row' });
  const cls = ['', '', 'xct-lblh', 'xct-srch', 'xct-acth'];
  COLUMNS.forEach((c, i) => h.appendChild(el('span', cls[i], { role: 'columnheader' }, c)));
  grid.appendChild(h);
}

export function addGroup(grid: HTMLElement, title: string, key: string): void {
  grid.appendChild(el('div', 'xct-grp', { role: 'row', 'data-group': key }, title));
}

/** Elements of the selection as table input. */
export function selectedElements(app: ViewerApp, svc: ClassifyService): Array<{ gid: string; el: TableElement }> {
  const m = svc.model;
  if (!m || !app.controller) return [];
  const out: Array<{ gid: string; el: TableElement }> = [];
  for (const i of app.selection) {
    const e = m.elements[i];
    if (!e) continue;
    out.push({ gid: e.globalId, el: { ifcClass: e.ifcClass, ...(e.name ? { name: e.name } : {}), ...(e.props ? { props: e.props } : {}), ...(e.material ? { material: e.material } : {}), refs: svc.authorRefsOf(e.globalId), facets: svc.facetsOf(e.globalId) } });
  }
  return out;
}

export function buildClassTable(app: ViewerApp, svc: ClassifyService, say: (text: string) => void): ClassTable {
  const root = el('div', 'xct', { role: 'table', 'aria-label': 'Classes of the selected elements', 'data-testid': 'classify-table', 'data-role': 'facet-selected' });

  const picker = (row: TableRow, gids: string[]): HTMLElement | null => {
    if (row.group !== 'facets' || row.key === 'Orientation') return null;
    const f = row.key as FacetId;
    const wrap = el('span', 'xct-act');
    wrap.style.cssText = 'display:flex;gap:4px;width:100%;min-width:0';
    const s = el('select', undefined, { 'aria-label': `Set ${f} by hand`, 'data-role': 'override' }) as HTMLSelectElement;
    s.appendChild(el('option', undefined, { value: '' }, 'Set…'));
    for (const c of svc.facetDefs()[f].codes) s.appendChild(el('option', undefined, { value: c.code }, `${c.code} ${c.label}`));
    s.addEventListener('change', () => {
      if (!s.value) return;
      try { for (const g of gids) svc.overrideFacet(g, f, { code: s.value }); say(''); } catch (e) { say(e instanceof Error ? e.message : String(e)); }
    });
    wrap.appendChild(s);
    if (row.manual) {
      const b = el('button', undefined, { type: 'button', 'data-role': 'reset', title: 'Remove the manual choice and work the facet out again', 'aria-label': `Reset ${f}` }, '×');
      b.addEventListener('click', () => { for (const g of gids) void svc.removeFacetOverride(g, f); });
      wrap.appendChild(b);
    }
    return wrap;
  };

  let last = '';
  const paint = (): void => {
    const sel = selectedElements(app, svc);
    const rows = buildRows(sel.map((s) => s.el)).filter((r) => r.group === 'model' || svc.facetOn[r.key as FacetId]);
    const key = JSON.stringify([rows, sel.map((s) => s.gid)]);
    // a select with focus is being used: leave it alone
    const a = document.activeElement;
    if (key === last || (a && root.contains(a) && a.tagName === 'SELECT')) return;
    last = key;
    root.replaceChildren();
    if (sel.length === 0) return; // the card above shows the hint
    addHead(root);
    const gids = sel.map((s) => s.gid);
    for (const g of ['model', 'facets'] as RowGroup[]) {
      const rs = rows.filter((r) => r.group === g);
      if (rs.length === 0) continue;
      addGroup(root, GROUP_TITLE[g], g);
      for (const r of rs) {
        addRow(root, { name: r.name, code: r.code, label: r.label, source: r.source, title: r.title, mixed: r.mixed, review: r.review, act: picker(r, gids), attrs: { 'data-group': g, 'data-key': r.key, ...(g === 'facets' ? { 'data-facet': r.key } : {}) } });
      }
    }
  };
  document.addEventListener('xray-selection', paint);
  return { root, update: paint };
}
