// "IFC property conflicts": where the file's own data (a Pset_*Common property, the IfcMaterial association, the author's classification
// references) disagrees with our answer. Grouped by question, then the author's value, our value and the IFC class, with counts. A click on
// a row selects those elements; the CSV holds GlobalIds and model values only (no names). Computed on demand from the classify service; it
// makes no request. Design: docs/design/classification-consensus.md ("Report").

import type { ClassifyService } from '../classify/service';
import type { ConflictRecord, QuestionId } from '../classify/evidenceTypes';
import { toCsv } from '../tools/csv';
import { downloadText } from '../tools/csv';
import { el } from '../ui/dom';

export interface ConflictGroup {
  question: QuestionId;
  authorValue: string;
  authorSource: string;
  ourCode: string;
  ifcClass: string;
  count: number;
  globalIds: string[];
}

export interface ConflictsReport {
  groups: ConflictGroup[];
  /** Records in all. */
  total: number;
  /** Elements that were checked, those with an author reference that maps or not, and the references that no rule maps. */
  elements: number;
  withRefs: number;
  unmapped: number;
}

const ORDER: QuestionId[] = ['Classification', 'Placement', 'LoadBearing', 'Material', 'Trade'];

/** Group the records: by question, then author value and source, our value and the IFC class. Largest groups first within a question. Pure. */
export function groupConflicts(records: readonly ConflictRecord[], classOf: (gid: string) => string): ConflictGroup[] {
  const by = new Map<string, ConflictGroup>();
  for (const r of records) {
    const ifcClass = classOf(r.globalId);
    const key = [r.question, r.authorValue, r.authorSource, r.ourCode, ifcClass].join('\u0001');
    const g = by.get(key);
    if (g) { g.count++; g.globalIds.push(r.globalId); }
    else by.set(key, { question: r.question, authorValue: r.authorValue, authorSource: r.authorSource, ourCode: r.ourCode, ifcClass, count: 1, globalIds: [r.globalId] });
  }
  const rank = (q: QuestionId): number => { const i = ORDER.indexOf(q); return i < 0 ? ORDER.length : i; };
  return [...by.values()].sort((a, b) => rank(a.question) - rank(b.question) || b.count - a.count || (a.authorValue < b.authorValue ? -1 : a.authorValue > b.authorValue ? 1 : 0));
}

/** The CSV of the records: one row each, GlobalId and model values only. */
export function conflictsCsv(records: readonly ConflictRecord[], classOf: (gid: string) => string): string {
  return toCsv(
    ['GlobalId', 'IfcClass', 'Question', 'AuthorValue', 'AuthorSource', 'OurCode', 'Confidence'],
    records.map((r) => [r.globalId, classOf(r.globalId), r.question, r.authorValue, r.authorSource, r.ourCode, r.confidence]),
  );
}

/** Compute the report from the service. */
export function conflictsReport(svc: ClassifyService): { report: ConflictsReport; records: ConflictRecord[]; classOf: (gid: string) => string } {
  const r = svc.conflictRecords();
  const m = svc.model;
  const classOf = (gid: string): string => { const id = m?.byGlobalId.get(gid); return id === undefined ? '' : m?.elements[id]?.ifcClass ?? ''; };
  return { report: { groups: groupConflicts(r.records, classOf), total: r.records.length, elements: r.elements, withRefs: r.withRefs, unmapped: r.unmapped }, records: r.records, classOf };
}

export interface ConflictsPanelOptions {
  cls: { box: string; btn: string; primary: string; row: string };
  modelName: string;
  /** Select these elements (by GlobalId) in the model. */
  select(globalIds: readonly string[]): void;
  done(r: { message?: string; error?: string } | null): void;
}

export function buildConflictsPanel(svc: ClassifyService, o: ConflictsPanelOptions): HTMLElement {
  const box = el('div', o.cls.box, { 'data-role': 'conflicts-panel', 'aria-label': 'IFC property conflicts' });
  let data: ReturnType<typeof conflictsReport>;
  try {
    data = conflictsReport(svc);
  } catch (e) {
    box.append(el('div', undefined, undefined, e instanceof Error ? e.message : String(e)));
    return box;
  }
  const { report } = data;
  box.append(el('div', undefined, { 'data-role': 'conflicts-summary' },
    report.total === 0
      ? `No conflicts in ${report.elements} classified element${report.elements === 1 ? '' : 's'}. ${report.unmapped ? `${report.unmapped} author classification reference${report.unmapped === 1 ? '' : 's'} could not be mapped and never vote.` : ''}`.trim()
      : `${report.total} conflict${report.total === 1 ? '' : 's'} in ${report.elements} classified elements: the file's own value differs from our answer. ${report.unmapped ? `${report.unmapped} author classification reference${report.unmapped === 1 ? '' : 's'} could not be mapped and never vote.` : ''}`.trim()));
  let last: QuestionId | null = null;
  const table = el('table', 'xc-caltable', { 'data-role': 'conflicts-table' });
  for (const g of report.groups) {
    if (g.question !== last) {
      last = g.question;
      const h = el('tr');
      h.append(el('th', undefined, { colspan: '5' }, g.question === 'LoadBearing' ? 'Load-bearing' : g.question === 'Classification' ? 'Main code' : g.question));
      table.appendChild(h);
    }
    const tr = el('tr', undefined, { 'data-role': 'conflict-row', 'data-question': g.question, tabindex: '0', role: 'button', title: `Select these ${g.count} element${g.count === 1 ? '' : 's'}` });
    tr.append(el('td', undefined, undefined, g.authorValue), el('td', undefined, undefined, g.authorSource), el('td', undefined, undefined, g.ourCode), el('td', undefined, undefined, g.ifcClass), el('td', undefined, undefined, String(g.count)));
    const pick = (): void => o.select(g.globalIds);
    tr.addEventListener('click', pick);
    tr.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); pick(); } });
    table.appendChild(tr);
  }
  if (report.groups.length) {
    const head = el('tr');
    for (const t of ['Author value', 'Source', 'Our value', 'IFC class', 'Count']) head.appendChild(el('th', undefined, undefined, t));
    table.insertBefore(head, table.firstChild);
    box.appendChild(table);
  }
  const rowEl = el('div', o.cls.row);
  const csv = el('button', o.cls.btn, { type: 'button', 'data-act': 'conflicts-csv' }, 'Save CSV');
  csv.disabled = report.total === 0;
  csv.addEventListener('click', () => {
    try {
      downloadText(`ifc-property-conflicts-${o.modelName || 'model'}.csv`, conflictsCsv(data.records, data.classOf));
      o.done({ message: `Saved ${report.total} conflict${report.total === 1 ? '' : 's'} as CSV.` });
    } catch (e) { o.done({ error: e instanceof Error ? e.message : String(e) }); }
  });
  const close = el('button', o.cls.btn, { type: 'button', 'data-act': 'conflicts-close' }, 'Close');
  close.addEventListener('click', () => o.done(null));
  rowEl.append(csv, close);
  box.appendChild(rowEl);
  return box;
}
