// The "Export to Blender" dialog (viewer only): pick the style (a preset or the current view), what goes in, the Blender side (Bonsai or glTF, EEVEE or
// Cycles), look at the script, then download it or copy it. "Download" resolves with the parameters so the operator view.exportBlender writes the file
// the way every export does; "Copy to clipboard" copies the script and keeps the dialog open.

import type { ViewerApp } from '../app';
import { copyText, el } from '../ui/dom';
import { CURRENT_VIEW, buildBlenderExport, presetsOf } from './blenderExport';
import type { BlenderExport, BlenderRequest } from './blenderExport';
import { DEFAULT_EXPORT_OPTIONS } from './blenderScript';

const CSS = `
.xbe-back{position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.5);display:grid;place-items:center}
.xbe{background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid #555;border-radius:8px;padding:14px 16px;width:min(620px,94vw);max-height:92vh;overflow:auto;display:flex;flex-direction:column;gap:8px;font-size:13px}
.xbe h2{font-size:15px;margin:0}
.xbe .xbe-sub{opacity:.75;font-size:12px}
.xbe label.xbe-row{display:grid;grid-template-columns:8.5em 1fr;gap:8px;align-items:center}
.xbe select,.xbe input[type=number]{background:#0e1218;color:inherit;border:1px solid #3a4150;border-radius:4px;height:26px;padding:0 6px;font:inherit;min-width:0}
.xbe .xbe-checks{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px}
.xbe .xbe-checks label{display:flex;gap:6px;align-items:center}
.xbe textarea{width:100%;height:150px;background:#0b0f14;color:#cfe3ff;border:1px solid #3a4150;border-radius:4px;font:11px/1.35 ui-monospace,Menlo,Consolas,monospace;resize:vertical;box-sizing:border-box}
.xbe .xbe-sum{font-size:12px;line-height:1.4}
.xbe .xbe-warn{color:#e0b36a}
.xbe .xbe-bar{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;align-items:center}
.xbe .xbe-status{margin-right:auto;font-size:12px;opacity:.85}
.xbe button{background:#2a3140;color:inherit;border:1px solid #455066;border-radius:4px;padding:5px 12px;font:inherit;cursor:pointer}
.xbe button.primary{background:#1f4a7a;border-color:#2d6aa8}
@media (max-width:480px){.xbe .xbe-checks{grid-template-columns:1fr}.xbe label.xbe-row{grid-template-columns:1fr}}
`;

function ensureStyle(): void {
  if (document.getElementById('xbe-style')) return;
  const s = document.createElement('style');
  s.id = 'xbe-style';
  s.textContent = CSS;
  document.head.appendChild(s);
}

function select(label: string, options: Array<[string, string]>, value: string, title: string): { row: HTMLElement; sel: HTMLSelectElement } {
  const row = el('label', 'xbe-row', { title });
  const sel = el('select') as HTMLSelectElement;
  for (const [v, t] of options) sel.appendChild(el('option', undefined, { value: v }, t));
  sel.value = value;
  row.append(el('span', undefined, undefined, label), sel);
  return { row, sel };
}

function check(label: string, value: boolean, title: string): { row: HTMLElement; cb: HTMLInputElement } {
  const row = el('label', undefined, { title });
  const cb = el('input', undefined, { type: 'checkbox' }) as HTMLInputElement;
  cb.checked = value;
  row.append(cb, el('span', undefined, undefined, label));
  return { row, cb };
}

