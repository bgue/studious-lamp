// docs-features/settings.md is generated from the registry. UPDATE_DOCS=1 npx vitest run tests/settings-docs.test.ts rewrites it.
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';
import { generateSettingsDoc } from '../src/settings/docs';
import { settingsRegistry } from '../src/settings/registry';

const FILE = resolve(__dirname, '../docs-features/settings.md');

it('docs-features/settings.md matches the registry', () => {
  const want = generateSettingsDoc();
  if (process.env['UPDATE_DOCS']) writeFileSync(FILE, want);
  expect(readFileSync(FILE, 'utf8')).toBe(want);
});

it('every setting has a label and a short help', () => {
  for (const d of settingsRegistry.list()) {
    expect(d.label, d.path).toBeTruthy();
    expect(d.help, d.path).toBeTruthy();
    for (const sentence of d.help!.split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length, `${d.path}: ${sentence}`).toBeLessThanOrEqual(20);
  }
});
