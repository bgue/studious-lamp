// The operator reference of docs/manual/36-operators.md is generated from the registry; it must be up to date (npm run docs:operators).
import { expect, it, vi } from 'vitest';
// @ts-expect-error plain .mjs without types
import { main } from '../tools/gen-operators-doc.mjs';

vi.setConfig({ testTimeout: 240000 });

it('the generated operator reference matches the registry', async () => {
  expect(await main(['--check'])).toBe(0);
});
