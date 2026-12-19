// The "By classification" half of the Model tab: the switch (Model tree | By classification), the Group by controls and the tree
// computed from the facet values. The tree itself is the model tree's TreeView (virtualised, same keyboard): this file only
// feeds it rows. State (mode, grouping) is a per-viewer convenience kept in localStorage. Docs: docs-features/classification-tree.md.

import type { ElementId, SceneModel } from '../types';
import { MAX_LEVELS, PRESETS, buildClassTree, levelLabel, needsReview, parseUniformat, topKeys } from '../classify/classTree';
import type { ClassInfo, UniformatTable } from '../classify/classTree';
import type { FacetResult } from '../classify/facets/defs';
import uniformatJson from '../../public/classification/uniformat2.json';
import { el } from './dom';
import { openMenu } from './popupMenu';
import { DEFAULT_STATE, addLevel, breadcrumb, moveLevel, normalizeState, presetFor, removeLevel, reorderLevel, unusedFields } from './classTreeState';
import type { ClassTreeState } from './classTreeState';
import { matchesElement } from './treeModel';
import type { TreeNode } from './treeModel';
import type { TreeView } from './treeView';

const KEY = 'xray.classtree.v1';
const UF_KEY = 'xray.uniformat2.custom';

export type { ClassTreeState };

/** The minimum of the classifier the tree reads: the discipline results and the facet values by GlobalId. */
export interface ClassSource {
  results(): ReadonlyArray<{ id: string; discipline: { code: string; label: string }; subDiscipline?: { code: string; label: string } | null; needsReview?: boolean }>;
  facetResults(): ReadonlyMap<string, Readonly<Record<string, FacetResult | undefined>>> | Readonly<Record<string, Readonly<Record<string, FacetResult | undefined>>>>;
  /** Column names of the discipline and sub-discipline (for the queries of the nodes). */
  columns?(): { discipline: string; subDiscipline: string };
  /** The preferred order of the codes of each facet (its code list). */
  order?(): Record<string, string[]>;
}

/** One ClassInfo per element of the model, joined with the classifier's results. */
export function collectClassInfos(model: SceneModel, src: ClassSource | null): ClassInfo[] {
  const disc = new Map<string, ReturnType<ClassSource['results']>[number]>();
  const facets = src?.facetResults();
  const facetOf = (gid: string): Readonly<Record<string, FacetResult | undefined>> =>
    (facets instanceof Map ? facets.get(gid) : (facets as Record<string, Readonly<Record<string, FacetResult | undefined>>> | undefined)?.[gid]) ?? {};
  if (src) for (const r of src.results()) disc.set(r.id, r);
  const storeyName = new Map(model.storeys.map((s) => [s.id, s.name]));
  return model.elements.map((e) => {
    const d = disc.get(e.globalId);
    const info: ClassInfo = {
      id: e.id, name: e.name ?? '', globalId: e.globalId, ifcClass: e.ifcClass,
      storey: e.storey !== null && e.storey !== undefined ? storeyName.get(e.storey) ?? '' : '',
      facets: facetOf(e.globalId),
    };
    if (d) {
      info.discipline = { code: d.discipline.code, label: d.discipline.label };
      if (d.subDiscipline) info.subDiscipline = { code: d.subDiscipline.code, label: d.subDiscipline.label };
      if (d.needsReview) info.disciplineReview = true;
    }
    return info;
  });
}

let shipped: UniformatTable | null | undefined;

/** The UniFormat mapping in use: the one this viewer imported, else the shipped file. */
export function uniformatTable(): UniformatTable | null {
  try {
    const raw = localStorage.getItem(UF_KEY);
    if (raw) {
      const t = parseUniformat(JSON.parse(raw)).table;
      if (t) return t;
    }
  } catch {
    /* a broken stored mapping is no mapping */
  }
  if (shipped === undefined) shipped = parseUniformat(uniformatJson).table;
  return shipped;
}

function readState(): ClassTreeState {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? 'null') as unknown;
    if (v) return normalizeState(v);
  } catch {
    /* ignore */
  }
  return { ...DEFAULT_STATE, levels: DEFAULT_STATE.levels.slice() };
}

