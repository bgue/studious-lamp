import { describe, expect, it } from 'vitest';
import { lookupHelp } from '../../src/ui/help';
import { SHARE_KEYS } from '../../src/ui/params';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { pickParams } from '../../src/plugins/configuration';

describe('Settings -> Configuration', () => {
  it('has help text for the folder and every control it builds', () => {
    for (const k of ['Configuration', 'Configuration/Status', 'Configuration/Load configuration…', 'Configuration/Load folder…', 'Configuration/Save configuration…', 'Configuration/Reset to defaults', 'Configuration/Restore last loaded']) {
      expect(lookupHelp(k), k).toBeDefined();
    }
  });
  it('is installed after the export / import folder', () => {
    const src = readFileSync(resolve(__dirname, '../../src/plugins/index.ts'), 'utf8');
    expect(src).toMatch(/exportParamsPlugin, configurationPlugin, viewsPlugin/);
  });
  it('share links never carry a configuration', () => {
    expect(SHARE_KEYS.map(String)).not.toContain('config');
    expect(SHARE_KEYS.map(String).some((k) => /config|viewer|classify|cleanup|fourd/.test(k))).toBe(false);
  });
  it('the params part of a configuration leaves out what belongs to one model or one person', () => {
    const p = pickParams({ schema: 'xray-params/1', exportedAt: 'x', model: 'm', viewer: { version: '1' }, overrides: { userPins: ['g'] }, camera: { position: [0, 0, 0] }, selectionSets: [{ name: 's' }], views: { a: 1 }, bcf: { author: 'Lena' }, markup: {}, keymap: {}, display: { edgeAlpha: 0.5 } });
    expect(Object.keys(p).sort()).toEqual(['display', 'schema']);
  });
});
