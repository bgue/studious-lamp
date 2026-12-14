// See-through plugin: the top-bar mode that ghosts a chosen set of elements (the outer walls, the shell, all walls, or everything but
// the selection) with a fixed opacity and a desaturation, and draws the rest as normal. The ghosting is the viewer's ordinary ghost path
// (controller.setSeeThrough -> alpha below 1 -> the OIT ghost pass); there is no new shader. See docs-features/topbar.md (See-through).
//
//   window.__xraySeeThrough = { config, set(partial), state(), exterior() }
//   params section `seeThrough` { enabled, target, opacity, desaturate, includeOpenings } (in the share link, saved views and presets)
//   settings view.seeThrough.* (src/settings/defs/view.ts); the strip under the top bar shows while the mode is on
//
// Selected elements are never ghosted (in every target); in 'all-but-selection' the elements an issue of the selection refers to stay
// solid too. The exterior decision is src/model/exterior.ts (IsExternal first, geometry second).

import type { AppPlugin, ViewerApp } from '../app';
import { exteriorOf } from '../model/exterior';
import type { ExteriorAnalysis } from '../model/exterior';
import { SEE_THROUGH_DEFAULTS, SEE_THROUGH_LIMITS, SEE_THROUGH_TARGETS, TARGET_LABELS, ghostedElements, mergeSeeThrough, seeThroughLook, seeThroughNote } from '../model/seeThrough';
import type { SeeThroughConfig, SeeThroughTarget } from '../model/seeThrough';
import { topicGuids } from '../revision/attachHost';
import { registerParamSection } from '../ui/params';
import { TOPBAR_H } from '../ui/topBar';

export interface SeeThroughApi {
  /** The live settings (change them with `set`, so the look follows). */
  readonly config: Readonly<SeeThroughConfig>;
  /** Merge a partial value (clamped); returns the dotted names it refused. */
  set(partial: Partial<SeeThroughConfig>): string[];
  /** How many elements are ghosted now, and the alpha of one element. */
  state(): { enabled: boolean; ghosted: number; protectedIds: number[] };
  /** The exterior analysis of the loaded model (null without one). */
  exterior(): ExteriorAnalysis | null;
  /** The element ids the mode ghosts now (empty while it is off). */
  ghostedIds(): readonly number[];
  /** The sentence the strip shows when the target found very little (null otherwise), with its technical detail. */
  note(): { text: string; detail: string } | null;
  /** The strip under the top bar. */
  strip: HTMLElement | null;
}

declare global {
  interface Window {
    __xraySeeThrough?: SeeThroughApi;
  }
}

const config: SeeThroughConfig = { ...SEE_THROUGH_DEFAULTS };
let appRef: ViewerApp | null = null;
let sig = '';
let ghosted = 0;
let protectedIds: number[] = [];
let ghostedList: number[] = [];
let strip: HTMLDivElement | null = null;
let syncUi: (() => void) | null = null;
let noteText: { text: string; detail: string } | null = null;

/** Element ids of the selection and, for 'all-but-selection', of the issues that mention a selected element. */
function protectSet(app: ViewerApp): Set<number> {
  const c = app.controller;
  const out = new Set<number>(c.selection);
  if (config.target !== 'all-but-selection' || out.size === 0) return out;
  try {
    const topics = (app.services.get('issues') as { controller?: { topics?(): Iterable<Parameters<typeof topicGuids>[0]> } } | undefined)?.controller?.topics?.();
    if (!topics) return out;
    const by = c.model.byGlobalId;
    const bare = (g: string): string => g.replace(/~\d+$/, '');
    const sel = new Set<string>();
    for (const id of c.selection) {
      const g = c.model.elements[id]?.globalId;
      if (g) sel.add(g);
    }
    for (const t of topics) {
      const gs = [...topicGuids(t)].map(bare);
      if (!gs.some((g) => sel.has(g))) continue;
      for (const g of gs) {
        const id = by.get(g);
        if (id !== undefined) out.add(id);
      }
    }
  } catch {
    /* no issues plugin: the selection alone */
  }
  return out;
}

