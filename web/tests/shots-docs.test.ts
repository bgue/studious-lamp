// @vitest-environment node
// docs-features/shots.md holds the table of the shot registry; regenerate it: UPDATE_DOCS=1 npx vitest run tests/shots-docs.test.ts
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { expect, it } from 'vitest';
import { shotFieldsMarkdown } from '../src/shots/registry';
import { WEB } from './revision-helpers';

const FILE = resolve(WEB, 'docs-features/shots.md');
const RE = /(<!-- shot-fields:start -->\n)([\s\S]*?)(<!-- shot-fields:end -->)/;

it('the fields table of shots.md is the registry', () => {
  const doc = readFileSync(FILE, 'utf8');
  const want = `${shotFieldsMarkdown()}\n`;
  if (process.env['UPDATE_DOCS']) writeFileSync(FILE, doc.replace(RE, (_m, a, _b, c) => a + want + c));
  else expect(RE.exec(doc)?.[2], 'run UPDATE_DOCS=1 npx vitest run tests/shots-docs.test.ts').toBe(want);
});
it('names the conventions and every shot operator', () => {
  const doc = readFileSync(FILE, 'utf8');
  for (const w of ['azimuth', 'elevation', 'roll', 'distance', 'lens', 'still.take', 'still.batch', 'shot.set', 'camera.angles', 'fly to shot']) expect(doc, w).toContain(w);
});
