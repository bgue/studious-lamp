// The "EPD" section of the Classification tab: the EPD of the selected elements and the level it comes from (element, set or material),
// the links, and the library of the model (add, edit, remove, import and export as JSON or CSV). Core: classify/epd/*.
// Nothing here reads from the network: a URL opens only when the person clicks it, in a new tab with noopener.
// Docs: docs/manual/18a-facets.md, "EPD".

import type { ViewerApp } from '../app';
import { EPD_PROGRAMMES, EPD_UNITS, epdWarnings, isExpired, isWebUrl } from '../classify/epd/model';
import type { EpdEntry, EpdLevel } from '../classify/epd/model';
import type { ClassifyService } from '../classify/service';
import { downloadData } from '../tools/download';
import { button } from '../tools/ui';
import { el } from '../ui/dom';
import { addHead, addRow, selectedElements } from './classifyTable';

export const EPD_CSS = `
.xc-epd{display:flex;flex-direction:column;gap:6px;min-width:0}
.xc-epd .xct-d{display:grid;grid-template-columns:76px minmax(0,1fr);column-gap:6px;row-gap:1px;font-size:12px;margin:0}
.xc-epd .xct-d dt{color:var(--sb-dim,#8d99a8)}
.xc-epd .xct-d dd{margin:0;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xc-epd a{color:#7ab8ff}
.xc-epd .xc-epd-warn{color:#e0b252;font-size:11px;overflow-wrap:anywhere}
.xc-epd .xc-epd-form{display:grid;grid-template-columns:96px minmax(0,1fr);gap:4px 6px;align-items:center;font-size:12px}
.xc-epd .xc-epd-form label{color:var(--sb-dim,#8d99a8)}
.xc-epd .xc-epd-form input,.xc-epd .xc-epd-setrow input,.xc-epd .xc-epd-setrow select{min-width:0;width:100%;background:#0e1218;color:var(--sb-fg,#dfe6ee);border:1px solid var(--sb-line,#262d3a);border-radius:3px;height:24px;padding:0 6px;font:inherit}
.xc-epd .xc-epd-setrow{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;gap:6px;align-items:center}
.xc-epd details>summary{cursor:pointer;color:var(--sb-dim,#8d99a8);font-size:11px}
.xc-epd .xct-lib{grid-template-columns:minmax(0,1.1fr) minmax(0,1.2fr) minmax(0,1fr) 34px 78px 64px}
.xc-epd .xct-lib .xct-act{gap:4px;overflow:visible}
@container (max-width:380px){.xc-epd .xct-lib{grid-template-columns:minmax(0,1fr) minmax(0,1fr) 34px 78px 64px}.xc-epd .xct-lib .xct-prog,.xc-epd .xct-lib .xct-progh{display:none}}
@media (max-width:700px){.xc-epd .xc-epd-form input,.xc-epd .xc-epd-setrow input,.xc-epd .xc-epd-setrow select{height:32px;font-size:14px}.xc-epd .xc-epd-setrow{grid-template-columns:1fr}}
`;

const LEVEL_TEXT: Record<EpdLevel, string> = { element: 'element', set: 'set', material: 'material' };
const entryLabel = (e: EpdEntry): string => `${e.id}${e.name ? `  ${e.name}` : ''}`;

export interface EpdPanel {
  root: HTMLElement;
  update(): void;
}

