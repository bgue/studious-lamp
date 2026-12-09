// The page docs-features/settings.md, generated from the registry (tests/settings-docs.test.ts fails when the file is out of date).
// Regenerate with: npx tsx tools/gen-settings-doc.mjs, or the test's UPDATE_DOCS=1.

import { fieldTypeText } from '../registry/field';
import { settingsRegistry } from './registry';
import type { SettingDef } from './types';

const cell = (s: string): string => s.replace(/\|/g, '\\|').replace(/\n/g, ' ');
const show = (v: unknown): string => {
  const t = JSON.stringify(v);
  return t === undefined ? '' : t.length > 40 ? `${t.slice(0, 37)}...` : t;
};

const GROUP_INFO: Record<string, string> = {
  view: 'What the 3D view looks like.', model: 'What is done to the model data.', classify: 'The classifier.', fourd: '4D film style and panels.', issues: 'Issues and BCF.',
  film: 'Films, recordings and stills.', map: 'The map under the model.', measure: 'The measure tool.', clearance: 'The clearance tool.', penetrations: 'The penetrations tool.',
  markup: 'Drawings.', pointcloud: 'Point clouds.', xr: 'VR and AR.', keys: 'The keyboard.', ui: 'The layout of the page.',
};

function tree(prefix: string, depth: number, out: string[]): void {
  for (const c of settingsRegistry.children(prefix)) {
    const n = settingsRegistry.list(c.path).length;
    out.push(`${'  '.repeat(depth)}- \`${c.name}\`${c.field ? '' : ` (${n})`}`);
    if (!c.field && depth < 1) tree(c.path, depth + 1, out);
  }
}

/** The group of a setting: its path without the last segment, at most two segments (`view.xray`; `keys`). */
export const groupOf = (path: string): string => path.split('.').slice(0, -1).slice(0, 2).join('.');

export function generateSettingsDoc(): string {
  const all = settingsRegistry.list();
  const lines: string[] = [
    '# Settings',
    '',
    'Generated from the settings registry (`src/settings`). Do not edit by hand: `tests/settings-docs.test.ts` fails when this page is out of date.',
    '',
    'Every user-facing setting has one canonical path in lower camelCase, whichever store it lives in: the parameters document (`xray-params/1`), the configuration file, this browser, or a plugin. '
    + 'Read and change them with the operators `settings.get`, `settings.list`, `settings.describe`, `settings.set` and `settings.reset`, share them with `settings.export` and `settings.import` (a file `xray-settings/1`), '
    + 'or in a film with `set <path> to <value>`. The old names (aliases) still work everywhere; a film that uses one gets a warning with the new path.',
    '',
    `There are ${all.length} settings, ${all.filter((d) => d.film).length} of them can be changed by a film.`,
    '',
    '## Tree',
    '',
  ];
  tree('', 0, lines);
  lines.push('', '## Not settings', '',
    'Secrets (API keys, tokens, the custom map address), collections (sets, views, presets, fly-throughs, scripts, partitions, issue sets, caches, ledgers), and state of one model (pins, hides, selection, camera) are not in the tree, and never in an exported settings document.',
    '',
    '## Storage keys',
    '',
    'A setting kept in this browser lives under the key `xray.s.<canonical path>`, as its own JSON text: `xray.s.ui.sidebar.tab` holds `"model"`. '
    + 'One key per setting, not one document, because two tabs that change different settings never overwrite each other, a damaged value costs one setting, and a key in the developer tools reads the same as the path in `settings.get`. '
    + 'Plugins read and write these keys only through `src/settings/stored.ts`; none names a key itself. Secrets (API keys, tokens, the map key and custom address) and collections keep their own keys.',
    '',
    'The old keys (`xray.sidebar`, `xray.dock`, `xray.record.options`, `xray.keynav`, `xray.help` ...) are read once. When the new key is missing, the value is read from the old key, written to the new key and taken out of the old one (a key that held an object loses one field per setting and goes with the last). '
    + 'The move runs again without harm, and a value that is already under the new key is never overwritten. The old key of each setting is listed as an alias below, and an old name still works in `settings.get` and `set <path> to <value>`.',
    '');
  const groups = [...new Set(all.map((d) => groupOf(d.path)))].sort();
  for (const g of groups) {
    const rows: SettingDef[] = all.filter((d) => groupOf(d.path) === g);
    lines.push(`## ${g}`, '');
    if (!g.includes('.') && GROUP_INFO[g]) lines.push(GROUP_INFO[g]!, '');
    lines.push('| path | type | default | scope | film | aliases | help |', '| --- | --- | --- | --- | --- | --- | --- |');
    for (const d of rows) {
      lines.push(`| \`${d.path}\` | ${cell(fieldTypeText(d))} | ${cell(show(d.default))} | ${d.scope ?? 'user'} | ${d.film ? (d.blend ? 'yes, blends' : 'yes') : ''} | ${cell((d.aliases ?? []).map((a) => `\`${a}\``).join(' '))} | ${cell(d.help ?? d.label)} |`);
    }
    lines.push('');
  }
  return `${lines.join('\n').trimEnd()}\n`;
}
