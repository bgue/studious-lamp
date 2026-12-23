// Field issues: the DOM of the Issues panel (design sections 5 to 7). A bar above the list (create buttons, forms, filter chips, query,
// grouping, colouring, legend, save as set, select anchored, CSV), the grouped list for many rows, and the field part of an issue's
// detail. State is in fieldState.ts, actions (create, import, edit) come from the plugin: this file only draws and calls.
// The Issues panel redraws on every change, so every control keeps its draft in the closure.

import { readStored, writeStored } from '../settings/stored';
import type { BcfTopic } from '../bcf/model';
import { DEFAULT_TYPES } from '../bcf/controller';
import { el } from '../ui/dom';
import { BULK_CONFIRM, BULK_LIMIT, DEFAULT_TITLE_TEMPLATE, bulkTopics } from './fieldCreate';
import type { CreateCtx } from './fieldCreate';
import { deriveLevel } from './fieldLevel';
import { createPropsUi } from './propsUi';
import { ruleText } from './pinRules';
import { topicPath } from './fieldLocation';
import { ROLE_OF_KIND } from '../partition/types';
import type { FieldState } from './fieldState';
import { applyFilter } from './fieldFilter';
import { relationQuery } from './relationQuery';
import type { RelationName } from './relationQuery';
import type { FieldCommand, FieldSlots } from './controller';
import { openMenu } from '../ui/popupMenu';
import type { MenuItem } from '../ui/popupMenu';
import { buildIssueTree, eyeState, groupKeys, legendLabelOf, pruneCollapsed } from './issueTree';
import type { TreeNode } from './issueTree';
import { IssueTreeView } from './issueTreeView';
import type { IssueTreeHost, RowMenuRequest } from './issueTreeView';
import { buildGroupByRow } from './issueGroupBy';
import type { GroupByHost, GroupByView } from './issueGroupBy';
import { groupFields, usablePresets } from './issueTreeState';
import type { BulkCreate, ColourBy, FieldHost, FieldPropDef, FieldTemplate, FieldTopic, FieldValue, GroupBy, IssueField, IssueLevel, IssuePsets, QuickCreate } from './fieldTypes';
import { optionOf, typeLabel, typeOptions } from './typeWords';

/** What the panel asks the plugin to do. */
export interface PanelActions {
  /** Make one issue. `place`: the pin at the selected element, at a click on the model (placement starts), or none. Returns the guid. */
  quick(q: QuickCreate, place: 'selection' | 'click' | 'none'): string | null;
  bulk(b: BulkCreate): { created: number; skipped: number; truncated: number };
  /** Choose a file and import it; false when the import dialog is not part of this build. */
  importIssues(): boolean;
  /** Choose the updates file of a field page and apply it. */
  importUpdates(): void;
  importAvailable(): boolean;
  /** The label of the sample issue set of the open model ("Load sample issues"), or null when it has none. */
  sampleSet(): { id: string; rows: number } | null;
  /** Add the sample issue set of the open model. */
  loadSample(): void;
  /** Open the partitions dialog (scheme list, tag prefix, cluster gap, rename). */
  openPartitions(): void;
  /** The first use of the partitions (the Issues panel with issues in it): compute them once, in slices. */
  ensurePartitions(): void;
  setTemplates(t: FieldTemplate[]): void;
  /** Download the filtered list as CSV. */
  csv(): void;
  /** Open the overhead view (plan of the pins, SVG and HTML export). */
  openOverhead(): void;
  /** Open the overhead plan beside the live 3D view (the split screen). */
  openSplit(): void;
  /** The "Export for the field" dialog (interactive HTML and PDF sheets of the selected or shown issues). */
  exportField(): void;
  /** "Plan who does what": the dispatch planner for the shown issues. */
  planDispatch(): void;
  /** Change the level or one property of an issue. */
  edit(t: BcfTopic, change: { level?: IssueLevel | null; set?: string; prop?: string; value?: FieldValue | null }): void;
  /** Replace the field block of issues (properties, sets): `fn` gets the block and gives the new one. Returns how many changed. */
  update(topics: readonly BcfTopic[], fn: (f: IssueField | undefined, t: BcfTopic) => IssueField | undefined, names: string[]): number;
  /** One line to the status text of the panel. */
  say(text: string): void;
  /**
   * Photos for a new issue (plugins/photos.ts): take or choose pictures and mark them up (`pick`; `then` runs when they are kept), and attach
   * them to the issue that was just made (`attach`). Absent: quick create has no photo part.
   */
  photos?: { pick(source: 'camera' | 'gallery' | 'file', then: () => void): void; attach(guid: string): Promise<void>; discard(): void; count(): number };
  phone(): boolean;
  /** Open the detail of an issue (its viewpoint is applied unless `apply` is false). */
  openIssue(guid: string, o?: { apply?: boolean }): void;
  /** A plain click on a row: select the issue (its pin is highlighted) and frame the pin. */
  select(guid: string): void;
  /** Frame the pin of an issue. */
  frame(guid: string): void;
  /** Select (and frame) the elements these issues are pinned to; returns how many. */
  selectAnchoredOf(guids: readonly string[]): number;
  setType(guids: readonly string[], type: string): void;
  setStatus(guids: readonly string[], status: string): void;
  remove(guids: readonly string[]): void;
  typeNames(): string[];
  statusNames(): string[];
  /** Open the overhead plan in Nearby mode anchored on this issue. */
  workNear(guid: string): void;
  /** Leave the issue detail for the list (after "Find related"). */
  showList(): void;
}

