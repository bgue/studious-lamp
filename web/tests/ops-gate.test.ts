// The effect and via table of docs/design/operators.md section 3, cell by cell.
import { describe, expect, it } from 'vitest';
import { GATE, gate } from '../src/ops/gate';
import type { OpEffect, OpVia } from '../src/ops/types';

const VIAS: OpVia[] = ['key', 'palette', 'ui', 'script', 'task', 'agent', 'cli', 'replay'];

describe('ops gate', () => {
  it('read runs from everywhere', () => { for (const v of VIAS) expect(gate('read', v), v).toBeNull(); });

  it('view: runs, except replay (skipped)', () => {
    for (const v of ['key', 'palette', 'ui', 'script', 'agent', 'cli'] as OpVia[]) expect(gate('view', v), v).toBeNull();
    expect(gate('view', 'replay')?.code).toBe('not_allowed');
  });

  it('write: not from a script; replay only for rerun; the rest run', () => {
    for (const v of ['key', 'palette', 'ui', 'agent', 'cli'] as OpVia[]) expect(gate('write', v), v).toBeNull();
    expect(gate('write', 'script')?.code).toBe('not_allowed');
    expect(gate('write', 'replay', { replay: 'note' })?.code).toBe('not_allowed');
    expect(gate('write', 'replay', { replay: 'rerun' })).toBeNull();
  });

  it('export: the user chose it on key, palette, ui and cli; the agent needs the chip; never script or replay', () => {
    for (const v of ['key', 'palette', 'ui', 'cli'] as OpVia[]) expect(gate('export', v), v).toBeNull();
    expect(gate('export', 'agent')?.code).toBe('confirm_required');
    expect(gate('export', 'agent', { confirmed: true })).toBeNull();
    expect(gate('export', 'script')?.code).toBe('not_allowed');
    expect(gate('export', 'replay')?.code).toBe('not_allowed');
  });

  it('destructive: own confirmation on key, palette, ui; agent and cli need confirmed; never script or replay', () => {
    for (const v of ['key', 'palette', 'ui'] as OpVia[]) expect(gate('destructive', v), v).toBeNull();
    expect(gate('destructive', 'agent')?.code).toBe('confirm_required');
    expect(gate('destructive', 'cli')?.code).toBe('confirm_required');
    expect(gate('destructive', 'cli')?.message).toContain('--yes');
    expect(gate('destructive', 'cli', { confirmed: true })).toBeNull();
    expect(gate('destructive', 'script')?.code).toBe('not_allowed');
    expect(gate('destructive', 'replay', { confirmed: true })?.code).toBe('not_allowed');
  });

  it('task: read, view and write run; export only behind `export`; destructive asks first', () => {
    for (const e of ['read', 'view', 'write'] as OpEffect[]) expect(gate(e, 'task'), e).toBeNull();
    expect(gate('export', 'task')?.code).toBe('not_allowed');
    expect(gate('export', 'task', { scriptExport: true })).toBeNull();
    expect(gate('destructive', 'task')?.code).toBe('confirm_required');
    expect(gate('destructive', 'task', { confirmed: true })).toBeNull();
  });

  it('the table has every cell', () => {
    for (const e of ['read', 'view', 'write', 'export', 'destructive'] as OpEffect[]) expect(Object.keys(GATE[e]).sort()).toEqual([...VIAS].sort());
  });
});
