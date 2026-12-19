// Field issues: the "Properties" section of an issue's detail, and the "Set property on N issues" form. DOM only; the editing model is in
// propsModel.ts. Every property set of the issue is a heading with rows key | value (typed), a private toggle and a delete button;
// "+ Property" adds a row to a set, "+ Property set" adds a set (blank or from a template). The Issues panel redraws on every change, so
// the open forms and their drafts live in this closure, and a value is committed on `change`.

import type { BcfTopic } from '../bcf/model';
import { el } from '../ui/dom';
import { editProp, addProp, deleteSet, fromTemplate, parseTyped, PROP_TYPES, renameSet, setViews, withPrivate } from './propsModel';
import type { PropRow, PropType } from './propsModel';
import type { FieldTemplate, FieldTopic, FieldValue, IssueField } from './fieldTypes';
import { linkAnchor, linksSection } from './linkDom';

export interface PropsDeps {
  templates(): FieldTemplate[];
  setTemplates(t: FieldTemplate[]): void;
  /** Change the field block of these issues: `fn` gets the current block and returns the new one. Returns how many changed. */
  update(topics: readonly BcfTopic[], fn: (f: IssueField | undefined, t: BcfTopic) => IssueField | undefined, names: string[]): number;
  say(text: string): void;
  rerender(): void;
  /** Values that issues have for `Set.Prop`, most frequent first (offered as suggestions). */
  values(column: string): string[];
  /** Property keys that issues have for a set. */
  keys(set: string): string[];
  /** The issues (for issue links) and a way to select and frame one. Absent: issue links are shown as text. */
  topics?(): readonly FieldTopic[];
  openIssue?(guid: string): void;
}

interface AddDraft { key: string; type: PropType; value: string; private: boolean }
const blank = (): AddDraft => ({ key: '', type: 'text', value: '', private: false });
const slug = (s: string): string => s.replace(/[^A-Za-z0-9_-]+/g, '_');

export interface PropsUi {
  /** The Properties section of one issue. */
  section(t: FieldTopic): HTMLElement;
  /** "Set property on N issues" for the issues picked in the list. */
  many(topics: readonly FieldTopic[]): HTMLElement;
}