const STYLE_ID = 'field-issues-styles';
const CSS = `
.fi-bar { display: flex; flex-direction: column; gap: 6px; }
.fi-row { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.fi-row > .fi-grow { flex: 1 1 120px; min-width: 0; }
.fi-btn { font: inherit; font-size: 12px; min-height: 30px; padding: 3px 10px; border-radius: 5px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; }
.fi-btn:hover:not(:disabled) { background: var(--is-hover); }
.fi-btn.primary { background: var(--is-sel); border-color: var(--is-accent); color: #fff; }
.fi-btn:disabled { opacity: .45; cursor: default; }
.fi-form { border: 1px solid var(--is-line); border-radius: 6px; padding: 8px; display: flex; flex-direction: column; gap: 6px; background: rgba(255,255,255,.02); }
.fi-form h4 { margin: 0; font-size: 12px; }
.fi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 6px; }
.fi-lbl { color: var(--is-dim); font-size: 10.5px; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.fi-lbl.chk { flex-direction: row; align-items: center; gap: 6px; color: var(--is-fg); font-size: 12px; }
.fi-chips { display: flex; gap: 4px; flex-wrap: wrap; }
.fi-chip { font: inherit; font-size: 11px; padding: 0 9px; line-height: 22px; min-height: 24px; border-radius: 11px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; }
.fi-chip[aria-pressed=true], .fi-chip.on { background: var(--is-sel); border-color: var(--is-accent); }
.fi-chip[aria-expanded=true] { border-color: var(--is-accent); }
.fi-values { display: flex; gap: 4px; flex-wrap: wrap; border: 1px solid var(--is-line); border-radius: 6px; padding: 6px; max-height: 150px; overflow-y: auto; }
.fi-count { color: var(--is-dim); font-size: 11px; }
.fi-more > summary { cursor: pointer; color: var(--is-dim); font-size: 11px; padding: 2px 0; }
.fi-more[open] > summary { margin-bottom: 4px; }
.fi-legend { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.fi-leg { display: inline-flex; align-items: center; gap: 5px; font: inherit; font-size: 11px; padding: 0 8px 0 5px; line-height: 22px; min-height: 24px; border-radius: 11px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; }
.fi-leg i { width: 11px; height: 11px; border-radius: 50%; display: inline-block; border: 1px solid rgba(0,0,0,.5); flex: none; }
.fi-leg.off { opacity: .45; text-decoration: line-through; }
.fi-err { color: #ffa5a5; font-size: 11px; }
.fi-grp { display: flex; align-items: center; gap: 6px; width: 100%; background: #161c27; border: 0; border-bottom: 1px solid var(--is-line); color: var(--is-fg); font: inherit; font-weight: 700; font-size: 11px; padding: 5px 8px; cursor: pointer; text-align: left; min-height: 30px; }
.fi-grp .fi-count { margin-left: auto; }
.fi-scroll { position: relative; overflow-y: auto; max-height: 52vh; min-height: 120px; border: 1px solid var(--is-line); border-radius: 4px; }
.fi-crow { display: flex; align-items: center; gap: 6px; width: 100%; height: 34px; padding: 0 8px; border: 0; border-bottom: 1px solid var(--is-line); background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; overflow: hidden; position: absolute; left: 0; right: 0; box-sizing: border-box; }
.fi-crow:hover { background: var(--is-hover); } .fi-crow.sel { background: var(--is-sel); }
.fi-crow .is-t { flex: 1 1 auto; min-width: 0; } .fi-crow .is-meta { flex: none; max-width: 45%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fi-detail { border: 1px solid var(--is-line); border-radius: 6px; padding: 6px; display: flex; flex-direction: column; gap: 6px; }
.fi-props { display: flex; flex-direction: column; gap: 6px; }
.fi-pset { border: 1px solid var(--is-line); border-radius: 5px; padding: 5px 6px; display: flex; flex-direction: column; gap: 4px; }
.fi-phead { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.fi-phead .is-in { flex: 1 1 120px; min-width: 0; }
.fi-pname { flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.fi-prows { display: flex; flex-direction: column; gap: 3px; }
.fi-prow { display: grid; grid-template-columns: minmax(56px, 28%) minmax(0, 1fr) auto auto; gap: 4px 6px; align-items: center; }
.fi-prow.priv .fi-pkey::after { content: ' (private)'; color: var(--is-dim); font-size: 10px; }
.fi-pkey { color: var(--is-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 11.5px; }
.fi-pval { min-width: 0; display: contents; }
.fi-pval .is-in { min-width: 0; width: 100%; }
.fi-ppriv { display: inline-flex; align-items: center; gap: 3px; font-size: 10.5px; color: var(--is-dim); }
.fi-prow .fi-btn { min-height: 26px; padding: 0 8px; }
.fi-links { display: flex; flex-direction: column; gap: 3px; margin-top: 6px; }
.fi-link-row { display: flex; flex-wrap: wrap; gap: 4px 6px; align-items: baseline; }
.fi-link-kind { color: var(--is-dim); font-size: 10px; text-transform: uppercase; }
.fi-link { color: var(--is-accent, #6cb2ff); text-decoration: underline; background: none; border: 0; padding: 0; cursor: pointer; font: inherit; }
.fi-link-missing { color: var(--is-dim); }
.fi-unit { color: var(--is-dim); }
.fi-picked { background: rgba(59,156,255,.14); }
.fi-crow.fi-picked, .is-item.fi-picked { box-shadow: inset 3px 0 0 var(--is-accent); }
.fi-pinsrow { display: flex; flex-direction: column; gap: 4px; border: 1px solid var(--is-line); border-radius: 6px; padding: 5px 6px; }
.fi-pinsrow > .fi-row > .fi-lbl-inline { color: var(--is-dim); font-size: 11px; font-weight: 700; }
.fi-dist { position: absolute; right: 8px; top: 6px; font-weight: 700; font-size: 12px; font-variant-numeric: tabular-nums; color: var(--is-accent); }
.is-item.fi-hasdist .is-t { padding-right: 64px; }
.is-item.fi-ref, .fi-crow.fi-ref { background: rgba(255,196,61,.14); box-shadow: inset 3px 0 0 #ffc43d; }
.fi-reflbl { color: #ffc43d; font-size: 11px; }
.fi-dist-c { flex: none; font-weight: 700; color: var(--is-accent); font-variant-numeric: tabular-nums; }
.fi-gbar { display: flex; align-items: center; gap: 4px; flex: 0 0 auto; position: relative; }
.fi-gbar .ct-row { min-width: 0; }
.fi-ib { width: 24px; height: 24px; padding: 0; border-radius: 4px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; font: inherit; line-height: 1; flex: 0 0 auto; }
.fi-ib:hover { background: var(--is-hover); }
.fi-total { flex: 0 0 auto; min-width: 22px; text-align: right; }
.fi-nowrap { flex-wrap: nowrap; }
.fi-pins1 { padding: 2px 4px; }
.fi-pins1 .is-in { height: 24px; padding: 0 4px; }
.fi-pins1 .fi-btn { min-height: 24px; height: 24px; padding: 0 8px; white-space: nowrap; }
.fi-pins1 .fi-grow { flex: 1 1 60px; min-width: 0; }
.fi-pins1 .fi-legend { margin-top: 2px; }
.fi-active { padding: 0 2px; }
.fi-active .fi-btn { min-height: 22px; padding: 0 8px; }
@media (max-width: 700px) { .fi-ib { width: 40px; height: 40px; } .fi-pins1 .is-in, .fi-pins1 .fi-btn { height: 40px; } }
.fi-pin-dot { width: 9px; height: 9px; border-radius: 50%; flex: none; }
@media (max-width: 700px) { .fi-btn, .fi-chip, .fi-leg { min-height: 34px; } .fi-grid { grid-template-columns: 1fr 1fr; } .fi-prow { grid-template-columns: minmax(0, 1fr) auto auto; } .fi-prow .fi-pkey { grid-column: 1 / -1; } .fi-prow .fi-btn { min-height: 34px; } .fi-prow .is-in { min-height: 34px; } }
`;

function ensureStyles(): void {
  if (document.getElementById(STYLE_ID)) return;
  const s = document.createElement('style');
  s.id = STYLE_ID;
  s.textContent = CSS;
  document.head.appendChild(s);
}

const ROW_H = 34;
/** Metres for a list: 0.4 m, 12.3 m, 140 m. */
export const formatDistance = (m: number): string => `${m < 10 ? Math.round(m * 10) / 10 : Math.round(m)} m`;
const VIRTUAL_OVER = 300;

function lastTemplates(): Record<string, string> {
  const j = readStored('issues.field.lastTemplate');
  return j && typeof j === 'object' ? (j as Record<string, string>) : {};
}
function rememberTemplate(type: string, name: string): void {
  writeStored('issues.field.lastTemplate', { ...lastTemplates(), [type]: name });
}

interface Draft {
  type: string;
  title: string;
  titleTemplate: string;
  /** Storey guid or name; '' = automatic. */
  level: string;
  template: string;
  values: Record<string, FieldValue | undefined>;
  place: 'selection' | 'click' | 'none';
  skipAnchored: boolean;
  /** The bulk button was pressed once for a count above the limit that asks first. */
  armed: boolean;
}

export interface FieldPanel extends FieldSlots {
  /** Open or close a form from scripts and tests. */
  openForm(f: 'quick' | 'bulk' | 'templates' | 'saveset' | null, prefill?: { type?: string; title?: string }): void;
  readonly form: 'quick' | 'bulk' | 'templates' | 'saveset' | null;
  /** The tree view (scripts and tests). */
  readonly tree_: IssueTreeView;
  /** "Find related…" on an issue: open it with the form unfolded. */
  openRelated(guid: string): void;
  dispose(): void;
}

const valueKey = (set: string, prop: string): string => `${set}.${prop}`;

