// The "Export to Blender" dialog (viewer only): pick the style (a preset or the current view), what goes in, the Blender side (Bonsai or glTF, EEVEE or
// Cycles), look at the script, then download it or copy it. "Download" resolves with the parameters so the operator view.exportBlender writes the file
// the way every export does; "Copy to clipboard" copies the script and keeps the dialog open.

import type { ViewerApp } from '../app';
import { copyText, el } from '../ui/dom';
import { CURRENT_VIEW, buildBlenderExport, presetsOf } from './blenderExport';
import type { BlenderExport, BlenderRequest } from './blenderExport';
import { DEFAULT_EXPORT_OPTIONS } from './blenderScript';
import { FACT_HELP, canonicalRule, defaultGroups, parseRule, readGroups } from './blenderGroups';
import type { BlenderGroup, GroupSettings } from './blenderGroups';
import { savedGroups, saveGroups } from './blenderGroupsStore';
import { IFC_CONTENTS } from './blenderBundle';
import type { IfcContent } from './blenderBundle';

const CSS = `
.xbe-back{position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.5);display:grid;place-items:center}
.xbe{background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid #555;border-radius:8px;padding:14px 16px;width:min(620px,94vw);max-height:92vh;overflow:auto;display:flex;flex-direction:column;gap:8px;font:13px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif}
.xbe h2{font-size:15px;margin:0}
.xbe .xbe-sub{opacity:.75;font-size:12px}
.xbe label.xbe-row{display:grid;grid-template-columns:8.5em 1fr;gap:8px;align-items:center}
.xbe select,.xbe input[type=number]{background:#0e1218;color:inherit;border:1px solid #3a4150;border-radius:4px;height:26px;padding:0 6px;font:inherit;min-width:0}
.xbe .xbe-checks{display:grid;grid-template-columns:1fr 1fr;gap:4px 12px}
.xbe .xbe-checks label{display:flex;gap:6px;align-items:center}
.xbe textarea{width:100%;height:150px;background:#0b0f14;color:#cfe3ff;border:1px solid #3a4150;border-radius:4px;font:11px/1.35 ui-monospace,Menlo,Consolas,monospace;resize:vertical;box-sizing:border-box}
.xbe .xbe-sum{font-size:12px;line-height:1.4}
.xbe .xbe-warn{color:#e0b36a}
.xbe .xbe-note{opacity:.7}
.xbe .xbe-ifc{border:1px solid #3a4150;border-radius:6px;padding:6px 8px;display:flex;flex-direction:column;gap:6px}
.xbe .xbe-ifc .xbe-why{font-size:11px;opacity:.75}
.xbe details.xbe-names{font-size:11px;opacity:.9}
.xbe details.xbe-names summary{cursor:pointer;opacity:.85}
.xbe details.xbe-names dl{margin:4px 0 0;display:grid;grid-template-columns:max-content 1fr;gap:1px 10px}
.xbe details.xbe-names dt{font-family:ui-monospace,Menlo,Consolas,monospace}
.xbe details.xbe-names dd{margin:0;opacity:.8}
.xbe .xbe-bar{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;align-items:center}
.xbe .xbe-status{margin-right:auto;font-size:12px;opacity:.85}
.xbe button{background:#2a3140;color:inherit;border:1px solid #455066;border-radius:4px;padding:5px 12px;font:inherit;cursor:pointer}
.xbe button.primary{background:#1f4a7a;border-color:#2d6aa8}
@media (max-width:480px){.xbe .xbe-checks{grid-template-columns:1fr}.xbe label.xbe-row{grid-template-columns:1fr}}

.xbe .xbe-groups{border:1px solid #3a4150;border-radius:6px;padding:6px 8px;display:flex;flex-direction:column;gap:6px}
.xbe .xbe-ghead{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.xbe .xbe-ghead b{font-size:12px}
.xbe .xbe-ghead .xbe-gnote{opacity:.7;font-size:11px;margin-right:auto}
.xbe .xbe-g{display:grid;grid-template-columns:auto 8.5em 1fr auto;gap:4px 6px;align-items:center;padding:4px 0;border-top:1px solid #2a3140}
.xbe .xbe-g.off{opacity:.55}
.xbe .xbe-g input[type=text]{background:#0e1218;color:inherit;border:1px solid #3a4150;border-radius:4px;height:24px;padding:0 6px;font:inherit;min-width:0;width:100%;box-sizing:border-box}
.xbe .xbe-g input.xbe-rule{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:12px}
.xbe .xbe-g .xbe-fixed{font-size:12px;opacity:.85;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xbe .xbe-g .xbe-gset{grid-column:2 / 5;display:flex;gap:10px;flex-wrap:wrap;align-items:center;font-size:11px;opacity:.95}
.xbe .xbe-g .xbe-gset label{display:flex;gap:3px;align-items:center}
.xbe .xbe-g .xbe-gset input[type=number]{width:3.8em;height:22px}
.xbe .xbe-g .xbe-gset input[type=color]{width:26px;height:22px;padding:0;border:1px solid #3a4150;background:none}
.xbe .xbe-g .xbe-gstat{grid-column:2 / 5;font-size:11px}
.xbe .xbe-g .xbe-gbtns{display:flex;gap:2px}
.xbe .xbe-g button,.xbe .xbe-ghead button{padding:1px 7px;font-size:12px}
.xbe .xbe-bad{color:#e08a7a}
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

    // ---- save the IFC as well: one zip with the script and the IFC (same base name); only for a model that came from IFC
    const ifcApi = window.__xrayIfcSave;
    const hasIfc = (ifcApi?.sources().length ?? 0) > 0;
    let cleanable = 0;
    try { const cc = ifcApi?.cleanCandidates(); cleanable = (cc?.cleanup ?? 0) + (cc?.handHidden ?? 0); } catch { /* no cleanup */ }
    const ifcBox = el('div', 'xbe-ifc', { 'data-field': 'ifc' });
    const ifcCheck = check('Save the IFC as well', hasIfc && (initial.ifc === true || (initial.target ?? DEFAULT_EXPORT_OPTIONS.target) === 'bonsai'), 'Download one .zip with the script and the IFC file, with the same base name; open the IFC in Bonsai first, then run the script');
    ifcCheck.cb.setAttribute('data-field', 'ifc-check');
    ifcCheck.cb.disabled = !hasIfc;
    const ifcContent = select('IFC file', IFC_CONTENTS.map((c): [string, string] => [c.id, c.id === 'cleaned' && cleanable === 0 ? 'Cleaned copy (cleanup has hidden nothing)' : c.label]), initial.ifcContent ?? 'asOpened', IFC_CONTENTS.map((c) => `${c.label}: ${c.title}`).join('. '));
    ifcContent.sel.setAttribute('data-field', 'ifc-content');
    const cleanOpt = Array.from(ifcContent.sel.options).find((o) => o.value === 'cleaned');
    if (cleanOpt && cleanable === 0) cleanOpt.disabled = true;
    const ifcWhy = el('div', 'xbe-why', { 'data-field': 'ifc-why' });
    ifcBox.append(ifcCheck.row, ifcContent.row, ifcWhy);
    box.appendChild(ifcBox);
    let ifcTouched = initial.ifc === true; // the operator's default (false) is not a choice, so the Blender side sets the box

    // ---- settings groups: an ordered list; the first group that matches an element takes it (blenderGroups.ts)
    const readInitial = (): BlenderGroup[] => {
      if (initial.groups === undefined || initial.groups === null) return savedGroups();
      const r = readGroups(initial.groups);
      return r.problems.length ? savedGroups() : r.groups;
    };
    let groups: BlenderGroup[] = readInitial();
    const gbox = el('div', 'xbe-groups', { 'data-field': 'groups' });
    const gbody = el('div', undefined, { 'data-field': 'group-rows' });
    const bAddRule = el('button', undefined, { type: 'button', 'data-act': 'add-rule', title: 'A group that matches by a rule such as view.occluded = true' }, 'Add rule') as HTMLButtonElement;
    const bAddSel = el('button', undefined, { type: 'button', 'data-act': 'add-selection', title: 'A group of the elements selected now' }, 'Add from selection') as HTMLButtonElement;
    const setSel = el('select', undefined, { 'data-act': 'add-set', 'aria-label': 'Add from set', title: 'A group of a saved selection set (Sets tab)' }) as HTMLSelectElement;
    const bReset = el('button', undefined, { type: 'button', 'data-act': 'reset-groups', title: 'Back to the built-in groups' }, 'Built-in') as HTMLButtonElement;
    const ghead = el('div', 'xbe-ghead');
    ghead.append(el('b', undefined, undefined, 'Groups'), el('span', 'xbe-gnote', undefined, 'Settings for elements by a rule, a list or a set. The first group that matches an element takes it.'), bAddRule, bAddSel, setSel, bReset);
    const names = el('details', 'xbe-names', { 'data-field': 'rule-names' });
    names.appendChild(el('summary', undefined, undefined, 'Names a rule can use'));
    const dl = el('dl');
    for (const [k, v] of Object.entries(FACT_HELP)) dl.append(el('dt', undefined, undefined, k), el('dd', undefined, undefined, v));
    names.appendChild(dl);
    gbox.append(ghead, names, gbody);
    box.appendChild(gbox);
    const fillSets = (): void => {
      setSel.textContent = '';
      setSel.appendChild(el('option', undefined, { value: '' }, 'Add from set...'));
      try { for (const s of app.services.get('sets')?.list() ?? []) setSel.appendChild(el('option', undefined, { value: s.name }, `${s.name} (${s.members})`)); } catch { /* no sets */ }
    };
    fillSets();
    const selectedIds = (): string[] => [...app.controller.selection].map((id) => scene.elements[id]?.globalId).filter((g): g is string => !!g);
    const rowStat: Array<{ stat: HTMLElement; row: HTMLElement }> = [];
    const persist = (): void => { saveGroups(groups); };

    const num = (g: BlenderGroup, key: 'opacity' | 'desaturate' | 'emissionStrength', label: string, title: string, max: number, step: string): HTMLElement => {
      const l = el('label', undefined, { title });
      const inp = el('input', undefined, { type: 'number', min: '0', max: String(max), step, placeholder: 'keep', 'aria-label': label, 'data-set': key }) as HTMLInputElement;
      const cur = g.settings[key];
      inp.value = cur === undefined ? '' : String(cur);
      inp.addEventListener('change', () => {
        const v = inp.value.trim() === '' ? undefined : Math.min(max, Math.max(0, Number(inp.value)));
        if (v === undefined || !Number.isFinite(v)) delete g.settings[key]; else g.settings[key] = v;
        persist();
        refresh();
      });
      l.append(label, inp);
      return l;
    };

    const renderRows = (): void => {
      gbody.textContent = '';
      rowStat.length = 0;
      groups.forEach((g, i) => {
        const row = el('div', `xbe-g${g.enabled ? '' : ' off'}`, { 'data-group': g.name });
        const en = el('input', undefined, { type: 'checkbox', 'aria-label': `Use ${g.name}`, title: 'Use this group' }) as HTMLInputElement;
        en.checked = g.enabled;
        en.addEventListener('change', () => { g.enabled = en.checked; row.classList.toggle('off', !g.enabled); persist(); refresh(); });
        const nm = el('input', undefined, { type: 'text', 'aria-label': 'Group name', 'data-set': 'name', maxlength: '60' }) as HTMLInputElement;
        nm.value = g.name;
        nm.addEventListener('change', () => { g.name = nm.value.trim() || g.name; nm.value = g.name; persist(); refresh(); });
        let matchEl: HTMLElement;
        if (g.match.kind === 'rule') {
          const mi = el('input', 'xbe-rule', { type: 'text', 'aria-label': 'Match rule', 'data-set': 'match', spellcheck: 'false', placeholder: 'for example view.occluded = true' }) as HTMLInputElement;
          mi.value = g.match.text;
          mi.addEventListener('change', () => {
            // a rule that reads is shown in its namespaced form (the old bare names are rewritten); one that does not stays as typed, with the error below
            const shown = parseRule(mi.value).ok ? canonicalRule(mi.value) : mi.value;
            mi.value = shown;
            g.match = { kind: 'rule', text: shown };
            persist();
            refresh();
          });
          matchEl = mi;
        } else {
          const label = g.match.kind === 'list' ? `list: ${g.match.ids.length} element${g.match.ids.length === 1 ? '' : 's'}` : g.match.kind === 'set' ? `set: ${g.match.name}` : 'the selection at export';
          matchEl = el('span', 'xbe-fixed', { 'data-set': 'match', title: g.match.kind === 'list' ? 'The GlobalIds of the elements, fixed when the group was made' : '' }, label);
        }
        const btns = el('span', 'xbe-gbtns');
        const mk = (text: string, title: string, act: string, fn: () => void, disabled = false): void => {
          const b = el('button', undefined, { type: 'button', title, 'aria-label': title, 'data-act': act }, text) as HTMLButtonElement;
          b.disabled = disabled;
          b.addEventListener('click', fn);
          btns.appendChild(b);
        };
        mk('\u2191', 'Move up', 'up', () => { [groups[i - 1], groups[i]] = [groups[i]!, groups[i - 1]!]; persist(); renderRows(); refresh(); }, i === 0);
        mk('\u2193', 'Move down', 'down', () => { [groups[i + 1], groups[i]] = [groups[i]!, groups[i + 1]!]; persist(); renderRows(); refresh(); }, i === groups.length - 1);
        mk('\u00d7', 'Remove this group', 'remove', () => { groups.splice(i, 1); persist(); renderRows(); refresh(); });
        row.append(en, nm, matchEl, btns);

        const sets = el('div', 'xbe-gset');
        const colourL = el('label', undefined, { title: 'Replace the colour of its elements; the cross keeps their own' });
        const ci = el('input', undefined, { type: 'color', 'aria-label': 'Colour', 'data-set': 'colour' }) as HTMLInputElement;
        ci.value = g.settings.colour ?? '#888888';
        ci.style.opacity = g.settings.colour ? '1' : '0.35';
        ci.addEventListener('input', () => { g.settings.colour = ci.value; ci.style.opacity = '1'; });
        ci.addEventListener('change', () => { g.settings.colour = ci.value; ci.style.opacity = '1'; persist(); refresh(); });
        const cx = el('button', undefined, { type: 'button', title: 'Keep the element colour', 'aria-label': 'Keep the element colour', 'data-act': 'colour-keep' }, '\u00d7') as HTMLButtonElement;
        cx.addEventListener('click', () => { delete g.settings.colour; ci.style.opacity = '0.35'; persist(); refresh(); });
        colourL.append('Colour', ci, cx);
        sets.append(colourL,
          num(g, 'opacity', 'Opacity', 'Replace the opacity (1 solid); empty keeps the element\'s own', 1, '0.05'),
          num(g, 'desaturate', 'Desaturate', 'How far the colour goes toward grey (0 to 1)', 1, '0.05'),
          num(g, 'emissionStrength', 'Emission', 'Emission strength; 0 or empty is none', 100, '0.5'));
        row.appendChild(sets);
        const stat = el('div', 'xbe-gstat', { 'data-field': 'group-status', role: 'status' });
        row.appendChild(stat);
        gbody.appendChild(row);
        rowStat.push({ stat, row });
      });
      if (groups.length === 0) gbody.appendChild(el('div', 'xbe-sub', undefined, 'No groups: the elements keep the look of the export.'));
    };

    const updateRows = (): void => {
      if (!current) return;
      const results = current.groupResults;
      const offset = results.length - groups.length;
      rowStat.forEach((rs, i) => {
        const r = results[offset + i];
        rs.stat.textContent = '';
        rs.stat.className = 'xbe-gstat';
        if (!r) return;
        if (r.error) {
          rs.stat.classList.add('xbe-bad');
          rs.stat.textContent = r.error.message;
          rs.stat.title = r.error.detail;
        } else {
          const base = !r.group.enabled ? 'off' : r.note ? r.note : `${r.ids.length} element${r.ids.length === 1 ? '' : 's'}`;
          rs.stat.textContent = r.warning ? `${base}. ${r.warning}` : base;
          rs.stat.title = r.note ? 'A built-in group: it takes the elements of its kind in the view, and there are none in this view now.' : '';
          if (r.warning) rs.stat.classList.add('xbe-warn');
          else if (r.note) rs.stat.classList.add('xbe-note');
        }
      });
    };

    const addGroup = (g: BlenderGroup): void => { groups.push(g); persist(); renderRows(); refresh(); };
    const uniqueName = (base: string): string => { let n = base; for (let k = 2; groups.some((x) => x.name === n); k++) n = `${base} ${k}`; return n; };
    bAddRule.addEventListener('click', () => addGroup({ name: uniqueName('Group'), match: { kind: 'rule', text: 'view.focus = true' }, settings: {} as GroupSettings, enabled: true }));
    bAddSel.addEventListener('click', () => {
      const ids = selectedIds();
      if (ids.length === 0) { status.textContent = 'Select some elements first, then add them as a group.'; return; }
      addGroup({ name: uniqueName('Selection'), match: { kind: 'list', ids }, settings: {}, enabled: true });
    });
    setSel.addEventListener('change', () => {
      const name = setSel.value;
      setSel.value = '';
      if (name) addGroup({ name: uniqueName(name), match: { kind: 'set', name }, settings: {}, enabled: true });
    });
    bReset.addEventListener('click', () => { groups = defaultGroups(); persist(); renderRows(); refresh(); });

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

    const wantIfc = (): boolean => hasIfc && ifcCheck.cb.checked;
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
      groups: JSON.parse(JSON.stringify(groups)) as BlenderGroup[],
      ...(wantIfc() ? { ifc: true, ifcContent: ifcContent.sel.value as IfcContent } : {}),
    });

    let current: BlenderExport | null = null;
    const refresh = (): void => {
      status.textContent = '';
      try {
        current = buildBlenderExport({ scene, app, request: request(), modelName: app.modelName, ifcCount: ifcApi?.sources().length || 1 });
      } catch (e) {
        current = null;
        sum.textContent = e instanceof Error ? e.message : String(e);
        ta.value = '';
        bDown.disabled = bCopy.disabled = true;
        return;
      }
      bDown.disabled = bCopy.disabled = false;
      ifcContent.sel.disabled = !wantIfc();
      ifcWhy.textContent = !hasIfc ? 'This model was not opened from an IFC file (a glb or a sample), so there is no IFC to save with the script.' : wantIfc() ? `Download makes ${current.zipName} with ${current.fileName} and ${current.ifcNames.join(', ')}.` : target.sel.value === 'gltf' ? 'Off for glTF: the script finds the elements in the GLB import. Tick it to take the IFC along.' : '';
      bDown.textContent = wantIfc() ? 'Download .zip (script + IFC)' : 'Download .py';
      const c = current.counts;
      sum.textContent = '';
      sum.append(
        el('div', undefined, undefined, `${current.name}: ${current.look} look, ${c.classes} classes, ${c.planes} clip plane${c.planes === 1 ? '' : 's'}, ${c.lookIds} elements with their own colour, ${c.ghosted} ghosted by the viewer, ${c.hiddenIds} hidden; opacities: ${c.occluders === 'exported' ? 'the viewer\'s' : 'worked out in Blender'}${c.focusFront ? '; focus in front' : ''}.`),
      );
      if (current.notMapped.length > 0) sum.append(el('div', 'xbe-warn', undefined, `Not mapped (${current.notMapped.length}): ${current.notMapped.slice(0, 3).map((s) => s.replace(/\.$/, '')).join('; ')}${current.notMapped.length > 3 ? '; ...' : ''}. The script lists all of them.`));
      ta.value = current.text;
      updateRows();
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
    for (const c of [style.sel, engine.sel, occluders.sel, camera.cb, section.cb, elements.cb, tints.cb, highlight.cb, cap, ifcContent.sel]) c.addEventListener('change', refresh);
    ifcCheck.cb.addEventListener('change', () => { ifcTouched = true; refresh(); });
    // the Blender side sets the default of the IFC box (on for Bonsai, off for glTF) until the person has chosen
    target.sel.addEventListener('change', () => {
      if (!ifcTouched && hasIfc) ifcCheck.cb.checked = target.sel.value === 'bonsai';
      refresh();
    });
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
    renderRows();
    refresh();
    bDown.focus();
  });
}