export function createPropsUi(deps: PropsDeps): PropsUi {
  /** Sets named by the user that hold no value yet (an empty set is not stored), per issue. */
  const pending = new Map<string, string[]>();
  /** Open "+ Property" form: guid -> set name. */
  const adding = new Map<string, string>();
  const addDraft = new Map<string, AddDraft>();
  /** Open "+ Property set" form per issue. */
  const newSet = new Map<string, { name: string; template: string }>();
  /** Set being renamed: guid -> { from, to }. */
  const renaming = new Map<string, { from: string; to: string }>();
  const manyDraft: { set: string; key: string; type: PropType; value: string; private: boolean } = { set: '', key: '', type: 'text', value: '', private: false };

  const btn = (label: string, run: () => void, o: { act?: string; title?: string; primary?: boolean; aria?: string } = {}): HTMLButtonElement => {
    const b = el('button', `fi-btn${o.primary ? ' primary' : ''}`, { type: 'button' }, label);
    if (o.act) b.setAttribute('data-act', o.act);
    if (o.title) b.title = o.title;
    if (o.aria) b.setAttribute('aria-label', o.aria);
    b.addEventListener('click', run);
    return b;
  };
  const stop = (e: Event): void => e.stopPropagation();
  const labelled = (name: string, control: HTMLElement, cls = ''): HTMLLabelElement => {
    const l = el('label', `fi-lbl ${cls}`.trim());
    l.append(el('span', undefined, undefined, name), control);
    return l;
  };
  const textIn = (key: string, value: string, on: (v: string) => void, attrs: Record<string, string> = {}): HTMLInputElement => {
    const i = el('input', 'is-in', { type: 'text', 'data-keep': `fi-${key}`, 'data-field': `fi-${key}`, ...attrs });
    i.value = value;
    i.addEventListener('keydown', stop);
    i.addEventListener('input', () => on(i.value));
    return i;
  };
  const typeSelect = (key: string, value: PropType, on: (v: PropType) => void): HTMLSelectElement => {
    const s = el('select', 'is-in', { 'data-field': `fi-${key}`, 'aria-label': 'Type of the value' });
    for (const t of PROP_TYPES) s.appendChild(el('option', undefined, { value: t }, t));
    s.value = value;
    s.addEventListener('change', () => on(s.value as PropType));
    return s;
  };
  const datalist = (id: string, values: readonly string[]): HTMLDataListElement => {
    const dl = el('datalist', undefined, { id });
    for (const v of values) dl.appendChild(el('option', undefined, { value: v }));
    return dl;
  };
  /** A value input of the given type; `on` gets the raw text (booleans: "true" or "false"). */
  const valueIn = (key: string, type: PropType, raw: string, on: (raw: string) => void, o: { list?: string; label: string; commit?: 'change' | 'input' } = { label: 'Value' }): HTMLInputElement => {
    if (type === 'boolean') {
      const c = el('input', undefined, { type: 'checkbox', 'data-field': `fi-${key}`, 'aria-label': o.label });
      c.checked = raw.trim().toLowerCase() === 'true';
      c.addEventListener('change', () => on(c.checked ? 'true' : 'false'));
      return c;
    }
    const i = el('input', 'is-in', { type: type === 'number' ? 'number' : type === 'date' ? 'date' : 'text', 'data-keep': `fi-${key}`, 'data-field': `fi-${key}`, 'aria-label': o.label, ...(type === 'number' ? { step: 'any' } : {}), ...(o.list ? { list: o.list } : {}) });
    i.value = raw;
    i.addEventListener('keydown', stop);
    i.addEventListener(o.commit ?? 'change', () => on(i.value));
    return i;
  };

  // ---------------------------------------------------------------- one issue

  const pendingOf = (guid: string): string[] => pending.get(guid) ?? [];
  const addPending = (guid: string, set: string): void => {
    const p = pendingOf(guid);
    if (!p.includes(set)) pending.set(guid, [...p, set]);
  };

  function rowEl(t: FieldTopic, set: string, row: PropRow): HTMLElement {
    const key = `${set}.${row.key}`;
    const r = el('div', `fi-prow${row.private ? ' priv' : ''}`, { 'data-prop': key });
    r.appendChild(el('span', 'fi-pkey', { title: row.key }, row.key));
    const listId = `fi-pl-${slug(t.guid)}-${slug(key)}`;
    const cell = el('span', 'fi-pval');
    const commit = (raw: string): void => {
      const v = parseTyped(row.type, raw);
      if (v === undefined) {
        deps.say(`"${raw}" is not ${row.type === 'number' ? 'a number' : row.type === 'date' ? 'a date (YYYY-MM-DD)' : 'true or false'}.`);
        deps.rerender();
        return;
      }
      deps.update([t], (f) => {
        const res = editProp(f, set, row.key, v);
        return res.ok ? res.field : f;
      }, [key]);
    };
    const opts = row.def?.kind === 'choice' ? new Set<string>([...(row.def.options ?? []), ...deps.values(key)]) : null;
    const input = valueIn(`prop-${key}`, row.type, row.value === undefined ? (row.def?.default === undefined ? '' : String(row.def.default)) : String(row.value), commit, { label: `${row.key} of ${set}`, ...(opts?.size ? { list: listId } : {}) });
    cell.appendChild(input);
    if (row.meta?.unit && row.type === 'number') cell.appendChild(el('span', 'fi-unit', { 'data-unit': row.meta.unit }, ` ${row.meta.unit}`));
    if (row.meta?.type === 'url' && typeof row.value === 'string') {
      const a = linkAnchor({ url: row.value, kind: 'other', origin: 'import' }, 'open');
      if (a) { cell.appendChild(document.createTextNode(' ')); cell.appendChild(a); }
    }
    if (opts?.size) cell.appendChild(datalist(listId, [...opts]));
    r.appendChild(cell);
    const pv = el('input', undefined, { type: 'checkbox', 'data-field': `fi-private-${key}`, 'aria-label': `${row.key} is private`, title: 'Private: never in the console, the ledger, a label or an export' });
    pv.checked = row.private;
    pv.addEventListener('change', () => deps.setTemplates(withPrivate(deps.templates(), set, row.key, row.type, pv.checked)));
    const pl = el('label', 'fi-ppriv', { title: 'Private: never in the console, the ledger, a label or an export' });
    pl.append(pv, el('span', undefined, undefined, 'private'));
    r.appendChild(pl);
    const del = btn('×', () => deps.update([t], (f) => {
      const res = editProp(f, set, row.key, null);
      return res.ok ? res.field : f;
    }, [key]), { act: 'prop-delete', title: 'Remove this property from the issue', aria: `Remove ${row.key}` });
    del.disabled = row.value === undefined;
    r.appendChild(del);
    return r;
  }

  function addForm(t: FieldTopic, set: string): HTMLElement {
    const d = addDraft.get(t.guid) ?? blank();
    addDraft.set(t.guid, d);
    const f = el('div', 'fi-form', { 'data-form': 'add-prop' });
    f.appendChild(el('h4', undefined, undefined, `Add a property to ${set}`));
    const kl = `fi-kl-${slug(t.guid)}`;
    const grid = el('div', 'fi-grid');
    const key = textIn('add-key', d.key, (v) => { d.key = v; }, { placeholder: 'Key', 'aria-label': 'Property key', list: kl });
    grid.append(
      labelled('Key', key),
      labelled('Type', typeSelect('add-type', d.type, (v) => { d.type = v; d.value = ''; deps.rerender(); })),
      labelled('Value', valueIn('add-value', d.type, d.value, (v) => { d.value = v; }, { label: 'Value', commit: 'input' })),
    );
    f.append(grid, datalist(kl, deps.keys(set)));
    const pv = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-add-private' });
    pv.checked = d.private;
    pv.addEventListener('change', () => { d.private = pv.checked; });
    f.appendChild(labelled('Private (never in the console, the ledger, a label or an export)', pv, 'chk'));
    const go = btn('Add', () => {
      const res = addProp(t.field, set, d.key, d.type, d.type === 'boolean' && d.value === '' ? 'false' : d.value);
      if (!res.ok) {
        deps.say(res.problem);
        return;
      }
      const k = d.key.trim();
      deps.update([t], (cur) => {
        const r2 = addProp(cur, set, k, d.type, d.type === 'boolean' && d.value === '' ? 'false' : d.value);
        return r2.ok ? r2.field : cur;
      }, [`${set}.${k}`]);
      if (d.private) deps.setTemplates(withPrivate(deps.templates(), set, k, d.type, true));
      adding.delete(t.guid);
      addDraft.delete(t.guid);
      deps.rerender();
    }, { act: 'prop-add-go', primary: true });
    f.appendChild(el('div', 'fi-row')).append(go, btn('Cancel', () => { adding.delete(t.guid); addDraft.delete(t.guid); deps.rerender(); }, { act: 'prop-add-cancel' }));
    return f;
  }

  function setEl(t: FieldTopic, set: string, rows: PropRow[], template: boolean): HTMLElement {
    const box = el('div', 'fi-pset', { 'data-pset': set });
    const head = el('div', 'fi-phead');
    const ren = renaming.get(t.guid);
    if (ren && ren.from === set) {
      const nm = textIn('rename-set', ren.to, (v) => { ren.to = v; }, { 'aria-label': 'New name of the set' });
      head.append(nm, btn('Rename', () => {
        const res = renameSet(t.field, deps.templates(), set, ren.to);
        if (!res.ok) {
          deps.say(res.problem);
          return;
        }
        const to = ren.to.trim();
        renaming.delete(t.guid);
        if (pendingOf(t.guid).includes(set)) pending.set(t.guid, pendingOf(t.guid).map((p) => (p === set ? to : p)));
        if (JSON.stringify(res.templates) !== JSON.stringify(deps.templates())) deps.setTemplates(res.templates);
        const n = deps.update([t], () => res.field, [`${set} to ${to}`]);
        if (!n) deps.rerender();
      }, { act: 'set-rename-go', primary: true }), btn('Cancel', () => { renaming.delete(t.guid); deps.rerender(); }, { act: 'set-rename-cancel' }));
    } else {
      head.appendChild(el('strong', 'fi-pname', { title: template ? `${set} (a template)` : set }, set));
      head.append(btn('Rename', () => { renaming.set(t.guid, { from: set, to: set }); deps.rerender(); }, { act: 'set-rename', title: 'Rename this set on this issue' }));
      const del = btn('Delete set', () => undefined, { act: 'set-delete', title: 'Remove the whole set from this issue' });
      del.addEventListener('click', () => {
        if (del.dataset['arm'] === '1') {
          pending.set(t.guid, pendingOf(t.guid).filter((p) => p !== set));
          if (!deps.update([t], (f) => deleteSet(f, set), [set])) deps.rerender();
        } else {
          del.dataset['arm'] = '1';
          del.textContent = 'Click again to delete';
          setTimeout(() => { del.dataset['arm'] = ''; del.textContent = 'Delete set'; }, 2500);
        }
      });
      head.appendChild(del);
    }
    box.appendChild(head);
    const body = el('div', 'fi-prows');
    for (const r of rows) body.appendChild(rowEl(t, set, r));
    if (!rows.length) body.appendChild(el('div', 'fi-count', undefined, 'No properties yet.'));
    box.appendChild(body);
    if (adding.get(t.guid) === set) box.appendChild(addForm(t, set));
    else box.appendChild(el('div', 'fi-row')).appendChild(btn('+ Property', () => { adding.set(t.guid, set); deps.rerender(); }, { act: 'prop-add', title: `Add a key and value to ${set}` }));
    return box;
  }

  function newSetForm(t: FieldTopic): HTMLElement {
    const d = newSet.get(t.guid)!;
    const f = el('div', 'fi-form', { 'data-form': 'add-set' });
    f.appendChild(el('h4', undefined, undefined, 'Add a property set'));
    const tpls = deps.templates();
    const sel = el('select', 'is-in', { 'data-field': 'fi-set-template', 'aria-label': 'Template' });
    sel.appendChild(el('option', undefined, { value: '' }, 'Blank set'));
    for (const tp of tpls) sel.appendChild(el('option', undefined, { value: tp.name }, `Template ${tp.name}`));
    sel.value = d.template;
    sel.addEventListener('change', () => { d.template = sel.value; if (sel.value) d.name = sel.value; deps.rerender(); });
    const grid = el('div', 'fi-grid');
    grid.append(labelled('From', sel), labelled('Name', textIn('set-name-new', d.name, (v) => { d.name = v; }, { placeholder: 'Set name', 'aria-label': 'Set name' })));
    f.appendChild(grid);
    const go = btn('Add set', () => {
      const name = d.name.trim();
      const tpl = tpls.find((x) => x.name === d.template);
      const probe = renameSet(undefined, tpls, name, name);
      if (!probe.ok) {
        deps.say(probe.problem);
        return;
      }
      if (setViews(t.field, tpls, pendingOf(t.guid), false).some((s) => s.name === name)) {
        deps.say(`This issue already has a set ${name}.`);
        return;
      }
      addPending(t.guid, name);
      if (tpl) deps.update([t], (cur) => fromTemplate(cur, tpl), [name]);
      else adding.set(t.guid, name);
      newSet.delete(t.guid);
      deps.rerender();
    }, { act: 'set-add-go', primary: true });
    f.appendChild(el('div', 'fi-row')).append(go, btn('Cancel', () => { newSet.delete(t.guid); deps.rerender(); }, { act: 'set-add-cancel' }));
    return f;
  }

  function section(t: FieldTopic): HTMLElement {
    const root = el('div', 'fi-props', { 'data-props': t.guid });
    root.appendChild(el('div', 'is-h', undefined, 'Properties'));
    const views = setViews(t.field, deps.templates(), pendingOf(t.guid));
    for (const v of views) root.appendChild(setEl(t, v.name, v.rows, v.template));
    const links = linksSection(t, { topics: () => deps.topics?.() ?? [], openIssue: (g) => deps.openIssue?.(g) });
    if (links) root.appendChild(links);
    if (newSet.has(t.guid)) root.appendChild(newSetForm(t));
    else root.appendChild(el('div', 'fi-row')).appendChild(btn('+ Property set', () => { newSet.set(t.guid, { name: '', template: '' }); deps.rerender(); }, { act: 'set-add', title: 'Add a property set: blank, or from a template' }));
    return root;
  }

  // ---------------------------------------------------------------- many issues

  function many(topics: readonly FieldTopic[]): HTMLElement {
    const d = manyDraft;
    if (!d.set) d.set = deps.templates()[0]?.name ?? 'Field';
    const n = topics.length;
    const f = el('div', 'fi-form', { 'data-form': 'set-many' });
    f.appendChild(el('h4', undefined, undefined, `Set property on ${n} issue${n === 1 ? '' : 's'}`));
    const sets = [...new Set([...deps.templates().map((x) => x.name), ...topics.flatMap((x) => Object.keys(x.field?.psets ?? {}))])];
    const grid = el('div', 'fi-grid');
    grid.append(
      labelled('Set', textIn('many-set', d.set, (v) => { d.set = v; }, { list: 'fi-many-sets', 'aria-label': 'Set name' })),
      labelled('Key', textIn('many-key', d.key, (v) => { d.key = v; }, { list: 'fi-many-keys', placeholder: 'Key', 'aria-label': 'Property key' })),
      labelled('Type', typeSelect('many-type', d.type, (v) => { d.type = v; d.value = ''; deps.rerender(); })),
      labelled('Value', valueIn('many-value', d.type, d.value, (v) => { d.value = v; }, { label: 'Value', commit: 'input' })),
    );
    f.append(grid, datalist('fi-many-sets', sets), datalist('fi-many-keys', deps.keys(d.set)));
    const pv = el('input', undefined, { type: 'checkbox', 'data-field': 'fi-many-private' });
    pv.checked = d.private;
    pv.addEventListener('change', () => { d.private = pv.checked; });
    f.appendChild(labelled('Private', pv, 'chk'));
    const apply = (remove: boolean): void => {
      const set = d.set.trim();
      const key = d.key.trim();
      const v = remove ? null : parseTyped(d.type, d.type === 'boolean' && d.value === '' ? 'false' : d.value);
      if (v === undefined) {
        deps.say(`"${d.value}" is not ${d.type === 'number' ? 'a number' : d.type === 'date' ? 'a date (YYYY-MM-DD)' : 'true or false'}.`);
        return;
      }
      if (v === null && !remove) {
        deps.say('Give the property a value.');
        return;
      }
      const probe = editProp(undefined, set, key, v === null ? 'x' : v);
      if (!probe.ok) {
        deps.say(probe.problem);
        return;
      }
      const changed = deps.update(topics, (cur) => {
        const res = editProp(cur, set, key, v as FieldValue | null);
        return res.ok ? res.field : cur;
      }, [`${set}.${key}`]);
      if (d.private && !remove) deps.setTemplates(withPrivate(deps.templates(), set, key, d.type, true));
      deps.say(`${remove ? 'Removed' : 'Set'} ${set}.${key} on ${changed} issue${changed === 1 ? '' : 's'}.`);
    };
    f.appendChild(el('div', 'fi-row')).append(btn(`Set on ${n}`, () => apply(false), { act: 'many-set', primary: true }), btn(`Remove from ${n}`, () => apply(true), { act: 'many-remove', title: 'Remove this property from the picked issues' }));
    return f;
  }

  return { section, many };
}
