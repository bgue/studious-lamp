// A form built from an operator's parameter schema (viewer only). One row per property: a select for an enum, a checkbox for a boolean, a number
// or text input otherwise (a file property is not offered: the picker of the feature that owns the operator does that). Resolves with the values
// or null when cancelled. Used when an operator has no `invoke` of its own and the palette or toolbar asked for the dialog.

import type { AnyOp, OpParams, OpSchema, OpValue } from './types';

function field(name: string, s: OpSchema, initial: OpValue | undefined, required: boolean): { row: HTMLElement; read(): OpValue | undefined } {
  const row = document.createElement('label');
  row.style.cssText = 'display:grid;grid-template-columns:9em 1fr;gap:8px;align-items:center;margin:6px 0;font-size:13px';
  const cap = document.createElement('span');
  cap.textContent = `${name}${required ? ' *' : ''}${s['x-unit'] ? ` (${s['x-unit']})` : ''}`;
  cap.title = s.description ?? '';
  row.append(cap);
  let read: () => OpValue | undefined;
  if (s.enum) {
    const sel = document.createElement('select');
    for (const e of s.enum) { const o = document.createElement('option'); o.value = JSON.stringify(e); o.textContent = String(e); sel.append(o); }
    if (initial !== undefined) sel.value = JSON.stringify(initial);
    row.append(sel);
    read = () => JSON.parse(sel.value) as OpValue;
  } else if (s.type === 'boolean') {
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = initial === true;
    row.append(cb);
    read = () => cb.checked;
  } else {
    const numeric = s.type === 'number' || s.type === 'integer';
    const inp = document.createElement('input');
    inp.type = numeric ? 'number' : 'text';
    if (s.type === 'integer') inp.step = '1';
    if (initial !== undefined && initial !== null && typeof initial !== 'object') inp.value = String(initial);
    inp.placeholder = s.description ?? '';
    row.append(inp);
    read = () => (inp.value === '' ? undefined : numeric ? Number(inp.value) : inp.value);
  }
  return { row, read };
}

/** A required parameter without a default: the palette opens the dialog before it runs the operator. */
export function needsDialog(op: AnyOp): boolean {
  return (op.params.required ?? []).some((k) => op.params.properties?.[k]?.default === undefined);
}

export function askParams(op: AnyOp, initial: OpParams): Promise<OpParams | null> {
  const props = Object.entries(op.params.properties ?? {}).filter(([, s]) => s.format !== 'file');
  if (props.length === 0) return Promise.resolve(initial);
  return new Promise((resolve) => {
    const back = document.createElement('div');
    back.style.cssText = 'position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.45);display:grid;place-items:center';
    const box = document.createElement('form');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-label', op.label);
    box.style.cssText = 'background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid #555;border-radius:8px;padding:16px;min-width:min(420px,92vw);max-width:92vw';
    const h = document.createElement('div');
    h.textContent = op.label.replace(/\.\.\.$/, '');
    h.style.cssText = 'font-weight:600;margin-bottom:6px';
    box.append(h);
    if (op.description) { const d = document.createElement('div'); d.textContent = op.description; d.style.cssText = 'font-size:12px;opacity:.75;margin-bottom:8px'; box.append(d); }
    const required = new Set(op.params.required ?? []);
    const fields = props.map(([k, s]) => ({ k, ...field(k, s, initial[k], required.has(k)) }));
    for (const f of fields) box.append(f.row);
    const bar = document.createElement('div');
    bar.style.cssText = 'display:flex;gap:8px;justify-content:flex-end;margin-top:12px';
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.textContent = 'Cancel';
    const ok = document.createElement('button');
    ok.type = 'submit';
    ok.textContent = 'Run';
    bar.append(cancel, ok);
    box.append(bar);
    back.append(box);
    document.body.append(back);
    const close = (v: OpParams | null): void => { back.remove(); document.removeEventListener('keydown', onKey, true); resolve(v); };
    const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.stopPropagation(); close(null); } };
    document.addEventListener('keydown', onKey, true);
    cancel.addEventListener('click', () => close(null));
    back.addEventListener('pointerdown', (e) => { if (e.target === back) close(null); });
    box.addEventListener('submit', (e) => {
      e.preventDefault();
      const out: OpParams = { ...initial };
      for (const f of fields) { const v = f.read(); if (v === undefined) delete out[f.k]; else out[f.k] = v; }
      close(out);
    });
    (box.querySelector('input,select') as HTMLElement | null)?.focus();
  });
}