export function buildEpdPanel(app: ViewerApp, svc: ClassifyService): EpdPanel {
  const root = el('section', 'xc-epd', { 'aria-label': 'EPD', 'data-testid': 'classify-epd' });
  const head = el('div', 'xt-sec', undefined, 'EPD');
  const hint = el('div', 'xt-note', { 'data-role': 'epd-hint' });
  const link = el('div', 'xc-epd-link');
  link.style.cssText = 'display:flex;flex-direction:column;gap:6px;min-width:0';
  const msg = el('div', 'xt-note', { role: 'status', 'data-role': 'epd-message' });
  const lib = el('details', undefined, { 'data-testid': 'epd-library' }) as HTMLDetailsElement;
  root.append(head, hint, link, msg, lib);

  const say = (t: string): void => { msg.textContent = t; };
  const attempt = (fn: () => void): void => { try { fn(); say(''); } catch (e) { say(e instanceof Error ? e.message : String(e)); } };

  /** A select of the library: the first option is the prompt, `none` (when given) clears the link. */
  const pickEpd = (prompt: string, aria: string, onPick: (id: string | null) => void, none?: string): HTMLSelectElement => {
    const s = el('select', undefined, { 'aria-label': aria, 'data-role': 'epd-pick' }) as HTMLSelectElement;
    s.appendChild(el('option', undefined, { value: '' }, prompt));
    if (none) s.appendChild(el('option', undefined, { value: '\u0000none' }, none));
    for (const e of svc.epd.entries()) s.appendChild(el('option', undefined, { value: e.id }, entryLabel(e)));
    s.addEventListener('change', () => { const v = s.value; if (!v) return; onPick(v === '\u0000none' ? null : v); });
    return s;
  };

  // ---- the section for the selection
  let lastKey = '';
  const paintLink = (): void => {
    const sel = selectedElements(app, svc);
    const entries = svc.epd.entries();
    const key = JSON.stringify([sel.map((s) => s.gid), svc.epd.exportJson(), sel.map((s) => svc.materialCodeOf(s.gid) ?? '')]);
    const a = document.activeElement;
    if (key === lastKey || (a && link.contains(a) && (a.tagName === 'SELECT' || a.tagName === 'INPUT'))) return;
    lastKey = key;
    link.replaceChildren();
    hint.textContent = sel.length === 0 ? 'Select elements to see or set their EPD.' : entries.length === 0 ? 'No EPD in the library yet. Open "EPD library" below and add one.' : '';
    if (sel.length === 0) return;
    const gids = sel.map((s) => s.gid);
    const res = sel.map((s) => svc.epdOf(s.gid));
    const ids = new Set(res.map((r) => r?.entry.id ?? ''));
    const levels = new Set(res.map((r) => (r ? `${r.level} ${r.via}` : '')));
    const one = ids.size === 1 ? res[0] ?? undefined : undefined;
    const grid = el('div', 'xct', { role: 'table', 'aria-label': 'EPD of the selected elements', 'data-role': 'epd-grid' });
    addHead(grid);
    const srcText = ids.size > 1 || levels.size > 1 ? 'mixed' : one ? LEVEL_TEXT[one.level] : 'none';
    const viaText = one ? (one.level === 'element' ? 'a link on the element itself' : one.level === 'set' ? `the set "${one.via}"` : `the Material facet ${one.via}`) : '';
    const act = el('span');
    act.style.cssText = 'display:flex;gap:4px;width:100%;min-width:0';
    act.appendChild(pickEpd('Link…', 'Link the selected elements to an EPD (per-element override)', (id) => attempt(() => svc.epd.linkElements(gids, id)), 'Remove override'));
    addRow(grid, { name: 'Linked EPD', code: ids.size > 1 ? 'mixed' : one?.entry.id ?? 'none', label: ids.size > 1 ? `${ids.size} EPDs` : one?.entry.name ?? '', source: srcText, title: ids.size > 1 ? `The selected elements have different EPDs${levels.size > 1 ? ' (levels differ)' : ''}` : one ? `From ${viaText}` : 'No EPD is linked to this element', mixed: ids.size > 1, act, attrs: { 'data-role': 'epd-row', 'data-level': one?.level ?? (ids.size > 1 ? 'mixed' : 'none') } });
    // by material
    const mats = new Set(sel.map((s) => svc.materialCodeOf(s.gid) ?? ''));
    const mat = mats.size === 1 ? [...mats][0]! : '';
    const matEpd = mat ? svc.epd.get(svc.epd.state.materials[mat] ?? '') : undefined;
    const mact = el('span');
    mact.style.cssText = 'display:flex;gap:4px;width:100%;min-width:0';
    if (mat) mact.appendChild(pickEpd('Link…', `Link every ${mat} element to an EPD (Material facet)`, (id) => attempt(() => svc.epd.linkMaterial(mat, id)), 'Remove link'));
    addRow(grid, { name: 'By material', code: mats.size > 1 ? 'mixed' : mat || '(no Material)', label: matEpd ? entryLabel(matEpd) : '', source: matEpd ? 'material' : '', title: mat ? `All elements whose Material facet is ${mat} share this EPD unless a set or an element link overrides it.` : 'Run the Material facet first.', mixed: mats.size > 1, act: mact, attrs: { 'data-role': 'epd-material-row' } });
    // by set
    const sets = svc.epd.state.sets.filter((s) => gids.some((g) => s.members.includes(g)));
    addRow(grid, { name: 'By set', code: sets.map((s) => s.name).join(', ') || 'none', label: sets.map((s) => svc.epd.get(s.epdId)?.name || s.epdId).join(', '), source: sets.length ? 'set' : '', title: 'A named set of elements that share an EPD.', attrs: { 'data-role': 'epd-set-row' } });
    link.appendChild(grid);
    // details of the one EPD
    if (one) {
      const e = one.entry;
      const d = el('dl', 'xct-d', { 'data-role': 'epd-detail' });
      const put = (k: string, v: string | HTMLElement): void => {
        const dd = el('dd');
        if (typeof v === 'string') { dd.textContent = v; dd.title = v; } else dd.appendChild(v);
        d.append(el('dt', undefined, undefined, k), dd);
      };
      if (e.programme) put('Programme', e.programme);
      if (e.declaredUnit) put('Declared unit', e.declaredUnit);
      if (e.gwpA1A3 !== undefined) put('GWP A1-A3', `${e.gwpA1A3} kg CO2e per ${e.declaredUnit || 'unit'}`);
      if (e.validUntil) put('Valid until', e.validUntil);
      if (e.url) {
        if (isWebUrl(e.url)) {
          const a2 = el('a', undefined, { href: e.url, target: '_blank', rel: 'noopener noreferrer', 'data-role': 'epd-url' }, e.url);
          a2.title = `Opens ${e.url} in a new tab when you click it`;
          put('Link', a2);
        } else put('Link', e.url);
      }
      if (e.note) put('Note', e.note);
      if (d.childElementCount) link.appendChild(d);
      const warns = new Set<string>();
      for (const s of sel) { const r = svc.epdOf(s.gid); if (r && r.entry.id === e.id) for (const w of epdWarnings(r.entry, s.el.props ? Object.keys(s.el.props) : undefined)) warns.add(w); }
      for (const w of warns) link.appendChild(el('div', 'xc-epd-warn', { 'data-role': 'epd-warning' }, w));
    }
    // a set from the selection
    const setRow = el('div', 'xc-epd-setrow', { 'data-role': 'epd-set-form' });
    const setName = el('input', undefined, { type: 'text', placeholder: 'Set name', 'aria-label': 'Name of the set', maxlength: '60', 'data-role': 'epd-set-name' }) as HTMLInputElement;
    const setEpd = pickEpd('EPD…', 'EPD of the set', () => undefined);
    setEpd.dataset['role'] = 'epd-set-pick';
    setRow.append(setName, setEpd, button('Link selection as a set', () => attempt(() => { if (!setEpd.value) throw new Error('Pick an EPD for the set.'); svc.epd.linkSet(setName.value, setEpd.value, gids); }), { title: 'All selected elements share this EPD, unless one has its own link' }));
    if (entries.length) link.appendChild(setRow);
  };

  // ---- the library
  let editing: string | null | undefined; // undefined: not open, null: a new entry, string: the id being edited
  const FIELDS: Array<[keyof EpdEntry, string, string]> = [
    ['id', 'EPD id *', 'Registration number, for example S-P-01234'], ['programme', 'Programme operator', 'Free text; suggestions are offered'],
    ['name', 'Product / EPD name', ''], ['url', 'URL', 'https:// link to the declaration; opens only when you click it'], ['declaredUnit', 'Declared unit', 'm3, m2, m, kg, t or pcs'],
    ['gwpA1A3', 'GWP A1-A3', 'kg CO2e per declared unit (optional)'], ['validUntil', 'Valid until', 'YYYY-MM-DD (optional)'], ['note', 'Note', ''],
  ];
  const paintLib = (): void => {
    const entries = svc.epd.entries();
    const state = lib.open;
    lib.replaceChildren();
    const sum = el('summary', undefined, { 'data-role': 'epd-library-summary' }, `EPD library (${entries.length})`);
    lib.appendChild(sum);
    lib.open = state;
    const body = el('div');
    body.style.cssText = 'display:flex;flex-direction:column;gap:6px;margin-top:4px';
    if (entries.length) {
      const grid = el('div', 'xct xct-lib', { role: 'table', 'aria-label': 'EPD library', 'data-role': 'epd-library-table' });
      const h = el('div', 'xct-head', { role: 'row' });
      [['Id', ''], ['Name', ''], ['Programme', 'xct-progh'], ['Unit', ''], ['Valid until', ''], ['', '']].forEach(([t, c]) => h.appendChild(el('span', c, { role: 'columnheader' }, t)));
      grid.appendChild(h);
      for (const e of entries) {
        const row = el('div', 'xct-row', { role: 'row', 'data-epd': e.id });
        const cell = (cls: string, text: string, title = text): HTMLElement => { const c = el('span', `xct-c ${cls}`, { role: 'cell' }, text); if (title) c.title = title; return c; };
        const expired = isExpired(e);
        const act = el('span', 'xct-c xct-act', { role: 'cell' });
        const edit = el('button', undefined, { type: 'button', 'data-role': 'epd-edit', 'aria-label': `Edit ${e.id}` }, 'Edit');
        edit.addEventListener('click', () => { editing = e.id; paintLib(); lib.open = true; });
        const rm = el('button', undefined, { type: 'button', 'data-role': 'epd-remove', 'aria-label': `Remove ${e.id}`, title: 'Remove this EPD and every link to it' }, '×');
        rm.addEventListener('click', () => { svc.epd.remove(e.id); });
        act.append(edit, rm);
        row.append(cell('xct-code', e.id), cell('', e.name), cell('xct-prog xct-dim', e.programme), cell(e.declaredUnit ? '' : 'xct-mixed', e.declaredUnit || 'none', e.declaredUnit ? '' : 'No declared unit'), cell(expired ? 'xct-mixed' : 'xct-dim', e.validUntil ?? '', expired ? `Expired on ${e.validUntil}` : ''), act);
        grid.appendChild(row);
      }
      body.appendChild(grid);
      for (const e of entries) for (const w of epdWarnings(e, undefined)) body.appendChild(el('div', 'xc-epd-warn', { 'data-role': 'epd-library-warning' }, w));
    } else body.appendChild(el('div', 'xt-note', undefined, 'The library is empty. Add the EPDs of this model here, then link them by material, set or element.'));

    // the form
    if (editing !== undefined) {
      const cur = editing === null ? undefined : svc.epd.get(editing);
      const form = el('div', 'xc-epd-form', { 'data-role': 'epd-form' });
      const inputs = new Map<keyof EpdEntry, HTMLInputElement>();
      for (const [k, label, tip] of FIELDS) {
        const id = `epd-f-${k}`;
        const l = el('label', undefined, { for: id }, label);
        const i = el('input', undefined, { id, type: k === 'validUntil' ? 'date' : 'text', 'data-field': k, ...(tip ? { title: tip, placeholder: tip.length < 40 ? tip : '' } : {}) }) as HTMLInputElement;
        if (k === 'programme') i.setAttribute('list', 'epd-programmes');
        if (k === 'declaredUnit') i.setAttribute('list', 'epd-units');
        i.value = cur ? String(cur[k] ?? '') : '';
        inputs.set(k, i);
        form.append(l, i);
      }
      const dl1 = el('datalist', undefined, { id: 'epd-programmes' });
      for (const p of EPD_PROGRAMMES) dl1.appendChild(el('option', undefined, { value: p }));
      const dl2 = el('datalist', undefined, { id: 'epd-units' });
      for (const u of EPD_UNITS) dl2.appendChild(el('option', undefined, { value: u }));
      const save = button(cur ? 'Save changes' : 'Add EPD', () => attempt(() => {
        const p: Record<string, string> = {};
        for (const [k, i] of inputs) p[k] = i.value;
        svc.epd.upsert(p, cur?.id);
        editing = undefined;
        paintLib();
        lib.open = true;
      }), { primary: true });
      save.dataset['role'] = 'epd-save';
      body.append(form, dl1, dl2, el('div', 'xt-row'));
      (body.lastChild as HTMLElement).append(save, button('Cancel', () => { editing = undefined; say(''); paintLib(); lib.open = true; }));
    } else {
      const add = button('Add EPD…', () => { editing = null; paintLib(); lib.open = true; }, { title: 'Add an EPD to the library of this model' });
      add.dataset['role'] = 'epd-add';
      const file = el('input', undefined, { type: 'file', accept: '.json,.csv,application/json,text/csv', hidden: '', 'data-role': 'epd-import-file' }) as HTMLInputElement;
      file.addEventListener('change', () => {
        const f = file.files?.[0];
        if (!f) return;
        void f.text().then((t) => { const r = svc.epd.import(t); say(`${r.count} EPD${r.count === 1 ? '' : 's'} imported${r.problems.length ? `. ${r.problems.slice(0, 3).join(' ')}` : '.'}`); file.value = ''; });
      });
      const row = el('div', 'xt-row');
      row.append(add,
        button('Import…', () => file.click(), { title: 'Read EPDs from a JSON or CSV file (same Id replaces the entry)' }),
        button('Export JSON', () => downloadData(`${svc.modelName || 'model'}-epd.json`, svc.epd.exportJson(), 'application/json'), { title: 'The library and its links' }),
        button('Export CSV', () => downloadData(`${svc.modelName || 'model'}-epd.csv`, svc.epd.exportCsv(), 'text/csv'), { title: 'The library: Id, Programme, Name, Url, DeclaredUnit, GwpA1A3, ValidUntil, Note' }),
        file);
      body.appendChild(row);
    }
    lib.appendChild(body);
  };

  let libKey = '';
  const update = (): void => {
    paintLink();
    const k = svc.epd.exportJson();
    if (k !== libKey && editing === undefined) { libKey = k; paintLib(); }
    else if (libKey === '') { libKey = k; paintLib(); }
  };
  document.addEventListener('xray-selection', paintLink);
  svc.epd.onChange(() => { lastKey = ''; libKey = ''; paintLink(); if (editing === undefined) { libKey = svc.epd.exportJson(); paintLib(); } });
  paintLib();
  return { root, update };
}