function writeState(s: ClassTreeState): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(s));
  } catch {
    /* ignore */
  }
}

/** The Source tree mode (src/sourcetree): the upstream model's tree beside the IFC. */
export interface SourceTreePort {
  /** A tree is held (linked or being linked): the third button shows. */
  available(): boolean;
  /** The rows for the filter text (lower case). */
  rows(q: string): { roots: TreeNode[]; expand: Set<string> } | null;
  /** The header: what was linked, in plain words with the technical detail alongside, and what went wrong. */
  header(): { lines: string[]; problems: string[]; waiting: string };
  /** "Save as search set" of a node: opens the criteria-set editor with the query of its path. */
  saveSearch(node: TreeNode): void;
}

export interface ClassTreeHost {
  /** The Source tree mode; absent: the mode is not offered. */
  sourceTree?: SourceTreePort;
  source(): ClassSource | null;
  model(): SceneModel | null;
  /** Open the criteria-set editor with this query. */
  saveQuery(query: string, name: string): void;
  /** Save these elements as a plain set (the node has no query). */
  saveIds(name: string, ids: readonly ElementId[]): string;
  /** Open the Classification tool (the empty state's link). Default: the toolbar's `classify` tool. */
  openClassification?(): void;
  /** The mode changed: the sidebar clears and re-routes its filter box. */
  modeChanged(): void;
}

export interface ClassTreePanel {
  /** The switch and the controls, to put above the tree. */
  readonly root: HTMLElement;
  readonly active: boolean;
  state(): ClassTreeState;
  setMode(mode: 'model' | 'class' | 'source'): void;
  /** The mode on screen: 'source' falls back to 'model' while no tree is held. */
  readonly mode: 'model' | 'class' | 'source';
  /** The Source tree mode is on screen. */
  readonly sourceActive: boolean;
  /** "Save as search set" for a source tree node. */
  saveSearch(node: TreeNode): void;
  setLevels(levels: string[]): void;
  /** Recompute after a new model, a new classification or a new filter. */
  refresh(opts?: { reset?: boolean }): void;
  setFilter(q: string): void;
  /** "Save as set" for a group node. */
  save(node: TreeNode): void;
  /** The nodes of the tree on screen (for scripts). */
  roots(): readonly TreeNode[];
}

