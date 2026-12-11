// See-through mode, the pure part: which elements a target ghosts, and the look handed to the controller. No DOM. The plugin
// (src/plugins/seeThrough.ts) owns the state and the UI; docs-features/topbar.md (See-through) describes the mode.

import type { SeeThroughLook } from '../controller';
import type { ExteriorAnalysis } from './exterior';

export const SEE_THROUGH_TARGETS = ['outer-walls', 'shell', 'all-walls', 'all-but-selection'] as const;
export type SeeThroughTarget = (typeof SEE_THROUGH_TARGETS)[number];

export interface SeeThroughConfig {
  enabled: boolean;
  target: SeeThroughTarget;
  /** Opacity of a ghosted element, 0.05..1. */
  opacity: number;
  /** How far a ghosted element loses its colour, 0..1. */
  desaturate: number;
  /** Windows and doors in a ghosted wall are ghosted with it. */
  includeOpenings: boolean;
}

export const SEE_THROUGH_DEFAULTS: Readonly<SeeThroughConfig> = { enabled: false, target: 'outer-walls', opacity: 0.2, desaturate: 0.8, includeOpenings: true };
export const SEE_THROUGH_LIMITS = { opacity: [0.05, 1], desaturate: [0, 1] } as const;

export const TARGET_LABELS: Readonly<Record<SeeThroughTarget, string>> = {
  'outer-walls': 'Outer walls',
  shell: 'Whole shell',
  'all-walls': 'All walls',
  'all-but-selection': 'All but selection',
};

const clamp = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v));

/** Merge a partial value into the config, collecting the dotted paths of what was refused. */
export function mergeSeeThrough(cfg: SeeThroughConfig, value: unknown, path = 'seeThrough'): string[] {
  const bad: string[] = [];
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return [path];
  for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
    if (k === 'enabled' && typeof v === 'boolean') cfg.enabled = v;
    else if (k === 'includeOpenings' && typeof v === 'boolean') cfg.includeOpenings = v;
    else if (k === 'target' && typeof v === 'string' && (SEE_THROUGH_TARGETS as readonly string[]).includes(v)) cfg.target = v as SeeThroughTarget;
    else if (k === 'opacity' && typeof v === 'number' && Number.isFinite(v)) cfg.opacity = clamp(v, ...SEE_THROUGH_LIMITS.opacity);
    else if (k === 'desaturate' && typeof v === 'number' && Number.isFinite(v)) cfg.desaturate = clamp(v, ...SEE_THROUGH_LIMITS.desaturate);
    else bad.push(`${path}.${k}`);
  }
  return bad;
}

/**
 * The elements a target ghosts, before the selection is taken out. `protect` (the selection and what its issues anchor) is the
 * exception list of 'all-but-selection'; the other targets never ghost a protected element either (a selected element stays solid).
 */
export function ghostedElements(n: number, a: ExteriorAnalysis, cfg: Pick<SeeThroughConfig, 'target' | 'includeOpenings'>, protect: ReadonlySet<number>): Uint8Array {
  const mask = new Uint8Array(n);
  const mark = (ids: readonly number[]): void => {
    for (const id of ids) if (id >= 0 && id < n) mask[id] = 1;
  };
  switch (cfg.target) {
    case 'outer-walls':
      mark(a.outerWalls);
      if (cfg.includeOpenings) mark(a.outerOpenings);
      break;
    case 'shell':
      mark(a.outerWalls);
      mark(a.roofs);
      mark(a.outerSlabs);
      mark(a.outerCoverings);
      if (cfg.includeOpenings) mark(a.outerOpenings);
      break;
    case 'all-walls':
      mark(a.walls);
      if (cfg.includeOpenings) mark(a.wallOpenings);
      break;
    case 'all-but-selection':
      mask.fill(1);
      break;
  }
  for (const id of protect) if (id >= 0 && id < n) mask[id] = 0;
  return mask;
}

/** The look for the controller (null when nothing is ghosted). */
export function seeThroughLook(mask: Uint8Array, cfg: Pick<SeeThroughConfig, 'opacity' | 'desaturate'>): SeeThroughLook | null {
  const alpha = new Float32Array(mask.length).fill(1);
  let any = false;
  for (let i = 0; i < mask.length; i++) if (mask[i]) {
    alpha[i] = clamp(cfg.opacity, ...SEE_THROUGH_LIMITS.opacity);
    any = true;
  }
  return any ? { alpha, desaturate: clamp(cfg.desaturate, ...SEE_THROUGH_LIMITS.desaturate) } : null;
}
