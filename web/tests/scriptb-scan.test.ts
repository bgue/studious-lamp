// Piece B, the scan extension: the grammar and the scan.no-cloud message (the per element computation is cut; see ext/scan/index.ts).
import { afterEach, describe, expect, it } from 'vitest';
import { setScanPort } from '../src/anim/script/ext/scan/port';
import { codesOf, compileWithData, errorsOf } from './scriptb-helpers';
import { fzkModel } from './scriptk-helpers';

let off: (() => void) | null = null;
afterEach(() => { off?.(); off = null; });

describe('scan extension', () => {
  const scene = fzkModel();
  it('scan.no-cloud when no cloud is open, once for many uses', async () => {
    off = setScanPort({ hasCloud: () => false });
    const r = await compileWithData('select scan deviation > 20 mm\nselect scan deviation >= 5 cm', scene);
    expect(codesOf(r).filter((c) => c === 'scan.no-cloud')).toHaveLength(1);
  });
  it('scan.not-computed with a cloud: the numbers are not built', async () => {
    off = setScanPort({ hasCloud: () => true });
    const r = await compileWithData('select scan deviation > 20 mm', scene);
    expect(codesOf(r)).toContain('scan.not-computed');
  });
  it('the option and the columns parse; a bad comparison is a syntax error', async () => {
    off = setScanPort({ hasCloud: () => false });
    let r = await compileWithData('use scan tolerance 10 mm\nselect where scan.deviation > 0.02', scene);
    expect(errorsOf(r)).toEqual([]);
    r = await compileWithData('use scan\nselect scan deviation 20 mm', scene);
    expect(errorsOf(r).length).toBeGreaterThan(0);
  });
});