function update(app: ViewerApp, force = false): void {
  const c = app.controller;
  if (!c || !app.loaded) return;
  const selSig = config.enabled ? [...c.selection].join(',') : '';
  const next = `${config.enabled}|${config.target}|${config.opacity}|${config.desaturate}|${config.includeOpenings}|${selSig}|${c.model.elements.length}`;
  if (!force && next === sig) return;
  sig = next;
  if (!config.enabled) {
    c.setSeeThrough(null);
    app.renderer.lockGhostDesaturate(false);
    ghosted = 0;
    protectedIds = [];
    ghostedList = [];
    noteText = null;
  } else {
    const protect = protectSet(app);
    const a = exteriorOf(c.model);
    const mask = ghostedElements(c.model.elements.length, a, config, protect);
    const look = seeThroughLook(mask, config);
    ghosted = look ? mask.reduce((n, v) => n + v, 0) : 0;
    protectedIds = [...protect];
    ghostedList = look ? Array.from(mask.keys()).filter((i) => mask[i]) : [];
    const byClass = new Map<string, number>();
    for (const id of ghostedList) {
      const k = c.model.elements[id]?.ifcClass ?? '?';
      byClass.set(k, (byClass.get(k) ?? 0) + 1);
    }
    noteText = seeThroughNote(ghosted, c.model.elements.length, config.target, byClass);
    c.setSeeThrough(look);
    app.renderer.lockGhostDesaturate(true);
  }
  syncUi?.();
  app.renderer.markDirty();
}

const api: SeeThroughApi = {
  config,
  set(partial) {
    const bad = mergeSeeThrough(config, partial);
    if (appRef) update(appRef);
    syncUi?.();
    return bad;
  },
  state: () => ({ enabled: config.enabled, ghosted, protectedIds }),
  ghostedIds: () => ghostedList,
  note: () => noteText,
  exterior: () => (appRef?.controller && appRef.loaded ? exteriorOf(appRef.controller.model) : null),
  get strip() {
    return strip;
  },
};

const CSS = `
#xray-seethru{position:absolute;left:56px;top:${TOPBAR_H + 6}px;z-index:15;display:flex;align-items:center;gap:12px;flex-wrap:wrap;max-width:calc(100% - 72px);box-sizing:border-box;
  padding:6px 10px;background:var(--sb-bg,#141820);color:var(--sb-fg,#dfe6ee);border:1px solid var(--sb-line,#262d3a);border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.35);
  font:12px/1 system-ui,-apple-system,'Segoe UI',sans-serif;user-select:none;-webkit-user-select:none}
#xray-seethru[hidden]{display:none}
#xray-seethru .st-title{font-weight:600;color:#fff}
#xray-seethru label{display:flex;align-items:center;gap:6px;white-space:nowrap}
#xray-seethru select{font:inherit;color:inherit;background:#1b2230;border:1px solid #2d3748;border-radius:4px;padding:3px 4px}
#xray-seethru input[type=range]{width:110px;accent-color:var(--sb-accent,#3b9cff);margin:0}
#xray-seethru .st-val{min-width:30px;text-align:right;color:#9fb0c4;font-variant-numeric:tabular-nums}
#xray-seethru .st-note{flex:1 1 100%;color:#ffd58a;white-space:normal;line-height:1.35;cursor:help}
#xray-seethru .st-note[hidden]{display:none}
#xray-seethru select:focus-visible,#xray-seethru input:focus-visible{outline:2px solid var(--sb-accent,#3b9cff);outline-offset:1px}
@media (max-width:700px){#xray-seethru{gap:8px;padding:6px 8px}#xray-seethru input[type=range]{width:84px}}
`;

