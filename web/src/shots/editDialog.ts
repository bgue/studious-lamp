// The "Edit shot" and "Take still" dialogs of the Views panel. Both are built from the shot registry (src/shots/registry.ts): one row per field,
// the control chosen by the field kind, the check and the text of the error those of `setShotField`. Camera angles (azimuth, elevation, roll,
// distance, lens) preview live: every change moves the camera to the edited shot, and Cancel puts it back.

import type { SavedView } from '../views/model';
import { VIEW_GROUP, describeShot, setShotField, shotRegistry } from './registry';
import type { ShotContext, ShotFieldInfo } from './registry';

export interface ShotDialogHost {
  /** Move the live camera to the camera of the shot (a jump). */
  preview(shot: SavedView): void;
  /** The edited shot: store it. */
  save(shot: SavedView): void;
  /** Make a still of the shot as edited (no store). Resolves with a one-line result text. */
  still(shot: SavedView): Promise<string>;
  ctx?: ShotContext;
}

export type ShotDialogMode = 'edit' | 'still';

const EXTRA = new Set(['fourdDate', 'tags', 'notes']);
const GROUPS: Record<ShotDialogMode, string[]> = { edit: ['Name', 'Camera', 'Caption', 'Content', 'Output'], still: ['Caption', 'Output'] };

const ANGLE_ORDER = ['camera.azimuth', 'camera.elevation', 'camera.roll', 'camera.distance', 'camera.lens'];
/** Sort key: the group first, the angles in the order a person turns them, the rest as the registry lists them. */
function rank(path: string): number {
  const d = shotRegistry.get(path)!;
  const i = ANGLE_ORDER.indexOf(path);
  return GROUPS.edit.indexOf(d.group) * 1000 + (i >= 0 ? i : 100);
}

/** The fields a form shows: the angles, not the raw pose; the caption, the output and the few content fields (not the selection and the hides). */
export function formFields(mode: ShotDialogMode): string[] {
  return shotRegistry
    .list()
    .filter((d) => GROUPS[mode].includes(d.group) && (d.group !== 'Camera' || d.virtual) && (d.group !== 'Content' || EXTRA.has(d.path)))
    .map((d) => d.path)
    .sort((a, b) => rank(a) - rank(b));
}

/** The paths of the view settings a shot can carry, in the order of the registry. */
/** The view settings the form lists when it opens: those the shot sets to a value other than the default. */
export const changedViewFields = (shot: SavedView, ctx: ShotContext = {}): string[] => describeShot(shot, ctx).filter((i) => i.group === VIEW_GROUP && i.changed).map((i) => i.path);

export const viewFieldPaths = (_shot?: SavedView): string[] => shotRegistry.list().filter((d) => d.group === VIEW_GROUP).map((d) => d.path);

const text = (v: unknown): string => (Array.isArray(v) ? v.join(', ') : v === null || v === undefined ? '' : String(v));

