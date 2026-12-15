// The browser storage of the settings: one scheme, one place. A setting that is kept in this browser lives under the key
// `xray.s.<canonical path>` as its own JSON text (`xray.s.view.gizmo.visible` -> `true`). The old keys (mixed `xray.` `xray-` `xray:`
// prefixes, one object per plugin) are read once: when the new key is missing the old one is decoded, written to the new key and removed.
// A read never needs the migration to have run (it migrates what it asks for) and `migrateStored` moves all of them at the start.
// No DOM, no registry: plugins and the settings API both use this module, so a plugin never names a key itself.

export interface Store { getItem(key: string): string | null; setItem(key: string, value: string): void; removeItem?(key: string): void }

export const STORED_PREFIX = 'xray.s.';
export const storedKey = (path: string): string => `${STORED_PREFIX}${path}`;

/** Where the value of a setting was kept before: a key, one field of the JSON object under it, and how a plain text decodes. */
export interface Legacy { key: string; field?: string; dec?: (raw: string) => unknown }

const flag = (off: string) => (raw: string): unknown => raw !== off;
const num = (raw: string): unknown => { const n = Number(raw); return Number.isFinite(n) ? n : undefined; };
const plain = (raw: string): unknown => raw;
const json = (raw: string): unknown => { try { return JSON.parse(raw); } catch { return undefined; } };

const fields = (key: string, prefix: string, names: Record<string, string>): Array<[string, Legacy]> => Object.entries(names).map(([f, p]) => [`${prefix}${p}`, { key, field: f }]);

/** Every storage-backed setting that had an older key. The canonical path is the key of the table. */
export const LEGACY_KEYS: Readonly<Record<string, Legacy>> = Object.fromEntries([
  ['film.flythrough.panelOpen', { key: 'xray.flythrough.ui', dec: flag('closed') }],
  ...fields('xray.record.options', 'film.record.', { size: 'size', fps: 'fps', quality: 'quality', format: 'format', hud: 'hud' }),
  ...fields('xray.still.options', 'film.still.', { width: 'width', height: 'height', scale: 'scale', format: 'format', background: 'background', transparent: 'transparent', hud: 'hud' }),
  ...fields('xray.issueCaptions', 'issues.captions.', { on: 'on', words: 'words' }),
  ['issues.field.lastTemplate', { key: 'xray.field.lastTemplate' }],
  ['issues.fieldExport.choice', { key: 'xray.fieldExport' }],
  ['issues.split.ratio', { key: 'xray.issueSplit.ratio', dec: num }],
  ...fields('xray.issuetree.v1', 'issues.tree.', { levels: 'levels', sort: 'sort', assignee: 'assignee' }),
  ['keys.bindings', { key: 'xray.keymap' }],
  ...fields('xray.keynav', 'keys.navigation.', Object.fromEntries(['enabled', 'style', 'orbitSpeed', 'panSpeed', 'moveSpeed', 'invertVertical', 'smoothMoves', 'eyeHeight', 'walkCollision'].map((n) => [n, n]))),
  ['scripts.task.maxSeconds', { key: 'xray.scripts.task.maxSeconds', dec: num }],
  ['scripts.task.maxSteps', { key: 'xray.scripts.task.maxSteps', dec: num }],
  ...fields('xray.dock', 'ui.dock.', { collapsed: 'collapsed', tab: 'tab' }),
  ...fields('xray.sidebar', 'ui.sidebar.', { collapsed: 'collapsed', tab: 'tab' }),
  ['ui.toolbar.hidden', { key: 'xray.toolbar', field: 'hidden' }],
  ['ui.topBar.visible', { key: 'xray.topbar', field: 'visible' }],
  ...fields('xray.gizmo', 'view.gizmo.', { visible: 'visible', collapsed: 'collapsed' }),
  ['ui.pointerMode', { key: 'xray.pointerMode', dec: plain }],
  ['ui.help.enabled', { key: 'xray.help', dec: flag('off') }],
  ['ui.properties.listOpen', { key: 'xray.propsListOpen', dec: flag('0') }],
  ['ui.whatsNew.seen', { key: 'xray.whatsnew', dec: num }],
  ['ui.views.grid', { key: 'xray.views.ui', field: 'grid' }],
  ['ui.views.dwellMs', { key: 'xray.views.ui', field: 'dwell' }],
  ...fields('xray.gantt', 'fourd.gantt.', { shown: 'shown', collapsed: 'collapsed', height: 'height' }),
  ['fourd.minimizeGizmo', { key: 'xray.4d.minimiseGizmo', dec: flag('off') }],
  ['model.units.length', { key: 'xray.cleanup.lengthUnit', dec: plain }],
  ['classify.concrete.enabled', { key: 'xray.classify.concrete.on.v1', dec: json }],
  ...fields('xray.classify.facets.on.v1', 'classify.facets.', Object.fromEntries(['trade', 'placement', 'orientation', 'material', 'phase', 'classRepair'].map((n) => [n, n]))),
] as Array<[string, Legacy]>);

