// Synthetic plant-like models for the partition tests: units on a grid, each with three decks, columns, beams, equipment and short pipes,
// plus a pipe rack of long pipes and cable trays, and a ground slab. Deterministic.

import type { PartitionInput } from '../src/partition/types';

export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export interface Item { gid: string; cls: string; name?: string; tag?: string; box: [number, number, number, number, number, number] }

const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_$';
export const gidOf = (r: () => number): string => { let s = ''; for (let i = 0; i < 22; i++) s += B64[Math.floor(r() * 64)]; return s; };

export function toInput(items: Item[], modelSetId = 'synth'): PartitionInput {
  const n = items.length;
  const boxes = new Float64Array(n * 6);
  items.forEach((it, i) => boxes.set(it.box, i * 6));
  return {
    modelSetId, globalIds: items.map((i) => i.gid), classes: items.map((i) => i.cls), names: items.map((i) => i.name), tags: items.map((i) => i.tag),
    boxes, spatial: null, storeys: [], storeyOf: new Int32Array(n).fill(-1),
  };
}

export interface PlantOptions { elements: number; cols?: number; rows?: number; rack?: boolean; seed?: number; tagged?: number }

/** Units of 50 x 50 m on a 100 m pitch. About `elements` items in all. */
export function makePlantItems(o: PlantOptions): Item[] {
  const r = rng(o.seed ?? 1);
  const cols = o.cols ?? 4;
  const rows = o.rows ?? 4;
  const units = cols * rows;
  const per = Math.floor(o.elements / units);
  const items: Item[] = [];
  const tagged = o.tagged ?? 0.7;
  let rackN = 0;
  for (let u = 0; u < units; u++) {
    const ox = (u % cols) * 100;
    const oy = Math.floor(u / cols) * 100;
    const unitNo = 20 + u;
    let seq = 100;
    // decks: 3 levels of 4 x 4 slabs of 12 m
    for (const z of [4, 8, 12]) {
      for (let a = 0; a < 4; a++) for (let b = 0; b < 4; b++) {
        items.push({ gid: gidOf(r), cls: 'IfcSlab', name: `Deck ${z}`, box: [ox + a * 12 + 1, oy + b * 12 + 1, z - 0.2, ox + a * 12 + 13, oy + b * 12 + 13, z] });
      }
    }
    const kinds: Array<[string, string, number, number]> = [['IfcColumn', 'C', 0.5, 12], ['IfcBeam', 'B', 6, 0.4], ['IfcPump', 'P', 1.5, 1.2], ['IfcTank', 'V', 4, 4], ['IfcPipeSegment', 'L', 5, 0.3], ['IfcValve', 'X', 0.6, 0.6]];
    const fill = Math.max(0, per - 48 - Math.ceil(rackShare(o, 1) / units));
    for (let k = 0; k < fill; k++) {
      const [cls, letter, sx, sz] = kinds[Math.floor(r() * kinds.length)]!;
      const x = ox + 1 + r() * 46;
      const y = oy + 1 + r() * 46;
      const z = cls === 'IfcColumn' ? 0 : r() * 10;
      const long = cls === 'IfcBeam' || cls === 'IfcPipeSegment';
      const horiz = r() < 0.5;
      const dx = long ? (horiz ? sx : 0.4) : sx;
      const dy = long ? (horiz ? 0.4 : sx) : sx;
      const it: Item = { gid: gidOf(r), cls, box: [x, y, z, x + dx, y + dy, z + sz] };
      if (r() < tagged) it.tag = `${unitNo}-${letter}-${seq++}`;
      items.push(it);
    }
  }
  if (o.rack) {
    const nRack = rackShare(o, 1);
    // rack segments along x through row 0, each joining two neighbouring units (160 m long, 31 % over each unit), plus the ground slab
    for (let k = 0; k < nRack && cols > 1; k++) {
      const x0 = (k % (cols - 1)) * 100 - 5;
      const y = 20 + r() * 10;
      const cls = k % 4 === 0 ? 'IfcCableCarrierSegment' : 'IfcPipeSegment';
      items.push({ gid: gidOf(r), cls, box: [x0, y, 6 + (k % 3) * 0.2, x0 + 160, y + 0.3, 6.3 + (k % 3) * 0.2] });
      rackN++;
    }
    items.push({ gid: gidOf(r), cls: 'IfcSlab', name: 'Paving', box: [-20, -20, -0.3, cols * 100, rows * 100, 0] });
  }
  void rackN;
  return items;
}

const rackShare = (o: PlantOptions, _units: number): number => (o.rack ? Math.max(8, Math.floor(o.elements / 500)) : 0);

export const makePlant = (o: PlantOptions): PartitionInput => toInput(makePlantItems(o));