export function buildFieldPanel(state: FieldState, host: FieldHost, ctx: CreateCtx, actions: PanelActions, requestRender: () => void, selected: () => string): FieldPanel {
  ensureStyles();
  let form: 'quick' | 'bulk' | 'templates' | 'saveset' | null = null;
  let openChip: string | null = null;
    const types = (): string[] => [...new Set([...DEFAULT_TYPES, ...host.topics().map((t) => t.topicType)].filter(Boolean))];
  const related: { types: string[]; relation: RelationName; within: string; ref: string; forGuid: string; open: boolean; error: string } = { types: [], relation: 'level', within: '10', ref: '', forGuid: '', open: false, error: '' };
  const draft: Draft = { type: 'Punch', title: '', titleTemplate: DEFAULT_TITLE_TEMPLATE, level: '', template: '', values: {}, place: 'selection', skipAnchored: true, armed: false };

  const btn = (label: string, run: () => void, o: { primary?: boolean; title?: string; act?: string; disabled?: string | false } = {}): HTMLButtonElement => {
    const b = el('button', `fi-btn${o.primary ? ' primary' : ''}`, { type: 'button' }, label);
    if (o.title) b.title = o.title;
    if (o.act) b.setAttribute('data-act', o.act);
    if (o.disabled) {
      b.disabled = true;
      b.title = o.disabled;
    }
    b.addEventListener('click', () => { if (!b.disabled) run(); });
    return b;
  };
  const stop = (e: Event): void => e.stopPropagation();
  const text = (key: string, value: string, on: (v: string) => void, attrs: Record<string, string> = {}): HTMLInputElement => {
    const i = el('input', 'is-in', { type: 'text', 'data-keep': `fi-${key}`, 'data-field': `fi-${key}`, ...attrs });
    i.value = value;
    i.addEventListener('keydown', stop);
    i.addEventListener('input', () => on(i.value));
    return i;
  };
  const labelled = (name: string, control: HTMLElement, cls = ''): HTMLLabelElement => {
    const l = el('label', `fi-lbl ${cls}`.trim());
    l.append(el('span', undefined, undefined, name), control);
    return l;
  };
  const select = (key: string, options: Array<[string, string]>, value: string, on: (v: string) => void): HTMLSelectElement => {
    const s = el('select', 'is-in', { 'data-field': `fi-${key}` });
    for (const [v, l] of options) s.appendChild(el('option', undefined, { value: v }, l));
    s.value = value;
    s.addEventListener('change', () => on(s.value));
    return s;
  };
  const rerender = (): void => requestRender();
  const props = createPropsUi({
    templates: () => host.templates(),
    setTemplates: (t) => actions.setTemplates(t),
    update: (topics, fn, names) => actions.update(topics, fn, names),
    say: (t) => actions.say(t),
    rerender,
    values: (col) => state.compute().table.values(col, 30).map((v) => String(v.value)),
    keys: (set) => state.compute().table.columns().filter((c) => c.source === 'pset' && c.name.startsWith(`${set}.`)).map((c) => c.name.slice(set.length + 1)),
    topics: () => host.topics(),
    openIssue: (g) => actions.select(g),
  });

  // ---------------------------------------------------------------- templates and property inputs

  const templates = (): FieldTemplate[] => host.templates();
  const templateOf = (name: string): FieldTemplate | undefined => templates().find((t) => t.name === name);
  const templateFor = (type: string): FieldTemplate | undefined => templateOf(draft.template) ?? templates().find((t) => !t.types?.length || t.types.includes(type));

  function propInput(set: string, d: FieldPropDef, current: FieldValue | undefined, on: (v: FieldValue | undefined) => void, listId: string, hint?: string): HTMLElement {
    const key = valueKey(set, d.name);
    let node: HTMLElement;
    if (d.kind === 'boolean') {
      const c = el('input', undefined, { type: 'checkbox', 'data-field': `fi-prop-${key}` });
      c.checked = current === true;
      c.addEventListener('change', () => on(c.checked));
      return labelled(d.name, c, 'chk');
    }
    const i = el('input', 'is-in', { type: d.kind === 'number' ? 'number' : d.kind === 'date' ? 'date' : 'text', 'data-keep': `fi-prop-${key}`, 'data-field': `fi-prop-${key}`, ...(hint ? { placeholder: hint } : {}) });
    i.value = current === undefined ? (d.default === undefined ? '' : String(d.default)) : String(current);
    if (current === undefined && d.default !== undefined) on(d.default);
    i.addEventListener('keydown', stop);
    i.addEventListener('input', () => on(i.value === '' ? undefined : d.kind === 'number' && Number.isFinite(Number(i.value)) ? Number(i.value) : i.value));
    node = i;
    if (d.kind === 'choice') {
      const opts = new Set<string>(d.options ?? []);
      for (const v of state.compute().table.values(key, 30)) opts.add(String(v.value));
      if (opts.size) {
        const dl = el('datalist', undefined, { id: listId });
        for (const o of opts) dl.appendChild(el('option', undefined, { value: o }));
        i.setAttribute('list', listId);
        const w = el('span');
        w.style.display = 'contents';
        w.append(i, dl);
        node = w;
      }
    }
    return labelled(d.name + (d.fromElement ? ' (from element)' : ''), node);
  }

  const propsBlock = (set: string, vals: IssuePsets, onSet: (prop: string, v: FieldValue | undefined) => void): HTMLElement => {
    const tpl = templateOf(set);
    const grid = el('div', 'fi-grid', { 'data-psets': set });
    for (const d of tpl?.props ?? []) {
      grid.appendChild(propInput(set, d, vals[set]?.[d.name], (v) => onSet(d.name, v), `fi-dl-${set}-${d.name}`.replace(/\s+/g, '_'), d.fromElement ? `from ${d.fromElement}` : undefined));
    }
    return grid;
  };

  const draftPsets = (): IssuePsets => {
    const out: IssuePsets = {};
    const tpl = templateFor(draft.type);
    if (!tpl) return out;
    for (const d of tpl.props) {
      const v = draft.values[valueKey(tpl.name, d.name)];
      if (v !== undefined && v !== '') (out[tpl.name] ??= {})[d.name] = v;
    }
    return out;
  };

  const selectedGuid = (): string | undefined => {
    const m = host.model();
    const sel = host.selection();
    return m && sel.length === 1 ? m.elements[sel[0]!]?.globalId : undefined;
  };

  const levelOptions = (): Array<[string, string]> => {
    const m = host.model();
    const g = selectedGuid();
    const auto = m && g ? deriveLevel(m, { elementGuid: g, z: undefined }) : undefined;
    const opts: Array<[string, string]> = [['', auto ? `Automatic (${auto.name})` : 'Automatic']];
    for (const s of m?.storeys ?? []) opts.push([s.guid ?? s.name, `${s.name} (${s.elevation} m)`]);
    return opts;
  };
  const levelFromChoice = (v: string): IssueLevel | undefined => {
    if (!v) return undefined;
    const s = host.model()?.storeys.find((x) => (x.guid ?? x.name) === v);
    return s ? { name: s.name, elevation: s.elevation, ...(s.guid ? { storeyGuid: s.guid } : {}), source: 'manual' } : undefined;
  };

  // ---------------------------------------------------------------- forms

  function typeAndTemplate(): HTMLElement {
    const wrap = el('div', 'fi-grid');
    const typeSel = select('type', typeOptions(types()), optionOf(types(), draft.type), (v) => {
      draft.type = v;
      draft.template = lastTemplates()[v] ?? '';
      rerender();
    });
    const tpls = templates();
    const cur = draft.template || templateFor(draft.type)?.name || '';
    const tplSel = select('template', [['', 'No properties'], ...tpls.map((t) => [t.name, t.name] as [string, string])], draft.template === '' && cur === '' ? '' : cur, (v) => {
      draft.template = v;
      if (v) rememberTemplate(draft.type, v);
      rerender();
    });
    wrap.append(labelled('Type', typeSel), labelled('Properties', tplSel));
    return wrap;
  }

  function templateProps(): HTMLElement | null {
    const tpl = draft.template ? templateOf(draft.template) : undefined;
    if (!tpl) return null;
    return propsBlock(tpl.name, Object.fromEntries([[tpl.name, Object.fromEntries(tpl.props.map((d) => [d.name, draft.values[valueKey(tpl.name, d.name)]]).filter(([, v]) => v !== undefined))]]) as IssuePsets, (p, v) => {
      draft.values[valueKey(tpl.name, p)] = v;
    });
  }

  function quickForm(): HTMLElement {
    const f = el('div', 'fi-form', { 'data-form': 'quick' });
    f.appendChild(el('h4', undefined, undefined, 'Quick create'));
    if (!draft.template) draft.template = lastTemplates()[draft.type] ?? templateFor(draft.type)?.name ?? '';
    f.appendChild(typeAndTemplate());
    f.appendChild(labelled('Title', text('title', draft.title, (v) => { draft.title = v; }, { placeholder: 'What needs doing', 'aria-label': 'Title' })));
    const one = !!selectedGuid();
    if (!one && draft.place === 'selection') draft.place = 'click';
    f.appendChild(
      labelled('Pin', select('place', [['selection', one ? 'On the selected element' : 'On the selected element (select one)'], ['click', 'Click on the model'], ['none', 'No pin']], draft.place, (v) => { draft.place = v as Draft['place']; })),
    );
    f.appendChild(labelled('Level', select('level', levelOptions(), draft.level, (v) => { draft.level = v; })));
    const p = templateProps();
    if (p) f.appendChild(p);
    const ph = actions.photos;
    if (ph) {
      const n = ph.count();
      const r = el('div', 'fi-row', { 'data-photo-quick': '' });
      const phone = actions.phone();
      r.appendChild(btn(n ? '\u{1F4F7} Add another photo' : '\u{1F4F7} Start from a photo', () => ph.pick(phone ? 'camera' : 'file', () => rerender()), { act: 'quick-photo', title: phone ? 'Take a photo with the camera, mark it up, and make the issue from it' : 'Choose a picture, mark it up, and make the issue from it' }));
      if (phone) r.appendChild(btn('From gallery', () => ph.pick('gallery', () => rerender()), { act: 'quick-photo-gallery' }));
      if (n) r.appendChild(el('span', 'is-meta', { 'data-photo-quick-count': '' }, `${n} photo${n === 1 ? '' : 's'} will be added`));
      f.appendChild(r);
    }
    const go = btn('Create', () => {
      const q: QuickCreate = { type: draft.type, title: draft.title.trim() || typeLabel(draft.type), psets: draftPsets() };
      const lv = levelFromChoice(draft.level);
      if (lv) q.level = lv;
      const g = selectedGuid();
      if (g && draft.place === 'selection') q.elementGuid = g;
      const guid = actions.quick(q, draft.place === 'selection' && !g ? 'none' : draft.place);
      if (guid) {
        if (actions.photos?.count()) void actions.photos.attach(guid);
        draft.title = '';
        draft.values = {};
        form = null;
        rerender();
      }
    }, { primary: true, act: 'quick-go' });
    f.appendChild(el('div', 'fi-row')).append(go, btn('Cancel', () => { actions.photos?.discard(); form = null; rerender(); }, { act: 'quick-cancel' }));
    return f;
  }

  const bulkOf = (): BulkCreate => {
    const m = host.model();
    const guids = (m ? host.selection().map((id) => m.elements[id]?.globalId) : []).filter((g): g is string => !!g);
    return { type: draft.type, titleTemplate: draft.titleTemplate, psets: draftPsets(), elementGuids: guids, skipAnchored: draft.skipAnchored };
  };

  function bulkForm(): HTMLElement {
    const f = el('div', 'fi-form', { 'data-form': 'bulk' });
    f.appendChild(el('h4', undefined, undefined, 'Bulk create on the selection'));
    if (!draft.template) draft.template = lastTemplates()[draft.type] ?? templateFor(draft.type)?.name ?? '';
    f.appendChild(typeAndTemplate());
    f.appendChild(labelled('Title template ({type} {tag} {name} {class} {level})', text('title-template', draft.titleTemplate, (v) => { draft.titleTemplate = v; })));
    const p = templateProps();
    if (p) f.appendChild(p);
    const skip = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-skip' });
    skip.checked = draft.skipAnchored;
    skip.addEventListener('change', () => { draft.skipAnchored = skip.checked; draft.armed = false; rerender(); });
    f.appendChild(labelled('Skip elements that already have an open issue of this type', skip, 'chk'));
    const b = bulkOf();
    const plan = b.elementGuids.length ? bulkTopics(ctx, b) : null;
    const n = plan?.topics.length ?? 0;
    f.appendChild(el('div', 'fi-count', { 'data-bulk-count': String(n) }, plan ? `${n} issue${n === 1 ? '' : 's'} will be made${plan.skipped ? `, ${plan.skipped} skipped` : ''}${plan.truncated ? `, ${plan.truncated} over the limit of ${BULK_LIMIT}` : ''}.` : 'Select elements in the model first.'));
    const label = draft.armed ? `Click again to make ${n} issues` : 'Create';
    const go = btn(label, () => {
      if (n > BULK_CONFIRM && !draft.armed) {
        draft.armed = true;
        rerender();
        return;
      }
      draft.armed = false;
      const r = actions.bulk(bulkOf());
      actions.say(`${r.created} issue${r.created === 1 ? '' : 's'} made${r.skipped ? `, ${r.skipped} skipped` : ''}.`);
      form = null;
      rerender();
    }, { primary: true, act: 'bulk-go', disabled: n ? false : 'Select elements first' });
    f.appendChild(el('div', 'fi-row')).append(go, btn('Cancel', () => { form = null; draft.armed = false; rerender(); }, { act: 'bulk-cancel' }));
    return f;
  }

  const draftTpl: { name: string; props: Array<{ name: string; kind: FieldPropDef['kind']; options: string; label: boolean; private: boolean; fromElement: string }> } = { name: '', props: [] };
  function templatesForm(): HTMLElement {
    const f = el('div', 'fi-form', { 'data-form': 'templates' });
    f.appendChild(el('h4', undefined, undefined, 'Templates (property sets of an issue)'));
    for (const t of templates()) {
      f.appendChild(el('div', 'is-meta', undefined, `${t.name}: ${t.props.map((p) => `${p.name} (${p.kind}${p.private ? ', private' : ''})`).join(', ') || 'no properties'}`));
    }
    f.appendChild(el('div', 'is-h', undefined, 'Add a property'));
    const set = select('tpl-set', [...templates().map((t) => [t.name, t.name] as [string, string]), ['\u0000new', 'New template...']], draftTpl.name || templates()[0]?.name || '\u0000new', (v) => { draftTpl.name = v; rerender(); });
    const grid = el('div', 'fi-grid');
    const name = text('tpl-prop', draftTpl.props[0]?.name ?? '', (v) => { (draftTpl.props[0] ??= { name: '', kind: 'text', options: '', label: false, private: false, fromElement: '' }).name = v; });
    const cur = (): (typeof draftTpl.props)[number] => (draftTpl.props[0] ??= { name: '', kind: 'text', options: '', label: false, private: false, fromElement: '' });
    const kind = select('tpl-kind', (['text', 'number', 'boolean', 'date', 'choice', 'person'] as const).map((k) => [k, k] as [string, string]), cur().kind, (v) => { cur().kind = v as FieldPropDef['kind']; });
    const opts = text('tpl-options', cur().options, (v) => { cur().options = v; }, { placeholder: 'North, South' });
    grid.append(labelled('Set', set), labelled('Property', name), labelled('Kind', kind), labelled('Options (comma)', opts));
    f.appendChild(grid);
    const pv = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-tpl-private' });
    pv.checked = cur().private;
    pv.addEventListener('change', () => { cur().private = pv.checked; });
    const lb = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-tpl-label' });
    lb.checked = cur().label;
    lb.addEventListener('change', () => { cur().label = lb.checked; });
    f.append(labelled('Private (never in the console, the ledger, a label or an export)', pv, 'chk'), labelled('Also write as a BCF label', lb, 'chk'));
    const add = btn('Add property', () => {
      const p = cur();
      const setName = draftTpl.name && draftTpl.name !== '\u0000new' ? draftTpl.name : templates()[0]?.name ?? 'Field';
      if (!p.name.trim() || /[.'"]/.test(p.name)) return actions.say('Give the property a name without dot or quote.');
      const all = templates().map((t) => ({ ...t, props: [...t.props] }));
      let t = all.find((x) => x.name === setName);
      if (!t) all.push((t = { name: setName, props: [] }));
      if (t.props.some((x) => x.name === p.name.trim())) return actions.say(`${setName} already has ${p.name.trim()}.`);
      const def: FieldPropDef = { name: p.name.trim(), kind: p.kind };
      const o = p.options.split(',').map((x) => x.trim()).filter(Boolean);
      if (o.length) def.options = o;
      if (p.private) def.private = true;
      if (p.label) def.label = true;
      t.props.push(def);
      draftTpl.props = [];
      actions.setTemplates(all);
      rerender();
    }, { act: 'tpl-add' });
    f.appendChild(el('div', 'fi-row')).append(add, btn('Close', () => { form = null; rerender(); }, { act: 'tpl-close' }));
    return f;
  }

  // ---------------------------------------------------------------- filter

  const colLabel = (col: string, all: readonly string[]): string => {
    const dot = col.indexOf('.');
    if (dot < 0) return col === 'level' ? 'Level' : col[0]!.toUpperCase() + col.slice(1);
    const prop = col.slice(dot + 1);
    return all.filter((c) => c.endsWith(`.${prop}`)).length > 1 ? col : prop;
  };

  /** Location roles of the path (unit, part, cell) and the facets of the anchor element. */
  const LOCATION_COLUMNS = ['unit', 'part', 'cell', 'facility', 'zone', 'system'];

  /** The columns the chips, the colouring and the grouping offer. */
  function columnsInfo(): { c: ReturnType<FieldState['compute']>; psetCols: string[]; locCols: string[] } {
    const c = state.compute();
    const psetCols = c.table.columns().filter((x) => x.source === 'pset').map((x) => x.name);
    const rank = (n: string): number => (/\.Specialty$/i.test(n) ? 0 : /\.Area$/i.test(n) ? 1 : 2);
    psetCols.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
    // location roles and facets (partitions): only those some issue has a value for; `part` only when it says more than the level
    if (c.all.length) actions.ensurePartitions();
    const hasPart = c.all.some((t) => t.field?.location?.entries.some((e) => ROLE_OF_KIND[e.kind] === 'part'));
    const locCols = LOCATION_COLUMNS.filter((col) => (col !== 'part' || hasPart) && c.table.values(col, 1).length);
    return { c, psetCols, locCols };
  }

  const filterCount = (): number => Object.values(state.filter.pick).filter((v) => v.length > 0).length + (state.filter.query?.trim() ? 1 : 0);

  /** The Filter section: field chips and their values, the query box, dimming. (Status chips and the text search are the panel's own.) */
  function filterBody(): HTMLElement[] {
    const out: HTMLElement[] = [];
    const { c, psetCols, locCols } = columnsInfo();
    if (!c.all.length) return out;
    const cols = ['type', 'status', 'level', ...locCols, ...psetCols];
    const chips = el('div', 'fi-chips', { 'data-fi-chips': '', role: 'group', 'aria-label': 'Issue filters' });
    for (const col of cols) {
      if (col !== 'type' && col !== 'status' && !c.table.values(col, 1).length) continue;
      const picked = state.filter.pick[col] ?? [];
      const b = el('button', 'fi-chip', { type: 'button', 'data-chip': col, 'aria-pressed': String(picked.length > 0), 'aria-expanded': String(openChip === col) }, `${colLabel(col, psetCols)}${picked.length ? ` (${picked.length})` : ''}`);
      b.addEventListener('click', () => { openChip = openChip === col ? null : col; rerender(); });
      chips.appendChild(b);
    }
    out.push(chips);
    if (openChip) {
      const col = openChip;
      const vals = c.table.values(col, 60);
      const box = el('div', 'fi-values', { 'data-chip-values': col });
      const picked = state.filter.pick[col] ?? [];
      for (const v of vals) {
        const on = picked.some((p) => p === v.value);
        const b = el('button', 'fi-chip', { type: 'button', 'data-value': String(v.value), 'aria-pressed': String(on) }, `${String(v.value)} ${v.count}`);
        b.addEventListener('click', () => state.togglePick(col, v.value));
        box.appendChild(b);
      }
      if (!vals.length) box.appendChild(el('span', 'fi-count', undefined, 'No values'));
      out.push(box);
    }
    out.push(labelled(`Query${c.query ? ` (${c.query})` : ''}`, text('query', state.filter.query ?? '', (v) => {
      state.filter.query = v;
      state.activeSet = null;
      queryTimer && clearTimeout(queryTimer);
      queryTimer = setTimeout(() => state.emit(), 300);
    }, { placeholder: "Specialty = 'Electrical' AND Area IN ('North', 'Pit')", 'aria-label': 'Issue query' })));
    const dim = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-dim' });
    dim.checked = state.dim;
    dim.addEventListener('change', () => state.setDim(dim.checked));
    out.push(labelled('Dim filtered-out pins instead of hiding them', dim, 'chk'));
    return out;
  }
  let queryTimer: ReturnType<typeof setTimeout> | null = null;

  /** Lines under the header: the relation in force, a query error, and "Clear filter" while any filter is on. */
  function notes(): HTMLElement[] {
    const out: HTMLElement[] = [];
    const c = state.compute();
    if (!c.all.length) return out;
    if (c.relation) {
      const r = c.relation;
      const how = r.relation.fn === 'sameLevel' ? 'same level as' : r.relation.fn === 'same' ? `same ${r.relation.key ?? 'value'} as` : r.relation.fn === 'distance' ? `${r.relation.within !== undefined ? `within ${r.relation.within} m of` : 'distance to'}` : `${r.relation.within !== undefined ? `within ${r.relation.within} m in plan of` : 'plan distance to'}`;
      out.push(el('div', 'fi-reflbl', { 'data-fi-relation': r.relation.fn }, `${how} ${r.refLabel ?? r.relation.ref}${r.distances.size ? ' · nearest first' : ''}`));
    }
    if (c.result.error) out.push(el('div', 'fi-err', { 'data-fi-error': '' }, c.result.error.message));
    else if (c.result.unknown.length) out.push(el('div', 'fi-count', undefined, `No issue has: ${c.result.unknown.join(', ')}`));
    if (state.active()) {
      const r = el('div', 'fi-row fi-active', { 'data-fi-active': '' });
      r.append(el('span', 'fi-count fi-grow', undefined, state.activeSet ? `Issue set "${state.activeSet}"` : 'Filter on'), btn('Clear filter', () => state.clearFilter(), { act: 'fi-clear' }));
      out.push(r);
    }
    return out;
  }

  // ---------------------------------------------------------------- pins row

  /** One line: Pins, colour by, legend toggle. The legend (hide and show groups) and the rules are under it while it is open. */
  function pinsRow(): HTMLElement | null {
    const { c, psetCols, locCols } = columnsInfo();
    if (!c.all.length) return null;
    const colourCols: Array<[string, string]> = [['type', 'Type'], ['status', 'Status'], ['level', 'Level'], ...locCols.map((p) => [`col:${p}`, colLabel(p, psetCols)] as [string, string]), ...psetCols.map((p) => [`col:${p}`, colLabel(p, psetCols)] as [string, string])];
    const cv = typeof state.colourBy === 'string' ? state.colourBy : `col:${state.colourBy.column}`;
    if (!colourCols.some(([v]) => v === cv)) colourCols.push([cv, typeof state.colourBy === 'string' ? state.colourBy : state.colourBy.column]);
    const parse = (v: string): ColourBy => (v.startsWith('col:') ? { column: v.slice(4) } : v) as ColourBy;
    const box = el('div', 'fi-pinsrow fi-pins1', { 'data-fi-pins': '' });
    const pr = el('div', 'fi-row fi-nowrap');
    const colourSel = select('colour', colourCols, cv, (v) => state.setColour(parse(v)));
    colourSel.setAttribute('aria-label', 'Colour pins by');
    colourSel.classList.add('fi-grow');
    const leg = c.style.legend;
    const off = state.hidden.size + state.rules.length;
    const lt = el('button', 'fi-btn fi-legtoggle', { type: 'button', 'data-act': 'fi-legend-toggle', 'aria-expanded': String(legendOpen), title: 'Show the legend: hide or show the pins of a colour group' }, `Legend${off ? ` · ${off} hidden` : ''} ${legendOpen ? '▴' : '▾'}`);
    lt.addEventListener('click', () => { legendOpen = !legendOpen; rerender(); });
    pr.append(el('span', 'fi-lbl-inline', undefined, 'Pins'), colourSel, lt);
    if (state.rules.length || state.hidden.size || cv !== 'type') pr.appendChild(btn('Reset', () => state.resetPins(), { act: 'fi-pins-reset', title: 'Show all pins again, coloured by type' }));
    box.appendChild(pr);
    if (legendOpen) {
      if (leg.length || state.hidden.size) {
        const lg = el('div', 'fi-legend', { 'data-fi-legend': '', role: 'group', 'aria-label': 'Colour legend' });
        for (const e of leg) {
          const b = el('button', `fi-leg${e.hidden ? ' off' : ''}`, { type: 'button', 'data-legend': e.label, 'aria-pressed': String(!e.hidden), title: e.hidden ? 'Show these pins and rows (shift-click: show only this group)' : 'Hide these pins and rows (shift-click: show only this group)' });
          const dot = el('i');
          dot.style.background = e.colour;
          b.append(dot, document.createTextNode(`${e.label} ${e.count}`));
          b.addEventListener('click', (ev) => {
            if (ev.shiftKey) state.showOnly(e.label, leg.map((x) => x.label));
            else state.toggleHidden(e.label);
          });
          lg.appendChild(b);
        }
        // hidden entries drop out of `style.legend` counts only when no pin remains; keep the ones the user hid reachable
        for (const h of state.hidden) {
          if (leg.some((e) => e.label === h)) continue;
          const b = el('button', 'fi-leg off', { type: 'button', 'data-legend': h, 'aria-pressed': 'false' }, h);
          b.addEventListener('click', () => state.toggleHidden(h));
          lg.appendChild(b);
        }
        box.appendChild(lg);
      }
      if (state.rules.length) box.appendChild(el('div', 'fi-count', { 'data-fi-rules': String(state.rules.length), title: state.rules.map(ruleText).join('\n') }, `${c.pinColours.size} pin${c.pinColours.size === 1 ? '' : 's'} shown · rules: ${state.rules.map(ruleText).join('; ')}`));
    }
    return box;
  }
  let legendOpen = false;

  // ---------------------------------------------------------------- the group bar

  const groupView: GroupByView = { open: false };
  const groupHost = (): GroupByHost => {
    const { c, psetCols } = columnsInfo();
    const fields = groupFields(c.table.columns(), state.tree.assignee);
    return {
      levels: () => state.tree.levels,
      fields: () => fields,
      columns: () => [...psetCols],
      presets: () => usablePresets((n) => !!c.table.accessor(n)),
      assignee: () => state.tree.assignee,
      setAssignee: (on) => state.setAssigneeOptIn(on),
      setLevels: (l) => state.setLevels(l),
      sort: () => state.tree.sort,
      setSort: (s) => state.setSort(s),
    };
  };
  let lastRoots: TreeNode[] = [];

  function groupBar(): HTMLElement | null {
    const c = state.compute();
    if (!c.all.length) return null;
    const bar = el('div', 'fi-gbar', { 'data-fi-groupbar': '' });
    const row = buildGroupByRow(groupHost(), groupView, rerender);
    row.classList.add('fi-grow');
    bar.appendChild(row);
    const flat = state.tree.levels.length === 0;
    if (!flat) {
      const mk = (act: string, glyph: string, label: string, run: () => void): HTMLButtonElement => {
        const b = el('button', 'fi-ib', { type: 'button', 'data-act': act, 'aria-label': label, title: label }, glyph);
        b.addEventListener('click', run);
        return b;
      };
      bar.append(
        mk('fi-collapse-all', '⊟', 'Collapse all groups', () => state.setCollapsed(groupKeys(lastRoots))),
        mk('fi-expand-all', '⊞', 'Expand all groups', () => state.setCollapsed([])),
      );
    }
    const n = c.visible.size;
    const total = c.all.length;
    bar.appendChild(el('span', 'fi-count fi-total', { 'data-fi-count': String(n), title: `${n} of ${total} issue${total === 1 ? '' : 's'}${state.activeSet ? ` · set "${state.activeSet}"` : ''}` }, n === total ? String(total) : `${n}/${total}`));
    return bar;
  }

  // ---------------------------------------------------------------- forms, commands

  /** The issues picked in the list (ctrl or shift click on a row, or "Select shown"): count, clear, and the property form for all of them. */
  function pickedBar(): HTMLElement {
    const byGuid = new Map(state.compute().all.map((t) => [t.guid, t]));
    const topics = [...state.picked].map((g) => byGuid.get(g)).filter((t): t is FieldTopic => !!t);
    const box = el('div', 'fi-form', { 'data-fi-picked': String(topics.length) });
    const head = el('div', 'fi-row');
    head.append(el('strong', undefined, undefined, `${topics.length} issue${topics.length === 1 ? '' : 's'} selected`), btn('Export for the field…', () => actions.exportField(), { act: 'fi-export-field-picked', primary: true, title: 'An interactive page or PDF sheets of the selected issues' }), btn('Clear', () => state.setPicked([]), { act: 'fi-pick-clear' }));
    const st = el('select', 'fi-in fi-grow', { 'aria-label': 'Set the status of the selected issues', 'data-act': 'fi-pick-status' });
    st.append(el('option', undefined, { value: '' }, 'Set status…'));
    for (const n of actions.statusNames()) st.append(el('option', undefined, { value: n }, n));
    st.addEventListener('change', () => { if (st.value) { actions.setStatus(topics.map((t) => t.guid), st.value); actions.say(`${topics.length} issue${topics.length === 1 ? '' : 's'} set to ${st.value}.`); } });
    const row2 = el('div', 'fi-row');
    row2.append(btn('Select all shown', () => { const c2 = state.compute(); state.setPicked(c2.filtered.filter((t) => c2.visible.has(t.guid)).map((t) => t.guid)); }, { act: 'fi-pick-all', title: 'Pick every issue the list shows' }), st);
    box.append(head, row2, props.many(topics));
    return box;
  }

  function saveSetForm(): HTMLElement {
    const f = el('div', 'fi-form', { 'data-form': 'saveset' });
    f.appendChild(el('h4', undefined, undefined, 'Save the filter as an issue set'));
    const q = state.compute().query;
    f.appendChild(el('div', 'fi-count', undefined, q ? `Filter: ${q}` : 'No filter is set. Pick a chip or write a query first.'));
    let setName = '';
    const nm = text('set-name', '', (v) => { setName = v; }, { placeholder: 'Issue set name', 'aria-label': 'Issue set name' });
    nm.classList.add('fi-grow');
    const save = btn('Save as set', () => {
      const s = state.saveSet(setName || nm.value);
      actions.say(s ? `Saved the issue set "${s.name}" (${s.guids.length}). It is in the Sets tab.` : 'Give the set a name and set a filter first.');
      if (s) { form = null; rerender(); }
    }, { act: 'fi-save-set', primary: true, title: 'Keep this filter as an issue search set; the Sets tab lists it under Issue sets' });
    const r = el('div', 'fi-row');
    r.append(nm, save, btn('Cancel', () => { form = null; rerender(); }, { act: 'fi-save-set-cancel' }));
    f.appendChild(r);
    return f;
  }

  function forms(): HTMLElement[] {
    const parts: HTMLElement[] = [];
    if (form === 'quick') parts.push(quickForm());
    else if (form === 'bulk') parts.push(bulkForm());
    else if (form === 'templates') parts.push(templatesForm());
    else if (form === 'saveset') parts.push(saveSetForm());
    if (state.picked.size) parts.push(pickedBar());
    return parts;
  }

  function commands(): FieldCommand[] {
    const nSel = host.selection().length;
    const toggle = (f: 'quick' | 'bulk' | 'templates' | 'saveset'): void => { form = form === f ? null : f; draft.armed = false; rerender(); };
    return [
      { menu: 'plus', order: 10, label: 'Quick create', act: 'fi-quick', title: 'Make one issue with a type, level and properties', run: () => toggle('quick') },
      { menu: 'plus', order: 11, label: `Bulk create${nSel ? ` (${nSel})` : ''}`, act: 'fi-bulk', title: 'One issue per selected element, anchored to it', disabled: nSel ? false : 'Select elements in the model first', run: () => toggle('bulk') },
      { menu: 'plus', order: 12, label: 'Import issues…', act: 'fi-import', title: actions.importAvailable() ? 'Import a CSV or JSON list of issues' : 'Not available in this build', run: () => { if (!actions.importIssues()) actions.say('The import dialog is not part of this build.'); } },
      { menu: 'plus', order: 13, label: 'Import field updates…', act: 'fi-updates', title: 'Apply the updates file a crew saved from a field page (Done, Not done, Constrained, Question)', run: () => actions.importUpdates() },
      ...((): FieldCommand[] => {
        const set = actions.sampleSet();
        return set ? [{ menu: 'more', order: 19, label: 'Load sample issues', act: 'fi-load-sample', title: `Add the ${set.rows} sample issues that ship for this model (a mix of types, statuses, priorities and levels), to try the views and the issue rounds`, run: () => actions.loadSample() }] : [];
      })(),
      { menu: 'more', order: 20, label: 'Templates', act: 'fi-templates', title: 'Property sets an issue can have', run: () => toggle('templates') },
      { menu: 'more', order: 21, label: 'Partitions…', act: 'fi-partitions', title: 'How the model is divided: units, levels, bays, chainage. Tag prefix, cluster gap, rename', run: () => actions.openPartitions() },
      { menu: 'more', order: 28, label: 'Export for the field…', act: 'fi-export-field', title: 'An interactive page (plan, 3D, GPS, compass) or PDF sheets for people on site', run: () => actions.exportField() },
      { menu: 'more', order: 29, label: 'Plan who does what…', act: 'fi-dispatch', title: 'Share the issues out over people or zones, put each walk in order, and make a page for each', run: () => actions.planDispatch() },
      { menu: 'more', order: 30, label: 'Export list (CSV)', act: 'fi-csv', title: 'Download the visible issues as CSV (private properties left out)', run: () => actions.csv() },
      {
        menu: 'more', order: 40, label: 'Select anchored elements', act: 'fi-select-anchored', title: 'Select and frame the elements the visible issues are pinned to',
        run: () => {
          const n = state.selectAnchored();
          actions.say(n ? `Selected ${n} anchored element${n === 1 ? '' : 's'}.` : 'The visible issues are not anchored to elements.');
        },
      },
      { menu: 'more', order: 41, label: 'Select shown issues', act: 'fi-pick-shown', title: 'Pick the shown issues in the list, to set a property on all of them', run: () => { const c2 = state.compute(); state.setPicked(c2.filtered.filter((t) => c2.visible.has(t.guid)).map((t) => t.guid)); } },
      { menu: 'more', order: 42, label: 'Save filter as issue set…', act: 'fi-save-set-open', title: 'Keep this filter as an issue search set; the Sets tab lists it under Issue sets', run: () => toggle('saveset') },
    ];
  }

  // ---------------------------------------------------------------- the tree

  let byGuidAt: { all: readonly FieldTopic[]; map: Map<string, FieldTopic> } | null = null;
  const byGuid = (g: string): FieldTopic | undefined => {
    const all = state.compute().all;
    if (!byGuidAt || byGuidAt.all !== all) byGuidAt = { all, map: new Map(all.map((t) => [t.guid, t])) };
    return byGuidAt.map.get(g);
  };

  /** Issues the menu of a row acts on: the picked ones when the row is one of several picked, else the row's own. */
  const targetsOf = (guid: string): string[] => (state.picked.size > 1 && state.picked.has(guid) ? [...state.picked] : [guid]);
  const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;

  function rowMenu(req: RowMenuRequest): void {
    const n = req.node;
    if (n.kind === 'group') {
      const eye = treeHost.eye(n);
      const items: MenuItem[] = [
        { label: eye === 'hidden' ? 'Show pins' : 'Hide pins', act: 'eye', disabled: eye === 'none', title: eye === 'none' ? 'No issue of this group has a pin' : undefined },
        { label: 'Select issues', act: 'select', title: 'Pick the issues of this group in the list' },
        { label: 'Set property on group…', act: 'props', title: `Set a property on all ${n.count} issues of this group` },
        { label: state.collapsed.has(n.key) ? 'Expand' : 'Collapse', act: 'toggle', sepBefore: true },
      ];
      openMenu({
        at: req.at, items, heading: `${n.label} (${plural(n.count, 'issue')})`, label: 'Issue group', returnFocus: req.returnFocus,
        onPick: (act) => {
          if (act === 'eye') state.setGroupPins(n, eye === 'hidden');
          else if (act === 'select') state.setPicked(n.guids);
          else if (act === 'props') { form = null; state.setPicked(n.guids); }
          else if (act === 'toggle') state.toggleCollapsed(n.key);
        },
      });
      return;
    }
    const t = byGuid(n.guid);
    if (!t) return;
    const targets = targetsOf(n.guid);
    const many = targets.length > 1;
    const anchored = !!t.pin?.elementGuid;
    const items: MenuItem[] = [
      { label: 'Open', act: 'open' },
      { label: 'Frame pin', act: 'frame', disabled: !t.pin, title: t.pin ? undefined : 'This issue has no pin' },
      { label: 'Select anchored element', act: 'anchor', disabled: !anchored, title: anchored ? undefined : 'This issue is not pinned to an element' },
      { label: many ? `Set type (${targets.length}) ▸` : 'Set type ▸', act: '', sub: actions.typeNames().map((x) => ({ label: x, act: `type:${x}` })), sepBefore: true },
      { label: many ? `Set status (${targets.length}) ▸` : 'Set status ▸', act: '', sub: actions.statusNames().map((x) => ({ label: x, act: `status:${x}` })) },
      { label: 'Find related…', act: 'related', sepBefore: true },
      { label: many ? `Delete ${targets.length} issues` : 'Delete', act: 'delete', danger: true, confirm: many ? `Click again to delete ${targets.length} issues` : 'Click again to delete', sepBefore: true },
    ];
    openMenu({
      at: req.at, items, heading: many ? plural(targets.length, 'issue') : `${t.pinNumber !== undefined ? `${t.pinNumber}. ` : ''}${t.title}`, label: 'Issue', returnFocus: req.returnFocus,
      onPick: (act) => {
        if (act === 'open') actions.openIssue(n.guid);
        else if (act === 'frame') actions.frame(n.guid);
        else if (act === 'anchor') { const k = actions.selectAnchoredOf([n.guid]); actions.say(k ? 'Selected the anchored element.' : 'This issue is not anchored to an element.'); }
        else if (act === 'related') openRelated(n.guid);
        else if (act === 'delete') actions.remove(targets);
        else if (act.startsWith('type:')) actions.setType(targets, act.slice(5));
        else if (act.startsWith('status:')) actions.setStatus(targets, act.slice(7));
      },
    });
  }

  /** "Find related…": open the issue with its form unfolded. */
  function openRelated(guid: string): void {
    related.forGuid = '';
    related.open = true;
    actions.openIssue(guid, { apply: false });
  }

  const treeHost: IssueTreeHost = {
    topic: (g) => byGuid(g),
    colour: (g) => state.compute().style.colours.get(g),
    groupColour: (g) => {
      const c = state.compute();
      const col = typeof state.colourBy === 'string' ? state.colourBy : state.colourBy.column;
      const label = legendLabelOf(g, col, c.style.legend);
      return label === null ? undefined : c.style.legend.find((e) => e.label === label)?.colour;
    },
    eye: (g) => {
      const c = state.compute();
      if (!pinnedAt || pinnedAt.all !== c.all) pinnedAt = { all: c.all, set: new Set(c.all.filter((t) => t.pin).map((t) => t.guid)) };
      return eyeState(g, pinnedAt.set, c.pinColours);
    },
    relation: (g) => {
      const rel = state.compute().relation;
      if (!rel) return null;
      const d = rel.distances.get(g);
      return { ...(d !== undefined ? { distance: formatDistance(d) } : {}), ...(rel.refGuid === g ? { reference: true } : {}) };
    },
    selected: () => selected(),
    picked: () => state.picked,
    hiddenIssue: (g) => !state.compute().visible.has(g),
    phone: () => actions.phone(),
    collapsed: () => state.collapsed,
    setCollapsed: (keys) => state.setCollapsed(keys),
    select: (g) => actions.select(g),
    open: (g) => actions.openIssue(g),
    pick: (guids, mode) => {
      if (mode === 'toggle') for (const g of guids) state.togglePicked(g);
      else state.setPicked(guids);
    },
    eyeClick: (g) => {
      const eye = treeHost.eye(g);
      if (eye !== 'none') state.setGroupPins(g, eye === 'hidden');
    },
    rowMenu,
  };
  let pinnedAt: { all: readonly FieldTopic[]; set: Set<string> } | null = null;
  const treeView = new IssueTreeView(treeHost);

  function tree(shown: readonly BcfTopic[], emptyText: string): HTMLElement {
    const c = state.compute();
    const topics = shown as readonly FieldTopic[];
    const dist = c.relation?.distances;
    // A distance relation lists the nearest first: one flat list, whatever the grouping (it comes back when the filter clears).
    const flatByDistance = !!dist && dist.size > 0;
    const roots = buildIssueTree(topics, { levels: flatByDistance ? [] : state.tree.levels, sort: state.tree.sort, model: host.model(), table: c.table, ...(dist ? { distances: dist } : {}) });
    lastRoots = roots;
    // a stored collapse set outlives the issues it was made for: forget keys that name no group any more (not while the list is empty)
    if (!flatByDistance && roots.length && state.collapsed.size) {
      const kept = pruneCollapsed(state.collapsed, roots);
      if (kept.size !== state.collapsed.size) state.collapsed = kept;
    }
    treeView.update(roots, emptyText);
    return treeView.root;
  }

  // ---------------------------------------------------------------- detail

  /** The reference text that finds this issue again: its external id when that is unique, else #pin number, else the guid. */
  function refOf(t: FieldTopic): string {
    const ext = t.field?.externalId?.trim();
    if (ext && host.topics().filter((x) => (x.field?.externalId ?? '').trim().toLowerCase() === ext.toLowerCase()).length === 1 && !/^#\d+$/.test(ext)) return ext;
    return t.pinNumber !== undefined ? `#${t.pinNumber}` : t.guid;
  }

  /** "Find related…": type, relation and reference become a query in the filter (list, pins and issue sets use it). */
  function relatedForm(t: FieldTopic): HTMLElement {
    if (related.forGuid !== t.guid) { related.forGuid = t.guid; related.ref = refOf(t); related.error = ''; }
    const box = el('details', 'fi-form fi-related', { 'data-fi-related': '' });
    box.open = related.open;
    box.addEventListener('toggle', () => { related.open = box.open; });
    box.appendChild(el('summary', undefined, undefined, 'Find related…'));
    const chips = el('div', 'fi-chips', { role: 'group', 'aria-label': 'Types' });
    const chip = (label: string, on: boolean, toggle: () => void, key: string): void => {
      const b = el('button', 'fi-chip', { type: 'button', 'aria-pressed': String(on), 'data-rel-type': key }, label);
      b.addEventListener('click', toggle);
      chips.appendChild(b);
    };
    chip('Any type', related.types.length === 0, () => { related.types = []; rerender(); }, '');
    for (const [ty, word] of typeOptions(types())) chip(word, related.types.includes(ty), () => { related.types = related.types.includes(ty) ? related.types.filter((x) => x !== ty) : [...related.types, ty]; rerender(); }, ty);
    const rels: Array<[string, string]> = [['level', 'On the same level'], ['unit', 'In the same unit'], ['part', 'In the same part'], ['cell', 'In the same cell'], ['distance', 'Within N metres'], ['planDistance', 'Within N metres in plan']];
    const sel = select('related-relation', rels, related.relation, (v) => { related.relation = v as RelationName; rerender(); });
    const dist = related.relation === 'distance' || related.relation === 'planDistance';
    const n = text('related-within', related.within, (v) => { related.within = v; }, { type: 'number', min: '0', step: 'any', 'aria-label': 'Distance in metres' });
    const ref = text('related-ref', related.ref, (v) => { related.ref = v; }, { 'aria-label': 'Reference issue', placeholder: 'ABC-123, #12 or an element tag' });
    const g = el('div', 'fi-grid');
    g.append(labelled('Relation', sel), ...(dist ? [labelled('Metres', n)] : []), labelled('Of the reference', ref));
    const go = btn('Show related', () => {
      const w = Number(n.value || related.within);
      let q: string;
      try { q = relationQuery({ ref: ref.value || related.ref, relation: related.relation, ...(dist ? { within: w } : {}), types: related.types }); } catch (e) { related.error = e instanceof Error ? e.message : 'Check the form'; rerender(); return; }
      const hit = applyFilter(state.compute().table, q);
      if (hit.error) { related.error = hit.error.bare; rerender(); return; }
      related.error = '';
      state.applyRelated(q);
      actions.say(`${hit.rows.length} related issue${hit.rows.length === 1 ? '' : 's'}. The filter holds the query; Clear filter removes it.`);
      actions.showList();
    }, { primary: true, act: 'fi-related-go', title: 'Put the query in the filter: the list, the pins and "Save as set" use it' });
    box.append(el('div', 'fi-count', undefined, 'Issues of these types that stand in this relation to the reference.'), chips, g);
    if (related.error) box.appendChild(el('div', 'fi-err', { 'data-fi-related-error': '' }, related.error));
    box.appendChild(go);
    return box;
  }

  function detail(t: BcfTopic): HTMLElement[] {
    const ft = t as FieldTopic;
    const box = el('div', 'fi-detail', { 'data-field-detail': t.guid });
    box.appendChild(el('div', 'is-h', undefined, 'Level and location'));
    const m = host.model();
    const cur = ft.field?.level;
    const opts: Array<[string, string]> = [['', 'No level']];
    for (const s of m?.storeys ?? []) opts.push([s.guid ?? s.name, s.name]);
    if (cur && !opts.some(([v]) => v === (cur.storeyGuid ?? cur.name))) opts.push([cur.storeyGuid ?? cur.name, cur.name]);
    const lvl = select('detail-level', opts, cur ? cur.storeyGuid ?? cur.name : '', (v) => {
      actions.edit(t, { level: v ? levelFromChoice(v) ?? { name: v, source: 'manual' } : null });
    });
    const free = text('detail-level-text', '', () => undefined, { placeholder: 'Other level name', 'aria-label': 'Level name' });
    free.addEventListener('change', () => { if (free.value.trim()) actions.edit(t, { level: { name: free.value.trim(), source: 'manual' } }); });
    const g = el('div', 'fi-grid');
    g.append(labelled(`Level${cur ? ` (${cur.source})` : ''}`, lvl), labelled('Other level', free));
    box.appendChild(g);
    const where = topicPath(ft);
    const loc = el('div', 'is-meta', { 'data-fi-location': where.text, title: ft.field?.location?.entries.map((e) => `${e.name}: ${e.how}`).join('\n') ?? '' }, `Location: ${where.text || 'none found'}`);
    box.appendChild(loc);
    box.appendChild(props.section(ft));
    box.appendChild(relatedForm(ft));
    box.appendChild(btn("What's nearby", () => actions.workNear(t.guid), { act: 'fi-near-this', title: 'Open the plan in Nearby mode, anchored on this issue: flip through the issues around it, nearest first (no GPS needed)' }));
    if (ft.field?.anchor) box.appendChild(el('div', 'is-meta', undefined, `Placed: ${ft.field.anchor.how}${ft.field.anchor.tag ? ` (tag ${ft.field.anchor.tag})` : ''}${ft.field.source ? ` · source ${ft.field.source}` : ''}`));
    return [box];
  }

  return {
    commands,
    filterCount,
    filterBody,
    notes,
    forms,
    groupBar,
    pinsRow,
    tree,
    detail,
    treeHasFocus: () => treeView.hasFocus,
    focusTree: () => treeView.focus(),
    order: (shown) => state.order(shown),
    get tree_(): IssueTreeView { return treeView; },
    openForm(f, prefill) {
      form = f;
      if (prefill?.type && prefill.type !== draft.type) {
        draft.type = prefill.type;
        draft.template = lastTemplates()[prefill.type] ?? '';
        draft.values = {};
      }
      if (prefill?.title !== undefined) draft.title = prefill.title;
      if (f === 'quick' && prefill) draft.place = 'selection';
      if (f === 'bulk') draft.armed = false;
      rerender();
    },
    get form() { return form; },
    openRelated,
    dispose() { if (queryTimer) clearTimeout(queryTimer); },
  };
}
