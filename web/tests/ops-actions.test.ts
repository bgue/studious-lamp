// The action bridge: the 20 converted operators keep their action ids, labels, groups and default keys; `enabled` is the poll; the ratchet on
// reads of another feature's window.__xray* globals.
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { actionFromOp, getAction } from '../src/input/actions';
import { registerCommandActions } from '../src/input/commands';
import { registerNavigationActions } from '../src/input/navigation';
import { BUILTIN_OPS } from '../src/ops/builtin';
import { bindOp } from '../src/ops/actionBridge';

/** [id, label, group, keys] as the actions were registered before the conversion. */
const CONVERTED: Array<[string, string, string, string[]]> = [
  ['select.all', 'Select all visible', 'Selection', ['Ctrl+a']],
  ['select.invert', 'Invert selection', 'Selection', ['Ctrl+i']],
  ['select.sameClass', 'Select all of the same class', 'Selection', ['Alt+s']],
  ['visibility.hide', 'Hide selected', 'Visibility', ['h']],
  ['visibility.unhideAll', 'Unhide all', 'Visibility', ['Alt+h']],
  ['visibility.isolate', 'Hide everything not selected', 'Visibility', ['Shift+h']],
  ['view.frameAll', 'Frame all', 'Views', ['Home']],
  ['view.frameSelection', 'Frame selection', 'Views', ['.', 'code:NumpadDecimal']],
  ['view.projection', 'Toggle perspective / orthographic', 'Views', ['code:Numpad5', 'Alt+code:Digit5']],
];

describe('actions from operators', () => {
  beforeAll(() => { registerCommandActions(); registerNavigationActions(); });

  it('keeps ids, labels, groups and keys of the converted key actions', () => {
    for (const [id, label, group, keys] of CONVERTED) {
      const a = getAction(id);
      expect(a, id).toBeDefined();
      expect([a!.label, a!.group, a!.keys], id).toEqual([label, group, keys]);
      expect(a!.hold, id).toBeUndefined();
    }
  });

  it('hold actions are not operators; the converted ids all have a manifest', () => {
    const ids = new Set(BUILTIN_OPS.map((o) => o.id));
    for (const [id] of CONVERTED) expect(ids.has(id), id).toBe(true);
    for (const id of ['nav.forward', 'nav.back', 'nav.left', 'nav.right', 'nav.up', 'nav.down']) { expect(ids.has(id), id).toBe(false); expect(getAction(id)?.hold, id).toBeTypeOf('function'); }
  });

  it('twenty operators are converted (the key-bound ones above plus select.clear, section, views, measure, bcf, config)', () => {
    const converted = ['select.all', 'select.clear', 'select.invert', 'select.sameClass', 'visibility.hide', 'visibility.isolate', 'visibility.unhideAll', 'view.frameAll', 'view.frameSelection', 'view.projection',
      'section.fitSelection', 'section.clear', 'views.save', 'views.next', 'views.prev', 'measure.clear', 'bcf.create', 'bcf.export', 'bcf.clear', 'config.reset'];
    expect(converted).toHaveLength(20);
    const ids = new Set(BUILTIN_OPS.map((o) => o.id));
    for (const id of converted) expect(ids.has(id), id).toBe(true);
  });

  it('`enabled` is the operator poll: nothing selected disables the selection operators', () => {
    const app = { controller: { selection: new Set(), model: { elements: [], byGlobalId: new Map() } }, loaded: {}, services: undefined } as never;
    expect(getAction('visibility.hide')!.enabled!(app)).toBe(false);
    expect(getAction('select.sameClass')!.enabled!(app)).toBe(false);
    const withSel = { controller: { selection: new Set([1]), model: { elements: [], byGlobalId: new Map() } }, loaded: {}, services: undefined } as never;
    expect(getAction('select.sameClass')!.enabled!(withSel)).toBe(true);
    // a viewer operator with no viewer fields still works on the test double: the bridge is the viewer, so the viewer need holds
    expect(getAction('view.frameAll')!.enabled!(app)).toBe(true);
  });

  it('actionFromOp takes label and group from the manifest unless the binding overrides them; repeat passes through', () => {
    const host = { describe: () => ({ label: 'From manifest', group: 'G', description: 'D' }), poll: () => null, run: () => undefined };
    expect(actionFromOp({ op: 'x.y', keys: ['k'] }, host)).toMatchObject({ id: 'x.y', label: 'From manifest', group: 'G', description: 'D', keys: ['k'] });
    expect(actionFromOp({ op: 'x.y', keys: [], label: 'L', group: 'H', repeat: true }, host)).toMatchObject({ label: 'L', group: 'H', repeat: true });
    expect(typeof bindOp).toBe('function');
  });
});

/** Reads of another feature's window.__xray* global in src (the owning file excluded). The number may go down, never up. */
function countCrossReads(): number {
  const SERVICES = ['Views', 'Presets', 'Issues', 'Bcf', 'Section', 'Flythrough', 'Script', 'Config', 'Measure'];
  const owner: Record<string, RegExp> = { Views: /plugins\/views\.ts$/, Presets: /plugins\/presets\.ts$/, Issues: /plugins\/issues\.ts$/, Bcf: /plugins\/bcf\.ts$/, Section: /plugins\/section\.ts$/, Flythrough: /plugins\/flythrough\.ts$/, Script: /plugins\/animScript\.ts$/, Config: /plugins\/configuration\.ts$/, Measure: /plugins\/measure\.ts$/ };
  const re = new RegExp(`__xray(${SERVICES.join('|')})\\b`, 'g');
  let n = 0;
  const walk = (dir: string): void => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name);
      if (statSync(p).isDirectory()) { walk(p); continue; }
      if (!/\.ts$/.test(name)) continue;
      const text = readFileSync(p, 'utf8');
      for (const m of text.matchAll(re)) {
        if (owner[m[1]!]!.test(p)) continue;
        if (/ops\/services\.ts$/.test(p)) continue; // the alias table
        n++;
      }
    }
  };
  walk(join(__dirname, '..', 'src'));
  return n;
}

describe('window globals ratchet', () => {
  // 143 on the branch point, 142 after P3 (the section, views and bcf plugins read through app.services); lower it when a reader moves to app.services, never raise it.
  const BASELINE = 142;
  it('the number of reads of another feature\'s window.__xray* (services) does not go up', () => {
    expect(countCrossReads()).toBeLessThanOrEqual(BASELINE);
  });
});