export function askBlenderExport(app: ViewerApp, initial: Partial<BlenderRequest> = {}): Promise<BlenderRequest | null> {
  ensureStyle();
  return new Promise((resolve) => {
    const scene = app.controller.model;
    const presets = presetsOf(app);
    const back = el('div', 'xbe-back');
    const box = el('div', 'xbe', { role: 'dialog', 'aria-label': 'Export to Blender', 'data-xray-dialog': 'blender-export' });
    box.appendChild(el('h2', undefined, undefined, 'Export to Blender'));
    box.appendChild(el('div', 'xbe-sub', undefined, 'Makes a Python script that sets up a Blender scene in a style of the viewer. Run it in Blender, or paste it into the Text Editor.'));

    const styleOptions: Array<[string, string]> = [[CURRENT_VIEW, 'Current view']];
    for (const p of presets) styleOptions.push([p.id, `${p.name}${p.builtIn ? '' : ' (mine)'}`]);
    const want = initial.preset && (initial.preset === CURRENT_VIEW || presets.some((p) => p.id === initial.preset || p.name === initial.preset)) ? initial.preset : CURRENT_VIEW;
    const styleId = presets.find((p) => p.id === want || p.name === want)?.id ?? CURRENT_VIEW;
    const style = select('Style', styleOptions, styleId, 'A preset (built-in or saved) or the view as it is now');
    const target = select('Blender side', [['bonsai', 'IFC open in Bonsai'], ['gltf', 'glTF / GLB import']], initial.target ?? DEFAULT_EXPORT_OPTIONS.target, 'How the model got into Blender: Bonsai keeps IFC coordinates; a GLB from tools/ifc2glb.py is moved by the model origin shift');
    const engine = select('Render engine', [['eevee', 'EEVEE'], ['cycles', 'Cycles (CPU)']], initial.engine ?? DEFAULT_EXPORT_OPTIONS.engine, 'The engine the script sets up');
    const occluders = select('Opacities', [['auto', 'As the viewer shows them (current view), else worked out in Blender'], ['exported', 'The viewer\'s opacities now'], ['recompute', 'Worked out in Blender for its camera']], initial.occluders ?? DEFAULT_EXPORT_OPTIONS.occluders, 'How much each blocking element is ghosted: the opacities the viewer shows for this camera, or Blender casts rays from the focus to its own camera and applies the same formula (move the camera in Blender, run again)');
    box.append(style.row, target.row, engine.row, occluders.row);

    const camera = check('Camera', initial.camera ?? true, 'Position, target and field of view of the camera now');
    const section = check('Section and cuts', initial.section ?? true, 'Section box and plane, peel and behind cuts');
    const elements = check('Focus, context and hidden lists', (initial.elements ?? 'ids') === 'ids', 'GlobalIds of the focus, the context and the hidden elements');
    const tints = check('Per-element colours', initial.tints ?? true, 'Colours of elements that are tinted now (for example colour by discipline)');
    const highlight = check('Selection highlight', initial.highlight ?? true, 'Mix the highlight colour of the selection into the selected elements, as the viewer does');
    const checks = el('div', 'xbe-checks');
    checks.append(camera.row, section.row, elements.row, tints.row, highlight.row);
    box.appendChild(checks);
    const cap = el('input', undefined, { type: 'number', min: '0', max: '20000', step: '50', 'aria-label': 'Longest list' }) as HTMLInputElement;
    cap.value = String(initial.maxIds ?? DEFAULT_EXPORT_OPTIONS.maxIds);
    const capRow = el('label', 'xbe-row', { title: 'GlobalId lists longer than this are cut, and the script says so' });
    capRow.append(el('span', undefined, undefined, 'Longest list'), cap);
    box.appendChild(capRow);

    const sum = el('div', 'xbe-sum');
    const ta = el('textarea', undefined, { readonly: 'true', 'aria-label': 'The script', 'data-field': 'script', spellcheck: 'false' }) as HTMLTextAreaElement;
    const status = el('div', 'xbe-status', { 'data-field': 'status', role: 'status' });
    const bDown = el('button', 'primary', { type: 'button', 'data-act': 'download' }, 'Download .py') as HTMLButtonElement;
    const bCopy = el('button', undefined, { type: 'button', 'data-act': 'copy' }, 'Copy to clipboard') as HTMLButtonElement;
    const bClose = el('button', undefined, { type: 'button', 'data-act': 'close' }, 'Close') as HTMLButtonElement;
    const bar = el('div', 'xbe-bar');
    bar.append(status, bCopy, bDown, bClose);
    box.append(sum, ta, bar);
    back.appendChild(box);

    const request = (): BlenderRequest => ({
      preset: style.sel.value,
      target: target.sel.value as 'bonsai' | 'gltf',
      engine: engine.sel.value as 'eevee' | 'cycles',
      camera: camera.cb.checked,
      section: section.cb.checked,
      tints: tints.cb.checked,
      highlight: highlight.cb.checked,
      elements: elements.cb.checked ? 'ids' : 'classes',
      occluders: occluders.sel.value as 'auto' | 'exported' | 'recompute',
      maxIds: Math.max(0, Math.min(20000, Math.floor(Number(cap.value) || 0))),
    });

    let current: BlenderExport | null = null;
    const refresh = (): void => {
      status.textContent = '';
      try {
        current = buildBlenderExport({ scene, app, request: request(), modelName: app.modelName });
      } catch (e) {
        current = null;
        sum.textContent = e instanceof Error ? e.message : String(e);
        ta.value = '';
        bDown.disabled = bCopy.disabled = true;
        return;
      }
      bDown.disabled = bCopy.disabled = false;
      const c = current.counts;
      sum.textContent = '';
      sum.append(
        el('div', undefined, undefined, `${current.name}: ${current.look} look, ${c.classes} classes, ${c.planes} clip plane${c.planes === 1 ? '' : 's'}, ${c.lookIds} elements with their own colour, ${c.ghosted} ghosted by the viewer, ${c.hiddenIds} hidden; opacities: ${c.occluders === 'exported' ? 'the viewer\'s' : 'worked out in Blender'}${c.focusFront ? '; focus in front' : ''}.`),
      );
      if (current.notMapped.length > 0) sum.append(el('div', 'xbe-warn', undefined, `Not mapped (${current.notMapped.length}): ${current.notMapped.slice(0, 3).map((s) => s.replace(/\.$/, '')).join('; ')}${current.notMapped.length > 3 ? '; ...' : ''}. The script lists all of them.`));
      ta.value = current.text;
    };

    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        finish(null);
      }
    };
    const finish = (v: BlenderRequest | null): void => {
      back.remove();
      document.removeEventListener('keydown', onKey, true);
      resolve(v);
    };
    for (const c of [style.sel, target.sel, engine.sel, occluders.sel, camera.cb, section.cb, elements.cb, tints.cb, highlight.cb, cap]) c.addEventListener('change', refresh);
    bCopy.addEventListener('click', () => {
      if (!current) return;
      const text = current.text;
      void copyText(text).then((ok) => {
        status.textContent = ok ? `Copied ${text.length.toLocaleString('en-US')} characters. Paste them into Blender's Text Editor and press Run Script.` : 'Could not copy. Select the text below and copy it.';
        if (!ok) ta.select();
      });
    });
    bDown.addEventListener('click', () => { if (current) finish(request()); });
    bClose.addEventListener('click', () => finish(null));
    back.addEventListener('pointerdown', (e) => { if (e.target === back) finish(null); });
    document.addEventListener('keydown', onKey, true);
    document.body.appendChild(back);
    refresh();
    bDown.focus();
  });
}