export function openShotDialog(initial: SavedView, mode: ShotDialogMode, host: ShotDialogHost): { close(): void } {
  let shot = initial;
  const ctx = host.ctx ?? {};
  const back = document.createElement('div');
  back.className = 'shot-dialog-back';
  back.style.cssText = 'position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.45);display:grid;place-items:center';
  const box = document.createElement('form');
  box.className = 'shot-dialog';
  box.dataset['mode'] = mode;
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-label', mode === 'edit' ? `Edit shot ${initial.name}` : `Take still of ${initial.name}`);
  box.style.cssText = 'background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid #555;border-radius:8px;padding:16px;width:min(440px,92vw);max-height:90vh;overflow:auto';
  const title = document.createElement('div');
  title.textContent = mode === 'edit' ? 'Edit shot' : 'Take still';
  title.style.cssText = 'font-weight:600;margin-bottom:6px';
  box.append(title);

  const infoOf = (path: string): ShotFieldInfo => describeShot(shot, ctx).find((i) => i.path === path)!;
  const inputs = new Map<string, { set(v: unknown): void; read(): unknown; err: HTMLElement }>();
  let group = '';
  const status = document.createElement('div');
  status.setAttribute('role', 'status');
  status.className = 'shot-dialog-status';
  status.style.cssText = 'font-size:12px;min-height:1.4em;margin-top:8px;opacity:.85';

  const apply = (path: string): void => {
    const f = inputs.get(path)!;
    const def = shotRegistry.get(path)!;
    let value: unknown = f.read();
    if (def.optional && (value === '' || (Array.isArray(value) && value.length === 0))) value = null;
    const r = setShotField(shot, path, value, ctx);
    f.err.textContent = r.error ?? '';
    if (r.error) return;
    shot = r.shot;
    if (def.group === 'Camera') {
      host.preview(shot);
      // The other angles may have moved (setting the lens changes nothing else, a roll keeps the rest): show what the shot holds now.
      for (const [p, other] of inputs) if (p !== path && shotRegistry.get(p)?.group === 'Camera') other.set(infoOf(p).value);
    }
  };

  /** One row of the form: label, the control chosen by the field kind, the error line. `host` takes the row; `removable` adds a button that takes the setting out of the shot. */
  const addRow = (path: string, host: HTMLElement, removable = false): void => {
    const def = shotRegistry.get(path)!;
    const info = infoOf(path);
    const row = document.createElement('label');
    row.style.cssText = 'display:grid;grid-template-columns:10em 1fr;gap:8px;align-items:center;margin:4px 0;font-size:13px';
    row.dataset['row'] = path;
    const cap = document.createElement('span');
    cap.textContent = `${def.label}${def.unit ? ` (${def.unit})` : ''}`;
    cap.title = info.help;
    row.append(cap);
    const right = document.createElement('span');
    const err = document.createElement('span');
    err.style.cssText = 'display:block;color:#ff8a80;font-size:11px;min-height:0';
    let control: HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
    let read: () => unknown;
    let set: (v: unknown) => void;
    if (def.kind === 'boolean') {
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      control = cb;
      read = () => cb.checked;
      set = (v) => { cb.checked = v === true; };
    } else if (def.kind === 'enum') {
      const sel = document.createElement('select');
      for (const v of def.values ?? []) {
        const o = document.createElement('option');
        o.value = v;
        o.textContent = v;
        sel.append(o);
      }
      control = sel;
      read = () => sel.value;
      set = (v) => { sel.value = text(v); };
    } else if (path === 'notes') {
      const ta = document.createElement('textarea');
      ta.rows = 3;
      control = ta;
      read = () => ta.value;
      set = (v) => { ta.value = text(v); };
    } else {
      const inp = document.createElement('input');
      const numeric = def.kind === 'number' || def.kind === 'integer' || def.kind === 'angle';
      inp.type = def.kind === 'colour' ? 'text' : numeric ? 'number' : 'text';
      if (numeric) inp.step = def.kind === 'integer' ? '1' : 'any';
      if (def.kind === 'colour') inp.placeholder = '#rrggbb';
      if (path === 'fourdDate') inp.placeholder = 'YYYY-MM-DD';
      if (path === 'tags') inp.placeholder = 'a, b, c';
      control = inp;
      read = () => inp.value;
      set = (v) => { if (document.activeElement !== inp) inp.value = text(typeof v === 'number' ? Math.round(v * 1000) / 1000 : v); };
    }
    control.name = path;
    control.dataset['path'] = path;
    control.style.cssText = control.type === 'checkbox' ? '' : 'width:100%;box-sizing:border-box';
    control.addEventListener(def.kind === 'boolean' || def.kind === 'enum' ? 'change' : 'input', () => apply(path));
    set(info.value);
    right.append(control, err);
    if (removable) {
      const rm = document.createElement('button');
      rm.type = 'button';
      rm.textContent = 'Remove';
      rm.title = 'Take this setting out of the shot';
      rm.dataset['act'] = 'remove-view-setting';
      rm.addEventListener('click', () => {
        const r = setShotField(shot, path, null, ctx);
        if (r.error) { err.textContent = r.error; return; }
        shot = r.shot;
        inputs.delete(path);
        row.remove();
        refreshAdd();
      });
      right.append(rm);
    }
    row.append(right);
    host.append(row);
    inputs.set(path, { set, read, err });
  };

  for (const path of formFields(mode)) {
    const def = shotRegistry.get(path)!;
    if (def.group !== group) {
      group = def.group;
      const h = document.createElement('div');
      h.textContent = group;
      h.style.cssText = 'font-size:11px;text-transform:uppercase;letter-spacing:.06em;opacity:.6;margin:12px 0 2px';
      box.append(h);
    }
    addRow(path, box);
  }

  // The view settings of the shot (its params snapshot): folded, only the values that differ from the defaults, and "Add setting...".
  let refreshAdd: () => void = () => undefined;
  if (mode === 'edit') {
    const details = document.createElement('details');
    details.className = 'shot-view-settings';
    details.style.cssText = 'margin:12px 0 2px';
    const sum = document.createElement('summary');
    sum.style.cssText = 'font-size:11px;text-transform:uppercase;letter-spacing:.06em;opacity:.8;cursor:pointer';
    const body = document.createElement('div');
    details.append(sum, body);
    const shown = (): string[] => viewFieldPaths(shot).filter((p) => inputs.has(p));
    const label = (): void => { const n = shown().length; sum.textContent = `${VIEW_GROUP} (${n === 0 ? 'none differ from the defaults' : n})`; };
    for (const p of changedViewFields(shot, ctx)) addRow(p, body, true);
    const add = document.createElement('select');
    add.dataset['act'] = 'add-view-setting';
    add.setAttribute('aria-label', 'Add setting');
    add.style.cssText = 'width:100%;box-sizing:border-box;margin-top:6px';
    refreshAdd = (): void => {
      add.textContent = '';
      const first = document.createElement('option');
      first.value = '';
      first.textContent = 'Add setting...';
      add.append(first);
      for (const p of viewFieldPaths(shot)) {
        if (inputs.has(p)) continue;
        const o = document.createElement('option');
        o.value = p;
        o.textContent = `${p} - ${shotRegistry.get(p)!.label}`;
        add.append(o);
      }
      label();
    };
    add.addEventListener('change', () => {
      const p = add.value;
      if (!p) return;
      // The setting joins the shot with its current value (the default), so it is saved and can be changed.
      const r = setShotField(shot, p, infoOf(p).value, ctx);
      if (!r.error) shot = r.shot;
      addRow(p, body, true);
      refreshAdd();
    });
    refreshAdd();
    body.after(add);
    box.append(details);
  }
  box.append(status);

  const bar = document.createElement('div');
  bar.style.cssText = 'display:flex;gap:8px;justify-content:flex-end;margin-top:12px;flex-wrap:wrap';
  const cancel = document.createElement('button');
  cancel.type = 'button';
  cancel.textContent = mode === 'edit' ? 'Cancel' : 'Close';
  const still = document.createElement('button');
  still.type = 'button';
  still.textContent = 'Take still';
  still.dataset['act'] = 'still';
  const ok = document.createElement('button');
  ok.type = 'submit';
  ok.textContent = mode === 'edit' ? 'Save' : 'Close';
  bar.append(cancel);
  if (mode === 'edit') bar.append(still);
  bar.append(mode === 'edit' ? ok : still);
  box.append(bar);
  back.append(box);
  document.body.append(back);

  let open = true;
  const close = (revert: boolean): void => {
    if (!open) return;
    open = false;
    if (revert && mode === 'edit') host.preview(initial);
    back.remove();
    document.removeEventListener('keydown', onKey, true);
  };
  const onKey = (e: KeyboardEvent): void => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      close(true);
    }
  };
  document.addEventListener('keydown', onKey, true);
  cancel.addEventListener('click', () => close(true));
  back.addEventListener('pointerdown', (e) => { if (e.target === back) close(true); });
  still.addEventListener('click', () => {
    still.disabled = true;
    status.textContent = 'Taking the still...';
    host.still(shot).then((m) => { status.textContent = m; }, (e: unknown) => { status.textContent = e instanceof Error ? e.message : String(e); }).finally(() => { still.disabled = false; });
  });
  box.addEventListener('submit', (e) => {
    e.preventDefault();
    if (mode === 'edit') {
      host.save(shot);
      close(false);
    } else close(false);
  });
  (box.querySelector('input,select,textarea') as HTMLElement | null)?.focus();
  return { close: () => close(true) };
}