/** The old names of a path as the settings docs list them: `xray.sidebar#tab`, `xray.help`. */
export const legacyAlias = (path: string): string | undefined => { const l = LEGACY_KEYS[path]; return l ? (l.field ? `${l.key}#${l.field}` : l.key) : undefined; };

let override: Store | null | undefined;
/** Tests give their own storage; null means none; undefined the browser's. */
export function useStoredStorage(s: Store | null | undefined): void { override = s; }
export function browserStore(): Store | null {
  if (override !== undefined) return override;
  try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; }
}

const parse = (raw: string | null): unknown => { if (raw === null) return undefined; try { const v = JSON.parse(raw) as unknown; return v === null ? undefined : v; } catch { return undefined; } };

/** The decoded old value of a setting, or undefined. Does not change anything. */
function legacyValue(s: Store, l: Legacy): unknown {
  let raw: string | null = null;
  try { raw = s.getItem(l.key); } catch { return undefined; }
  if (raw === null) return undefined;
  if (l.field) {
    try { const o = JSON.parse(raw) as unknown; const v = o && typeof o === 'object' ? (o as Record<string, unknown>)[l.field] : undefined; return v === null ? undefined : v; } catch { return undefined; }
  }
  const v = l.dec ? l.dec(raw) : json(raw);
  return v === null ? undefined : v;
}

/** Drop what was moved from the old key: the field of an object (the key goes with its last field), or the whole key. */
function dropLegacy(s: Store, l: Legacy): void {
  try {
    if (!l.field) { s.removeItem?.(l.key); return; }
    const raw = s.getItem(l.key);
    const o = raw === null ? null : (JSON.parse(raw) as unknown);
    if (!o || typeof o !== 'object' || Array.isArray(o)) { s.removeItem?.(l.key); return; }
    delete (o as Record<string, unknown>)[l.field];
    if (Object.keys(o).length === 0) s.removeItem?.(l.key); else s.setItem(l.key, JSON.stringify(o));
  } catch { /* storage unavailable */ }
}

/** Move one setting from its old key to the new one when the new one is missing. Returns the value if it moved. Idempotent. */
export function migrateOne(path: string, store: Store | null = browserStore()): unknown {
  const l = LEGACY_KEYS[path];
  if (!store || !l) return undefined;
  try {
    if (store.getItem(storedKey(path)) !== null) return undefined;
    const v = legacyValue(store, l);
    if (v === undefined) return undefined;
    store.setItem(storedKey(path), JSON.stringify(v));
    dropLegacy(store, l);
    return v;
  } catch { return undefined; }
}

/** Move every old key. Safe to run on every start. Returns how many settings moved. */
export function migrateStored(store: Store | null = browserStore()): number {
  let n = 0;
  for (const path of Object.keys(LEGACY_KEYS)) if (migrateOne(path, store) !== undefined) n++;
  return n;
}

/** The stored value of a setting (migrating its old key first), or undefined when nothing is stored or it cannot be read. */
export function readStored(path: string, store: Store | null = browserStore()): unknown {
  if (!store) return undefined;
  try {
    const raw = store.getItem(storedKey(path));
    if (raw !== null) return parse(raw);
  } catch { return undefined; }
  return migrateOne(path, store);
}

/** Keep a value. Returns false when the storage refuses (private window, quota): the caller keeps the value for this page. */
export function writeStored(path: string, v: unknown, store: Store | null = browserStore()): boolean {
  if (!store) return false;
  try {
    store.setItem(storedKey(path), JSON.stringify(v));
    // An old key that was never read must not bring an older value back through a reset of the new key.
    const l = LEGACY_KEYS[path];
    if (l) dropLegacy(store, l);
    return true;
  } catch { return false; }
}

/** Forget a stored value (the default applies again), and its old key. */
export function removeStored(path: string, store: Store | null = browserStore()): void {
  if (!store) return;
  try { store.removeItem?.(storedKey(path)); const l = LEGACY_KEYS[path]; if (l) dropLegacy(store, l); } catch { /* storage unavailable */ }
}

/** Read the fields of an object kept as separate settings: `{ field: path }` in, the fields that have a stored value out. */
export function readStoredFields(map: Readonly<Record<string, string>>, store: Store | null = browserStore()): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [f, p] of Object.entries(map)) { const v = readStored(p, store); if (v !== undefined) out[f] = v; }
  return out;
}

export function writeStoredFields(map: Readonly<Record<string, string>>, values: Readonly<Record<string, unknown>>, store: Store | null = browserStore()): void {
  for (const [f, p] of Object.entries(map)) if (values[f] !== undefined) writeStored(p, values[f], store);
}