function buildStrip(app: ViewerApp): void {
  const stage = app.canvas.parentElement ?? document.body;
  if (!document.getElementById('xray-seethru-css')) {
    const st = document.createElement('style');
    st.id = 'xray-seethru-css';
    st.textContent = CSS;
    document.head.appendChild(st);
  }
  const root = document.createElement('div');
  root.id = 'xray-seethru';
  root.hidden = true;
  root.setAttribute('role', 'group');
  root.setAttribute('aria-label', 'See-through settings');
  const title = document.createElement('span');
  title.className = 'st-title';
  title.textContent = 'See-through';

  const targetLabel = document.createElement('label');
  targetLabel.append('Ghost ');
  const select = document.createElement('select');
  select.setAttribute('aria-label', 'What to see through');
  select.dataset['setting'] = 'target';
  for (const t of SEE_THROUGH_TARGETS) {
    const o = document.createElement('option');
    o.value = t;
    o.textContent = TARGET_LABELS[t];
    select.appendChild(o);
  }
  select.addEventListener('change', () => api.set({ target: select.value as SeeThroughTarget }));
  targetLabel.appendChild(select);

  const slider = (name: 'opacity' | 'desaturate', text: string, step: number): { label: HTMLLabelElement; input: HTMLInputElement; val: HTMLSpanElement } => {
    const label = document.createElement('label');
    label.append(text);
    const input = document.createElement('input');
    input.type = 'range';
    input.min = String(SEE_THROUGH_LIMITS[name][0]);
    input.max = String(SEE_THROUGH_LIMITS[name][1]);
    input.step = String(step);
    input.dataset['setting'] = name;
    input.setAttribute('aria-label', text);
    const val = document.createElement('span');
    val.className = 'st-val';
    input.addEventListener('input', () => api.set({ [name]: Number(input.value) }));
    label.append(input, val);
    return { label, input, val };
  };
  const op = slider('opacity', 'Opacity', 0.01);
  const co = slider('desaturate', 'Colour', 0.01);
  co.input.title = 'How much colour the ghosts lose: 1 is grey, 0 keeps their colour';

  const openLabel = document.createElement('label');
  const open = document.createElement('input');
  open.type = 'checkbox';
  open.dataset['setting'] = 'includeOpenings';
  open.addEventListener('change', () => api.set({ includeOpenings: open.checked }));
  openLabel.append(open, 'Windows and doors');

  const note = document.createElement('div');
  note.id = 'xray-seethru-note';
  note.className = 'st-note';
  note.setAttribute('role', 'status');
  note.hidden = true;

  root.append(title, targetLabel, op.label, co.label, openLabel, note);
  stage.appendChild(root);
  strip = root;
  syncUi = () => {
    root.hidden = !config.enabled;
    if (select.value !== config.target) select.value = config.target;
    for (const [s, k] of [[op, 'opacity'], [co, 'desaturate']] as const) {
      if (document.activeElement !== s.input) s.input.value = String(config[k]);
      s.val.textContent = config[k].toFixed(2);
    }
    open.checked = config.includeOpenings;
    note.hidden = !noteText;
    note.textContent = noteText?.text ?? '';
    if (noteText) note.title = noteText.detail;
    else note.removeAttribute('title');
  };
  syncUi();
}

export const seeThroughPlugin: AppPlugin = {
  name: 'seeThrough',

  install(app: ViewerApp): void {
    appRef = app;
    window.__xraySeeThrough = api;
    registerParamSection('seeThrough', {
      share: true,
      collect: () => ({ ...config }),
      factory: () => ({ ...SEE_THROUGH_DEFAULTS }),
      apply(value, bad, path) {
        bad.push(...mergeSeeThrough(config, value, path));
        if (appRef) update(appRef);
        syncUi?.();
      },
    });
    buildStrip(app);
  },

  onModel(app: ViewerApp): void {
    exteriorOf(app.controller.model); // analyse once, here, so the first click does not wait
    update(app, true);
  },

  onFrame(app: ViewerApp): void {
    update(app);
  },
};
