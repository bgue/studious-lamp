// Settings -> Configuration: file reading (picker, folder, drop) and the two dialogs (the load report and "Save configuration").
// The logic is in src/config/session.ts; this file only builds DOM.

import type { ConfigFormat } from '../config/io';
import type { ConfigSession, LoadReport, PickedFile } from '../config/session';
import { downloadText } from '../tools/csv';
import { el } from './dom';

const MAX_FILE = 5_000_000;
const WANTED = /\.(json|ya?ml)$/i;

/** Text files of a picker or a folder pick, with their relative path. Files that are not JSON or YAML are left out. */
export async function readPicked(files: ArrayLike<File>): Promise<PickedFile[]> {
  const out: PickedFile[] = [];
  for (const f of Array.from(files)) {
    if (!WANTED.test(f.name) || f.size > MAX_FILE) continue;
    out.push({ name: (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name, text: await f.text() });
  }
  return out;
}

interface Entry { isFile: boolean; isDirectory: boolean; name: string; file?(cb: (f: File) => void, err?: (e: unknown) => void): void; createReader?(): { readEntries(cb: (e: Entry[]) => void, err?: (e: unknown) => void): void } }

async function walk(e: Entry, prefix: string, out: PickedFile[]): Promise<void> {
  if (e.isFile && e.file) {
    const f = await new Promise<File>((res, rej) => e.file!(res, rej));
    if (WANTED.test(f.name) && f.size <= MAX_FILE) out.push({ name: prefix + f.name, text: await f.text() });
  } else if (e.isDirectory && e.createReader) {
    const r = e.createReader();
    for (;;) {
      const batch = await new Promise<Entry[]>((res, rej) => r.readEntries(res, rej));
      if (!batch.length) break;
      for (const c of batch) await walk(c, `${prefix}${e.name}/`, out);
    }
  }
}

/** The files of a drop; a dropped folder is read with its sub folders. */
export async function readDrop(dt: DataTransfer): Promise<PickedFile[]> {
  const out: PickedFile[] = [];
  const entries = Array.from(dt.items ?? []).map((i) => (i as DataTransferItem & { webkitGetAsEntry?: () => Entry | null }).webkitGetAsEntry?.() ?? null);
  if (entries.length && entries.every((e) => e)) {
    for (const e of entries) await walk(e!, '', out);
    if (out.length) return out;
  }
  return readPicked(dt.files);
}

// ---------------------------------------------------------------- dialogs

const CSS = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:90;max-width:min(640px,calc(100vw - 32px));max-height:calc(100vh - 48px);overflow:auto;'
  + 'padding:14px 16px;background:#1a202b;color:#dfe6ee;border:1px solid #344055;border-radius:8px;box-shadow:0 10px 32px rgba(0,0,0,.5);font:13px/1.45 system-ui,sans-serif';

function dialog(title: string, role: string): { box: HTMLElement; close(): void } {
  document.querySelectorAll(`[data-role="${role}"]`).forEach((n) => n.remove());
  const box = el('div', 'xray-config-dialog', { role: 'dialog', 'aria-label': title, 'data-role': role });
  box.style.cssText = CSS;
  const h = el('div', undefined, undefined, title);
  h.style.cssText = 'font-weight:600;margin-bottom:8px';
  box.append(h);
  const onKey = (ev: KeyboardEvent): void => { if (ev.key === 'Escape') { ev.preventDefault(); close(); } };
  const close = (): void => { document.removeEventListener('keydown', onKey, true); box.remove(); };
  document.addEventListener('keydown', onKey, true);
  document.body.appendChild(box);
  return { box, close };
}

const button = (label: string, act: string, f: () => void): HTMLButtonElement => {
  const b = el('button', 'btn', { type: 'button', 'data-act': act }, label);
  b.style.marginRight = '8px';
  b.addEventListener('click', f);
  return b;
};

const para = (text: string, role?: string): HTMLElement => {
  const p = el('p', undefined, role ? { 'data-role': role } : undefined, text);
  p.style.margin = '4px 0';
  return p;
};

/** What a load did: the sections applied, the ones skipped, and the issues with their paths. */
export function showLoadReport(r: LoadReport): void {
  const d = dialog(r.ok ? 'Configuration loaded' : 'Configuration not loaded', 'config-report');
  if (r.message) d.box.append(para(r.message, 'config-message'));
  if (r.file) d.box.append(para(`${r.name || r.file}${r.version !== null ? `, version ${r.version}` : ''}${r.hash ? `, hash ${r.hash.slice(0, 8)}` : ''}`, 'config-title'));
  if (r.ok) d.box.append(para(r.applied.length ? `Applied: ${r.applied.join(', ')}.` : 'No section was applied.', 'config-applied'));
  for (const s of r.skipped) d.box.append(para(`Skipped ${s.section}: ${s.reason}.`, 'config-skipped'));
  for (const i of r.issues.slice(0, 40)) d.box.append(para(`${i.severity === 'error' ? 'Error' : 'Warning'} at ${i.path}: ${i.message}`, 'config-issue'));
  if (r.issues.length > 40) d.box.append(para(`${r.issues.length - 40} more issues not shown.`));
  const row = el('div');
  row.style.marginTop = '8px';
  row.append(button('Close', 'config-report-close', () => d.close()));
  d.box.append(row);
}

/** "Save configuration": the sections, the format and "as one file". Resolves when the dialog is closed. */
export function showSaveDialog(session: ConfigSession): void {
  const d = dialog('Save configuration', 'config-save');
  const names = session.sectionNames();
  const checks = new Map<string, HTMLInputElement>();
  const row = (label: string, input: HTMLInputElement): HTMLElement => {
    const l = el('label');
    l.style.cssText = 'display:block;margin:2px 0';
    l.append(input, el('span', undefined, undefined, ` ${label}`));
    return l;
  };
  d.box.append(para('Sections to save. API keys, tokens and reviewer names are never written.'));
  for (const n of names) {
    const c = el('input', undefined, { type: 'checkbox', 'data-role': `config-section-${n}` });
    c.checked = true;
    checks.set(n, c);
    d.box.append(row(n, c));
  }
  const fmt = (v: ConfigFormat, on: boolean): HTMLInputElement => {
    const r = el('input', undefined, { type: 'radio', name: 'xrc-format', value: v, 'data-role': `config-format-${v}` });
    r.checked = on;
    return r;
  };
  const yaml = fmt('yaml', true);
  const json = fmt('json', false);
  const inline = el('input', undefined, { type: 'checkbox', 'data-role': 'config-inline' });
  inline.title = 'Writes every referenced file and parent into this file, so one file travels.';
  const name = el('input', undefined, { type: 'text', 'data-role': 'config-name', placeholder: 'name of the configuration' });
  name.value = session.status().name;
  name.style.cssText = 'width:100%;margin:6px 0;box-sizing:border-box';
  d.box.append(name, row('YAML', yaml), row('JSON', json), row('As one file (inline every reference)', inline));
  const note = para('', 'config-save-note');
  const save = button('Save', 'config-save-go', () => {
    const sections = [...checks].filter(([, c]) => c.checked).map(([n]) => n);
    if (!sections.length) { note.textContent = 'Choose at least one section.'; return; }
    const out = session.save({ sections, format: json.checked ? 'json' : 'yaml', inline: inline.checked, ...(name.value.trim() ? { name: name.value.trim() } : {}) });
    downloadText(out.fileName, out.text, out.format === 'json' ? 'application/json' : 'text/yaml');
    note.textContent = `Saved ${out.fileName}: ${out.sections.join(', ')}.`;
    note.dataset.saved = out.fileName;
  });
  const cancel = button('Close', 'config-save-close', () => d.close());
  const r = el('div');
  r.style.marginTop = '8px';
  r.append(save, cancel);
  d.box.append(r, note);
}
