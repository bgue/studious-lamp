// The See-through look of the overhead and field exports: which settings it uses and which elements the plan fades. The studio's See-through
// mode (src/plugins/seeThrough.ts, settings view.seeThrough.*) has the same three values; the export takes them from the live mode when the viewer
// has it and otherwise uses the defaults below. The decision of what is outside is src/model/exterior.ts, the choice of what is faded
// src/model/seeThrough.ts, so the page, the pictures and the studio agree. Pure apart from the one read of `window.__xraySeeThrough`.

import { exteriorOf } from '../model/exterior';
import type { ExteriorElement } from '../model/exterior';
import { SEE_THROUGH_LIMITS, SEE_THROUGH_TARGETS, ghostedElements } from '../model/seeThrough';
import type { SeeThroughTarget } from '../model/seeThrough';

export interface ExportSeeThrough { target: SeeThroughTarget; opacity: number; desaturate: number }

/** With no studio to ask (the command line): the shell, as the viewer's default opacity and colour loss. */
export const EXPORT_SEE_THROUGH: Readonly<ExportSeeThrough> = { target: 'shell', opacity: 0.2, desaturate: 0.8 };

const clamp = (v: number, [lo, hi]: readonly [number, number]): number => Math.min(hi, Math.max(lo, v));

/** A partial setting made whole and clamped (anything unusable falls back to the default). */
export function exportSeeThrough(from?: Partial<Record<keyof ExportSeeThrough, unknown>> | null): ExportSeeThrough {
  const d = EXPORT_SEE_THROUGH;
  const num = (v: unknown, k: 'opacity' | 'desaturate'): number => (typeof v === 'number' && Number.isFinite(v) ? clamp(v, SEE_THROUGH_LIMITS[k]) : d[k]);
  const t = from?.target;
  return { target: typeof t === 'string' && (SEE_THROUGH_TARGETS as readonly string[]).includes(t) ? (t as SeeThroughTarget) : d.target, opacity: num(from?.opacity, 'opacity'), desaturate: num(from?.desaturate, 'desaturate') };
}

/**
 * The settings of the studio's mode: its opacity and colour loss, and its target when the person chose one (the mode is on, or the target is not the
 * studio's untouched default 'outer-walls'). Untouched, the export fades the whole shell: from above, the roof is part of the outside that hides the rooms.
 * Without a viewer (the command line) the defaults.
 */
export function liveSeeThrough(): ExportSeeThrough {
  try {
    const live = typeof window === 'undefined' ? undefined : (window as unknown as { __xraySeeThrough?: { config?: Partial<ExportSeeThrough> & { enabled?: boolean } } }).__xraySeeThrough?.config;
    if (!live) return exportSeeThrough(null);
    const chosen = live.enabled === true || (live.target !== undefined && live.target !== 'outer-walls');
    return exportSeeThrough({ ...live, target: chosen ? live.target : undefined });
  } catch { return exportSeeThrough(null); }
}

/**
 * The plan indices (indices of `elements`) the plan fades. `protect`: the elements the issues are anchored to, never faded. The target
 * 'all-but-selection' fades everything else; 'all-walls' (a target of the studio) fades every wall.
 */
export function fadedElements(elements: readonly ExteriorElement[], hosts: ReadonlyArray<readonly [number, number]> | undefined, cfg: ExportSeeThrough, protect: ReadonlySet<number>, parts?: ReadonlyArray<readonly [number, number]>): Set<number> {
  const a = exteriorOf({ elements, ...(hosts || parts ? { relations: { ...(hosts ? { hosts } : {}), ...(parts ? { parts } : {}) } } : {}) });
  const mask = ghostedElements(elements.length, a, { target: cfg.target, includeOpenings: true }, protect);
  const out = new Set<number>();
  for (let i = 0; i < mask.length; i++) if (mask[i]) out.add(i);
  return out;
}
