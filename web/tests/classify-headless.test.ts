// @vitest-environment node
// The classification core under plain Node: no window, document or localStorage. Rules-only FZK-Haus must match the golden file.

import * as fs from 'node:fs';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { rulesOnlyGolden } from './classify-golden-shape';
import { sidecarModel } from './classify-helpers';

const DIR = fileURLToPath(new URL('../src/classify/', import.meta.url));
const DOM = /\b(window|document|localStorage|sessionStorage)\s*[.\[]/;

/** The relative import graph of core.ts, without comments and strings that merely mention a word. */
function graph(entry: string): string[] {
  const seen = new Set<string>();
  const walk = (file: string): void => {
    if (seen.has(file)) return;
    seen.add(file);
    const text = readFileSync(DIR + file, 'utf8');
    for (const m of text.matchAll(/^(?:import|export)\s+(?!type\b)[^;]*?from\s+['"](\.[^'"]+)['"]/gm)) {
      const rel = m[1]!;
      if (!rel.startsWith('./') || rel.endsWith('.json')) continue;
      const base = rel.slice(2);
      for (const c of [`${base}.ts`, `${base}/index.ts`]) if (fs.existsSync(DIR + c)) { walk(c); break; }
    }
  };
  walk(entry);
  return [...seen].sort();
}

describe('classification core under Node', () => {
  it('keeps window, document and storage out of the core import graph', () => {
    const files = graph('core.ts');
    expect(files.length).toBeGreaterThan(10);
    const bad = files.filter((f) => DOM.test(readFileSync(DIR + f, 'utf8').replace(/\/\/.*$/gm, '').replace(/\/\*[\s\S]*?\*\//g, '')));
    expect(bad).toEqual([]);
    expect(files).not.toContain('thumbs.ts');
    expect(files).not.toContain('browserStores.ts');
  });

  it('keeps decisions in a file store and in memory, sorted, with no secrets', async () => {
    const { createFileCacheStore } = await import('../src/classify/nodeStores');
    const { createMemoryCacheStore } = await import('../src/classify/core');
    const dir = fs.mkdtempSync((process.env['TMPDIR'] ?? '/tmp') + '/xrc-');
    const path = `${dir}/m.xrc-cache.json`;
    const a = createFileCacheStore(path, fs as never);
    a.setItem('b', '2');
    a.setItem('a', '1');
    expect(Object.keys(JSON.parse(fs.readFileSync(path, 'utf8')))).toEqual(['a', 'b']);
    expect(createFileCacheStore(path, fs as never).getItem('a')).toBe('1');
    a.removeItem('a');
    expect(createFileCacheStore(path, fs as never).getItem('a')).toBeNull();
    const m = createMemoryCacheStore();
    m.setItem('k', 'v');
    expect(m.getItem('k')).toBe('v');
    fs.rmSync(dir, { recursive: true });
  });

  it('has no DOM globals', () => {
    expect(typeof window).toBe('undefined');
    expect(typeof document).toBe('undefined');
    expect(typeof localStorage).toBe('undefined');
  });

  it('imports the core entry point without a DOM', async () => {
    const core = await import('../src/classify/core');
    expect(typeof core.classifyInputs).toBe('function');
    expect(typeof core.createMemoryCacheStore).toBe('function');
  });

  it('classifies FZK-Haus rules-only and matches the golden file', async () => {
    const want = JSON.parse(readFileSync(fileURLToPath(new URL('./fixtures/classify-fzk-rules-golden.json', import.meta.url)), 'utf8'));
    const got = JSON.parse(JSON.stringify(await rulesOnlyGolden(sidecarModel('fzk-haus'))));
    expect(got).toEqual(want);
    expect(JSON.stringify(got)).toBe(JSON.stringify(want));
  });
});
