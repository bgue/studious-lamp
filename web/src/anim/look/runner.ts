// The runner of the `look` cue (ghost, desaturate, highlight, clear look). It works on a small target interface (the viewer implements
// it in src/anim/fourd/viewerSink.ts, the tests use a fake), like the 4D cue runners. The cue's `dur` is the fading time.

import type { Cue, ElementRef } from '../score';
import type { CueRunner } from '../player';
import { easeValue } from '../blend';
import { HIGHLIGHT_AMOUNT } from './mix';
import type { Rgb } from './mix';

export interface LookTarget {
  /** The alpha factor of the ghost look now (1: none). */
  getGhost(id: number): number;
  setGhost(id: number, factor: number): void;
  /** The saturation level of the desaturate look now (1: the element's own colour). */
  getSaturation(id: number): number;
  setSaturation(id: number, level: number): void;
  getHighlight(id: number): { rgb: Rgb; amount: number } | null;
  setHighlight(id: number, rgb: Rgb | null, amount: number): void;
  /** The tint of the 4D / tint cue (`clear look` takes it away too). */
  getTint(id: number): { rgb: Rgb; amount: number } | null;
  setTint(id: number, rgb: Rgb | null, amount: number): void;
  commit(): void;
}

export interface LookEnv {
  resolve(ref: ElementRef, key: string): number[];
}

const hex = (h: string): Rgb => {
  const m = /^#?([0-9a-f]{6})$/i.exec(h.trim());
  if (!m) return [1, 0.85, 0.2];
  const n = parseInt(m[1]!, 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
};

const lerp = (a: number, b: number, k: number): number => a + (b - a) * k;

/** The factor an alpha ghost of `amount` (0..1 see-through) draws with. */
export const ghostFactor = (amount: number | null | undefined): number => (amount === null || amount === undefined ? 1 : Math.min(1, Math.max(0, 1 - amount)));

export function lookRunner(cue: Extract<Cue, { kind: 'look' }>, index: number, env: LookEnv, t: LookTarget): CueRunner {
  const ids = env.resolve(cue.elements ?? { all: true }, `${index}:elements`);
  if (ids.length === 0) return { update: () => undefined };
  const clear = cue.clear === true;
  const ghostTo = clear ? 1 : cue.ghost === undefined ? undefined : ghostFactor(cue.ghost);
  const satTo = clear ? 1 : cue.saturation === undefined ? undefined : cue.saturation === null ? 1 : Math.min(1, Math.max(0, cue.saturation));
  const hiOff = clear || cue.highlight === null;
  const hiTo = cue.highlight && !clear ? hex(cue.highlight) : null;
  const tintOff = clear;
  // Where each element starts: what it shows now.
  const g0 = ghostTo === undefined ? null : ids.map((id) => t.getGhost(id));
  const s0 = satTo === undefined ? null : ids.map((id) => t.getSaturation(id));
  const h0 = hiOff || hiTo ? ids.map((id) => t.getHighlight(id)) : null;
  const t0 = tintOff ? ids.map((id) => t.getTint(id)) : null;
  return {
    update: (raw) => {
      const k = easeValue(cue.ease, raw);
      const end = raw >= 1;
      for (let i = 0; i < ids.length; i++) {
        const id = ids[i]!;
        if (g0 && ghostTo !== undefined) t.setGhost(id, end ? ghostTo : lerp(g0[i]!, ghostTo, k));
        if (s0 && satTo !== undefined) t.setSaturation(id, end ? satTo : lerp(s0[i]!, satTo, k));
        if (h0) {
          const cur = h0[i]!;
          if (hiTo) t.setHighlight(id, hiTo, end ? HIGHLIGHT_AMOUNT : lerp(cur?.amount ?? 0, HIGHLIGHT_AMOUNT, k));
          else if (cur) t.setHighlight(id, end ? null : cur.rgb, cur.amount * (1 - k));
        }
        if (t0) {
          const cur = t0[i]!;
          if (cur) t.setTint(id, end ? null : cur.rgb, cur.amount * (1 - k));
        }
      }
      t.commit();
    },
  };
}