export function createClassTreePanel(tree: TreeView, host: ClassTreeHost): ClassTreePanel {
  const st = readState();
  const root = el('div', 'ct');
  const seg = el('div', 'ct-seg', { role: 'group', 'aria-label': 'Model tab view' });
  const bModel = el('button', 'ct-seg-btn', { type: 'button', 'data-mode': 'model', 'data-help-key': 'Sidebar/Model tree view', 'data-help-title': 'Model tree' }, 'Model tree');
  const bClass = el('button', 'ct-seg-btn', { type: 'button', 'data-mode': 'class', 'data-help-key': 'Sidebar/By classification view', 'data-help-title': 'By classification' }, 'By classification');
  const bSource = el('button', 'ct-seg-btn', { type: 'button', 'data-mode': 'source', 'data-help-key': 'Sidebar/Source tree view', 'data-help-title': 'Source tree', hidden: '' }, 'Source tree');
  seg.append(bModel, bClass, bSource);
  const srcBox = el('div', 'ct-src', { 'data-role': 'source-header', role: 'status' });
  srcBox.style.display = 'none';

  const controls = el('div', 'ct-ctl', { 'data-role': 'class-controls' });
  const groupRow = el('div', 'ct-row');
  const crumb = el('button', 'ct-crumb', {
    type: 'button', 'data-role': 'groupby', 'aria-haspopup': 'dialog', 'aria-expanded': 'false', 'aria-label': 'Group by',
    'data-help-key': 'Sidebar/Group by', 'data-help-title': 'Group by',
  });
  const crumbText = el('span', 'ct-crumb-t');
  crumb.append(crumbText, el('span', 'ct-crumb-c', { 'aria-hidden': 'true' }, '▾'));
  groupRow.append(el('span', 'ct-lbl', undefined, 'Group by'), crumb);
  const pop = el('div', 'ct-pop', { role: 'dialog', 'aria-label': 'Group by', 'data-role': 'groupby-pop', hidden: '' });
  const backdrop = el('div', 'ct-backdrop', { hidden: '' });
  const presetBox = el('div', 'ct-chips', { role: 'radiogroup', 'aria-label': 'Group by preset', 'data-help-key': 'Sidebar/Group by preset', 'data-help-title': 'Group by preset' });
  const chips: HTMLButtonElement[] = [];
  for (const p of PRESETS) {
    const c = el('button', 'ct-chip', { type: 'button', role: 'radio', 'aria-checked': 'false', 'data-role': 'preset', 'data-preset': p.id, tabindex: '-1' }, p.label) as HTMLButtonElement;
    chips.push(c);
    presetBox.appendChild(c);
  }
  const levelBox = el('div', 'ct-lvls', { role: 'list', 'aria-label': 'Levels', 'data-help-key': 'Sidebar/Group level', 'data-help-title': 'Level' });
  const addBtn = el('button', 'btn ct-add', { type: 'button', 'data-role': 'add-level', 'aria-haspopup': 'menu', 'data-help-key': 'Sidebar/Add level', 'data-help-title': 'Add level' }, '+ Add level');
  const mapRow = el('div', 'ct-row ct-maprow');
  const mapBtn = el('button', 'btn', { type: 'button', 'data-help-key': 'Sidebar/UniFormat mapping', 'data-help-title': 'UniFormat mapping', title: 'Load your own mapping table from a JSON file' }, 'Mapping...');
  const mapReset = el('button', 'btn', { type: 'button', 'data-help-key': 'Sidebar/UniFormat mapping', 'data-help-title': 'UniFormat mapping', title: 'Go back to the shipped mapping table' }, 'Reset');
  const mapFile = el('input', undefined, { type: 'file', accept: 'application/json,.json', hidden: '' }) as HTMLInputElement;
  mapRow.append(mapBtn, mapReset, mapFile);
  const popTitle = el('div', 'ct-pop-h', undefined, 'Group by');
  pop.append(popTitle, el('div', 'ct-sec', undefined, 'Presets'), presetBox, el('div', 'ct-sec', undefined, 'Levels'), levelBox, addBtn, mapRow);
  const note = el('div', 'ct-note', { 'data-role': 'class-note', role: 'status' });
  const empty = el('div', 'ct-empty', { 'data-role': 'class-empty' });
  empty.append(document.createTextNode('Nothing classified yet. '));
  const emptyLink = el('button', 'ct-link', { type: 'button', 'data-role': 'open-classification' }, 'Open Classification');
  empty.append(emptyLink);
  groupRow.style.position = 'relative';
  controls.append(groupRow, note, empty);
  groupRow.append(pop);
  root.append(seg, srcBox, controls, backdrop);

  /** The mode on screen: the stored one, except that `source` needs a held tree. */
  const eff = (): 'model' | 'class' | 'source' => (st.mode === 'source' && !host.sourceTree?.available() ? 'model' : st.mode);
  let allInfos: ClassInfo[] = [];
  let shown: TreeNode[] = [];
  let filterQ = '';

  let isOpen = false;
  let rowFocus = 0;

  const renderLevels = (focusIdx?: number): void => {
    levelBox.textContent = '';
    const n = st.levels.length;
    rowFocus = Math.max(0, Math.min(rowFocus, n - 1));
    st.levels.forEach((id, i) => {
      const row = el('div', 'ct-lvl', { role: 'listitem', 'data-role': 'level', 'data-i': String(i), 'data-level': id, tabindex: i === rowFocus ? '0' : '-1', 'aria-label': `Level ${i + 1}: ${levelLabel(id)}` });
      const handle = el('span', 'ct-grip', { draggable: 'true', title: 'Drag to reorder', 'aria-hidden': 'true' }, '⋮⋮');
      const up = el('button', 'ct-ib', { type: 'button', 'data-act': 'up', 'aria-label': `Move ${levelLabel(id)} up`, title: 'Move up (Alt+Up)' }, '↑') as HTMLButtonElement;
      const dn = el('button', 'ct-ib', { type: 'button', 'data-act': 'down', 'aria-label': `Move ${levelLabel(id)} down`, title: 'Move down (Alt+Down)' }, '↓') as HTMLButtonElement;
      const rm = el('button', 'ct-ib', { type: 'button', 'data-act': 'remove', 'aria-label': `Remove ${levelLabel(id)}`, title: n <= 1 ? 'The last level cannot be removed' : 'Remove (Delete)' }, '×') as HTMLButtonElement;
      up.disabled = i === 0;
      dn.disabled = i === n - 1;
      rm.disabled = n <= 1;
      row.append(handle, el('span', 'ct-idx', undefined, String(i + 1)), el('span', 'ct-fname', undefined, levelLabel(id)), up, dn, rm);
      handle.addEventListener('dragstart', (e) => {
        e.dataTransfer?.setData('text/plain', String(i));
        if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move';
        row.classList.add('drag');
      });
      handle.addEventListener('dragend', () => row.classList.remove('drag'));
      row.addEventListener('dragover', (e) => {
        e.preventDefault();
        row.classList.add('over');
      });
      row.addEventListener('dragleave', () => row.classList.remove('over'));
      row.addEventListener('drop', (e) => {
        e.preventDefault();
        row.classList.remove('over');
        const from = Number(e.dataTransfer?.getData('text/plain'));
        if (Number.isInteger(from)) edit(reorderLevel(st.levels, from, i), i);
      });
      levelBox.appendChild(row);
    });
    if (focusIdx !== undefined) levelBox.querySelector<HTMLElement>(`.ct-lvl[data-i="${focusIdx}"]`)?.focus();
  };

  const syncControls = (): void => {
    const mode = eff();
    bSource.hidden = !host.sourceTree?.available();
    bModel.setAttribute('aria-pressed', String(mode === 'model'));
    bClass.setAttribute('aria-pressed', String(mode === 'class'));
    bSource.setAttribute('aria-pressed', String(mode === 'source'));
    bModel.classList.toggle('on', mode === 'model');
    bClass.classList.toggle('on', mode === 'class');
    bSource.classList.toggle('on', mode === 'source');
    controls.style.display = mode === 'class' ? '' : 'none';
    paintSource();
    const text = breadcrumb(st.levels);
    crumbText.textContent = text;
    crumb.title = `Group by ${text}`;
    const cur = presetFor(st.levels);
    chips.forEach((c, i) => {
      const on = PRESETS[i]!.id === cur;
      c.setAttribute('aria-checked', String(on));
      c.classList.toggle('on', on);
      c.tabIndex = on || (cur === 'custom' && i === 0) ? 0 : -1;
    });
    renderLevels();
    addBtn.hidden = st.levels.length >= MAX_LEVELS;
    const uf = st.levels.some((l) => l.startsWith('UF'));
    mapRow.style.display = uf ? '' : 'none';
    mapReset.style.display = hasCustomMapping() ? '' : 'none';
  };

  const hasCustomMapping = (): boolean => {
    try {
      return !!localStorage.getItem(UF_KEY);
    } catch {
      return false;
    }
  };

  const savedName = (key: string): string => {
    const names: string[] = [];
    const find = (n: TreeNode): boolean => {
      names.push(n.label);
      if (n.key === key) return true;
      for (const c of n.children) if (find(c)) return true;
      names.pop();
      return false;
    };
    for (const r of shown) if (find(r)) break;
    return names.join(' > ') || 'Classification';
  };

  const doSave = (n: TreeNode): void => {
    if (n.kind === 'source') {
      host.sourceTree?.saveSearch(n);
      return;
    }
    const name = savedName(n.key);
    if (n.query) host.saveQuery(n.query, name);
    else {
      const msg = host.saveIds(name, n.ids);
      note.textContent = `${msg} This node has no query, so the set holds its elements.`;
    }
  };

  const paintNote = (): void => {
    const m = host.model();
    if (!m) {
      note.textContent = '';
      empty.style.display = 'none';
      return;
    }
    const withData = allInfos.filter((i) => Object.keys(i.facets).length > 0 || i.discipline).length;
    const rv = allInfos.filter(needsReview).length;
    empty.style.display = withData === 0 ? '' : 'none';
    note.textContent = withData === 0 ? '' : `${withData} of ${allInfos.length} elements classified, ${rv} need review.`;
  };

  /** The header of the Source tree mode: plain lines, problems in the warning colour. */
  const paintSource = (): void => {
    const on = eff() === 'source';
    srcBox.style.display = on ? '' : 'none';
    srcBox.textContent = '';
    if (!on || !host.sourceTree) return;
    const h = host.sourceTree.header();
    if (h.waiting) srcBox.append(el('div', 'ct-src-l', { 'data-role': 'source-waiting' }, h.waiting));
    for (const l of h.lines) srcBox.append(el('div', 'ct-src-l', { 'data-role': 'source-line' }, l));
    for (const p of h.problems) srcBox.append(el('div', 'ct-src-p', { 'data-role': 'source-problem' }, p));
  };

  const rebuildSource = (reset: boolean): void => {
    const rows = host.sourceTree?.rows(filterQ.trim().toLowerCase()) ?? null;
    if (!rows) {
      tree.setRoots([], new Set(), 'Source tree');
      shown = [];
      return;
    }
    shown = rows.roots;
    // a new tree or a filter opens the way to the nodes; a refresh keeps what the person opened
    tree.setRoots(rows.roots, reset || !tree.showsClassification ? rows.expand : undefined, 'Source tree');
  };

  const rebuild = (reset: boolean): void => {
    if (eff() === 'source') {
      rebuildSource(reset);
      return;
    }
    if (st.mode !== 'class') return;
    const m = host.model();
    if (!m) return;
    const src = host.source();
    const q = filterQ.trim().toLowerCase();
    const list = q ? allInfos.filter((i) => matchesElement({ name: i.name, globalId: i.globalId, ifcClass: i.ifcClass } as never, q)) : allInfos;
    const cols = src?.columns?.();
    const order = src?.order?.() ?? {};
    const roots = buildClassTree(list, { levels: st.levels, uniformat: uniformatTable(), columns: cols, order });
    shown = roots;
    // Expand the top level (or everything while filtering) on a new grouping; keep the expansion on a data refresh.
    let expand: Set<string> | undefined;
    if (reset || !tree.showsClassification) {
      expand = topKeys(roots);
      if (q) {
        expand = new Set();
        const walk = (n: TreeNode): void => {
          if (n.children.length === 0) return;
          expand!.add(n.key);
          n.children.forEach(walk);
        };
        roots.forEach(walk);
      }
    }
    tree.setRoots(roots, expand);
    paintNote();
  };

  const collect = (): void => {
    const m = host.model();
    allInfos = m ? collectClassInfos(m, host.source()) : [];
  };

  const setMode = (mode: 'model' | 'class' | 'source'): void => {
    if (mode === 'source' && !host.sourceTree?.available()) return;
    if (eff() === mode) return;
    st.mode = mode;
    if (mode !== 'class') closePop(false);
    writeState(st);
    syncControls();
    if (mode === 'class') {
      collect();
      rebuild(true);
    } else if (mode === 'source') {
      filterQ = '';
      rebuild(true);
    } else {
      tree.setRoots(null);
      shown = [];
    }
    host.modeChanged();
  };

  const setLevels = (levels: string[]): void => {
    const l = levels.filter(Boolean).slice(0, MAX_LEVELS);
    if (l.length === 0) return;
    st.levels = l;
    st.preset = presetFor(l);
    writeState(st);
    syncControls();
    rebuild(true);
  };

  /** A level edit from the popover: apply live, keep focus on row `focusIdx`. */
  function edit(levels: string[], focusIdx?: number): void {
    if (focusIdx !== undefined) rowFocus = focusIdx;
    setLevels(levels);
    if (focusIdx !== undefined) levelBox.querySelector<HTMLElement>(`.ct-lvl[data-i="${rowFocus}"]`)?.focus();
  }

  const focusables = (): HTMLElement[] =>
    Array.from(pop.querySelectorAll<HTMLElement>('button:not(:disabled), [tabindex="0"]')).filter((x) => !x.hidden && x.offsetParent !== null);

  function openPop(): void {
    if (isOpen) return;
    isOpen = true;
    // On a phone the sheet leaves the sidebar (which the right rail overlaps) and sits on the page.
    if (window.matchMedia('(max-width: 600px)').matches) document.body.append(backdrop, pop);
    pop.hidden = false;
    backdrop.hidden = false;
    crumb.setAttribute('aria-expanded', 'true');
    (chips.find((c) => c.tabIndex === 0) ?? chips[0]!).focus();
  }
  function closePop(restore: boolean): void {
    if (!isOpen) return;
    isOpen = false;
    pop.hidden = true;
    backdrop.hidden = true;
    crumb.setAttribute('aria-expanded', 'false');
    if (pop.parentElement === document.body) {
      groupRow.append(pop);
      root.append(backdrop);
    }
    if (restore) crumb.focus();
  }

  crumb.addEventListener('click', () => (isOpen ? closePop(true) : openPop()));
  crumb.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      openPop();
    }
  });
  backdrop.addEventListener('click', () => closePop(true));
  document.addEventListener(
    'pointerdown',
    (e) => {
      if (!isOpen) return;
      const t = e.target as Node;
      if (pop.contains(t) || crumb.contains(t) || (t instanceof Element && t.closest('.xm-menu'))) return;
      closePop(false);
    },
    true,
  );
  pop.addEventListener('keydown', (e) => {
    const t = e.target as HTMLElement;
    if (e.key === 'Escape') {
      if (t.closest('.xm-menu')) return;
      e.preventDefault();
      e.stopPropagation();
      closePop(true);
      return;
    }
    if (e.key === 'Tab') {
      const f = focusables();
      if (f.length === 0) return;
      const i = f.indexOf(t);
      if (e.shiftKey && i <= 0) {
        e.preventDefault();
        f[f.length - 1]!.focus();
      } else if (!e.shiftKey && (i === f.length - 1 || i < 0)) {
        e.preventDefault();
        f[0]!.focus();
      }
      return;
    }
    const chip = t.closest<HTMLButtonElement>('.ct-chip');
    if (chip && ['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Home', 'End'].includes(e.key)) {
      e.preventDefault();
      const i = chips.indexOf(chip);
      const n = chips.length;
      const j = e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : (i + (e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1) + n) % n;
      chips[j]!.focus();
      setLevels(PRESETS[j]!.levels.slice());
      chips[j]!.focus();
      return;
    }
    const row = t.closest<HTMLElement>('.ct-lvl');
    if (row) {
      const i = Number(row.dataset.i);
      if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && e.altKey) {
        e.preventDefault();
        edit(moveLevel(st.levels, i, e.key === 'ArrowUp' ? -1 : 1), Math.max(0, Math.min(st.levels.length - 1, i + (e.key === 'ArrowUp' ? -1 : 1))));
      } else if ((e.key === 'ArrowUp' || e.key === 'ArrowDown') && t === row) {
        e.preventDefault();
        const j = Math.max(0, Math.min(st.levels.length - 1, i + (e.key === 'ArrowUp' ? -1 : 1)));
        rowFocus = j;
        levelBox.querySelectorAll<HTMLElement>('.ct-lvl').forEach((r, k) => (r.tabIndex = k === j ? 0 : -1));
        levelBox.querySelector<HTMLElement>(`.ct-lvl[data-i="${j}"]`)?.focus();
      } else if (e.key === 'Delete' && t === row && st.levels.length > 1) {
        e.preventDefault();
        edit(removeLevel(st.levels, i), Math.min(i, st.levels.length - 2));
      }
    }
  });
  chips.forEach((c, i) => c.addEventListener('click', () => setLevels(PRESETS[i]!.levels.slice())));
  levelBox.addEventListener('click', (e) => {
    const b = (e.target as HTMLElement).closest<HTMLButtonElement>('button[data-act]');
    const row = b?.closest<HTMLElement>('.ct-lvl');
    if (!b || !row || b.disabled) return;
    const i = Number(row.dataset.i);
    const act = b.dataset.act;
    if (act === 'up' || act === 'down') {
      const j = i + (act === 'up' ? -1 : 1);
      edit(moveLevel(st.levels, i, act === 'up' ? -1 : 1), j);
      // keep focus on the same button, or on the row when that button is now disabled
      const nb = levelBox.querySelector<HTMLButtonElement>(`.ct-lvl[data-i="${j}"] button[data-act="${act}"]`);
      (nb && !nb.disabled ? nb : levelBox.querySelector<HTMLElement>(`.ct-lvl[data-i="${j}"]`))?.focus();
    } else if (act === 'remove') edit(removeLevel(st.levels, i), Math.min(i, st.levels.length - 2));
  });
  addBtn.addEventListener('click', () => {
    const items = unusedFields(st.levels).map((f) => ({ label: f.label, act: f.id }));
    if (items.length === 0) return;
    openMenu({
      at: addBtn, items, label: 'Add level', returnFocus: addBtn,
      onPick: (id) => {
        edit(addLevel(st.levels, id), st.levels.length);
        levelBox.querySelector<HTMLElement>(`.ct-lvl[data-i="${st.levels.length - 1}"]`)?.focus();
      },
    });
  });
  emptyLink.addEventListener('click', () => {
    if (host.openClassification) host.openClassification();
    else (window as unknown as { __xrayToolbar?: { open(id: string): void } }).__xrayToolbar?.open('classify');
  });
  
  bModel.addEventListener('click', () => setMode('model'));
  bClass.addEventListener('click', () => setMode('class'));
  bSource.addEventListener('click', () => setMode('source'));
  mapBtn.addEventListener('click', () => mapFile.click());
  mapFile.addEventListener('change', () => {
    const f = mapFile.files?.[0];
    mapFile.value = '';
    if (!f) return;
    void f.text().then((txt) => {
      let json: unknown;
      try {
        json = JSON.parse(txt);
      } catch {
        note.textContent = 'The file is not valid JSON.';
        return;
      }
      const r = parseUniformat(json);
      if (!r.table) {
        note.textContent = `Mapping not used: ${r.errors[0] ?? 'unknown problem'}`;
        return;
      }
      try {
        localStorage.setItem(UF_KEY, txt);
      } catch {
        /* the mapping is used for this page only */
      }
      syncControls();
      rebuild(true);
      note.textContent = `Mapping loaded: ${r.table.title}, ${r.table.rules.length} rules.`;
    });
  });
  mapReset.addEventListener('click', () => {
    try {
      localStorage.removeItem(UF_KEY);
    } catch {
      /* ignore */
    }
    syncControls();
    rebuild(true);
  });

  syncControls();

  return {
    root,
    get active() {
      return eff() !== 'model';
    },
    get mode() {
      return eff();
    },
    get sourceActive() {
      return eff() === 'source';
    },
    saveSearch: (n) => host.sourceTree?.saveSearch(n),
    state: () => ({ ...st, levels: st.levels.slice() }),
    setMode,
    setLevels,
    refresh(o) {
      if (o?.reset) filterQ = '';
      const was = bSource.hidden;
      syncControls();
      if (st.mode === 'source' && was !== bSource.hidden) {
        // the tree came or went under a stored Source tree mode: the sidebar re-routes its filter box and the rows follow
        if (!bSource.hidden) rebuild(true);
        else tree.setRoots(null);
        host.modeChanged();
        return;
      }
      if (eff() === 'source') {
        rebuild(o?.reset === true);
        return;
      }
      if (st.mode !== 'class') return;
      collect();
      rebuild(o?.reset === true);
    },
    setFilter(q) {
      filterQ = q;
      rebuild(true);
    },
    save: doSave,
    roots: () => shown,
  };
}
