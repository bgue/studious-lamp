// The look behind "Export to Blender": a preset (or the current view) resolved to the full settings it stands for, and the
// name of the look. Pure (no DOM, no app). A preset is a partial xray-params/1 document (presets/model.ts); applying one in
// the viewer resets the sections it touches and sets its keys (presets/engine.ts). resolveStyle does the same on plain data,
// so the exporter works headless (the `xray` CLI) and for a preset that is not applied.

import { defaultSection } from '../section/config';
import type { SectionConfig } from '../section/config';
import { defaultImaging } from '../imaging/config';
import type { ImagingConfig } from '../imaging/config';
import { defaultViewModes } from '../viewModes/config';
import type { ViewModesConfig } from '../viewModes/config';
import { DEFAULT_POST } from '../cinematic/post';
import type { PostSettings } from '../cinematic/post';
import { DEFAULT_DRESSING } from '../cinematic/dressing';
import type { DressingSettings } from '../cinematic/dressing';
import { defaultConfig } from '../plugins/cinematic';
import type { CinematicConfig } from '../plugins/cinematic';
import { DEFAULT_CLASSIFICATION, DEFAULT_SIGHTLINES } from '../types';
import type { ClassStyles, SightlineSettings } from '../types';
import { touchedSections } from '../presets/engine';
import { defaultTiers } from '../controller';
import type { Preset } from '../presets/model';
import { SEE_THROUGH_DEFAULTS } from '../model/seeThrough';
import type { SeeThroughConfig } from '../model/seeThrough';

export type Look = 'solid' | 'ghost' | 'radiograph' | 'mri' | 'glow' | 'cutaway' | 'seethrough';

/** Everything of a look that the Blender script maps. */
export interface StyleDoc {
  xray: boolean;
  farMode: 'opaque' | 'hidden';
  tiersMode: boolean;
  tiers: string[][];
  sightlines: SightlineSettings;
  display: { edgeAlpha: number; ghostDesaturate: number; inFront: boolean };
  viewModes: ViewModesConfig;
  imaging: ImagingConfig;
  section: SectionConfig;
  clearance: { enabled: boolean; tight: number; max: number };
  cinematic: CinematicConfig;
  post: PostSettings;
  dressing: DressingSettings;
  classStyles: ClassStyles;
  focusClasses: string[];
  ctxClasses: string[];
  /** The See-through mode (model/seeThrough.ts): which elements it ghosts, and how far. */
  seeThrough: SeeThroughConfig;
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

/** The factory look: what a preset with base `defaults` starts from. */
export function defaultStyleDoc(): StyleDoc {
  return {
    xray: true,
    farMode: 'opaque',
    tiersMode: false,
    tiers: defaultTiers(DEFAULT_CLASSIFICATION.focusClasses),
    sightlines: { ...DEFAULT_SIGHTLINES },
    display: { edgeAlpha: 0.8, ghostDesaturate: 0.8, inFront: true },
    viewModes: defaultViewModes(),
    imaging: defaultImaging(),
    section: defaultSection(),
    clearance: { enabled: false, tight: 0.05, max: 0.5 },
    cinematic: defaultConfig(),
    post: { ...DEFAULT_POST },
    dressing: { ...DEFAULT_DRESSING },
    classStyles: {},
    focusClasses: [...DEFAULT_CLASSIFICATION.focusClasses],
    ctxClasses: [...DEFAULT_CLASSIFICATION.ctxClasses],
    seeThrough: { ...SEE_THROUGH_DEFAULTS },
  };
}

/** Merge `src` into `dst` key by key; arrays and scalars replace, objects merge. Keys `dst` does not have are ignored (except for record sections). */
function mergeInto(dst: Record<string, unknown>, src: Record<string, unknown>, open: boolean): void {
  for (const [k, v] of Object.entries(src)) {
    if (v === undefined) continue;
    if (isObj(v) && Object.keys(v).length === 0) continue; // an empty object is a "touched" marker
    const cur = dst[k];
    if (isObj(v) && isObj(cur)) mergeInto(cur, v, open);
    else if (open || k in dst) dst[k] = clone(v);
  }
}

/**
 * `doc`: the live parameters (collectParams) when there are any, else the factory look. `preset`: layered on top the way applyPreset does it
 * (base `defaults` resets the touched sections first; the cinematic section only the keys the preset names).
 */
export function resolveStyle(opts: { preset?: Preset | null; current?: Record<string, unknown> | null; post?: Partial<PostSettings> | null; dressing?: Partial<DressingSettings> | null; clearanceEnabled?: boolean | null } = {}): StyleDoc {
  const out = defaultStyleDoc();
  const rec = out as unknown as Record<string, unknown>;
  const cur = opts.current;
  if (cur) {
    const c = isObj(cur['classification']) ? cur['classification'] : null;
    mergeInto(rec, { ...cur, classification: undefined, classStyles: undefined } as Record<string, unknown>, false);
    if (isObj(cur['classStyles'])) out.classStyles = clone(cur['classStyles']) as ClassStyles;
    if (c && Array.isArray(c['focusClasses'])) out.focusClasses = (c['focusClasses'] as unknown[]).filter((x): x is string => typeof x === 'string');
    if (c && Array.isArray(c['ctxClasses'])) out.ctxClasses = (c['ctxClasses'] as unknown[]).filter((x): x is string => typeof x === 'string');
  }
  if (opts.post) mergeInto(rec['post'] as Record<string, unknown>, opts.post as Record<string, unknown>, false);
  if (opts.dressing) mergeInto(rec['dressing'] as Record<string, unknown>, opts.dressing as Record<string, unknown>, false);
  if (typeof opts.clearanceEnabled === 'boolean') out.clearance.enabled = opts.clearanceEnabled;
  const p = opts.preset;
  if (p) {
    const factory = defaultStyleDoc() as unknown as Record<string, unknown>;
    if (p.base === 'defaults') {
      for (const k of touchedSections(p.params)) {
        if (k === 'cinematic' && isObj(p.params[k])) {
          const f = factory['cinematic'] as Record<string, unknown>;
          const c = rec['cinematic'] as Record<string, unknown>;
          for (const sub of Object.keys(p.params[k] as object)) if (f[sub] !== undefined) c[sub] = clone(f[sub]);
        } else if (factory[k] !== undefined) rec[k] = clone(factory[k]);
      }
      if (touchedSections(p.params).includes('clearance')) out.clearance.enabled = false;
    }
    const params = clone(p.params);
    delete params['schema'];
    const clr = params['clearance'];
    if (isObj(clr) && typeof clr['enabled'] === 'boolean') {
      out.clearance.enabled = clr['enabled'];
      delete clr['enabled'];
    }
    mergeInto(rec, params, false);
  }
  return out;
}

/** The name of the look: what the top bar would call it. */
export function lookOf(d: StyleDoc): Look {
  if (d.imaging.style === 'mri') return 'mri';
  if (d.imaging.style === 'radiograph') return 'radiograph';
  // See-through ghosts whether x-ray is on or off; glow and cutaway keep their name when they are on as well
  if (!d.xray) return d.seeThrough.enabled ? 'seethrough' : 'solid';
  if (d.cinematic.bloom || d.cinematic.edgeGlow) return 'glow';
  if (d.viewModes.behind.enabled || d.viewModes.peel.enabled || d.section.box.enabled || d.section.plane.enabled) return 'cutaway';
  return d.seeThrough.enabled ? 'seethrough' : 'ghost';
}

export const LOOK_LABEL: Record<Look, string> = { solid: 'Solid', ghost: 'Ghost', radiograph: 'Radiograph', mri: 'MRI slice', glow: 'Glow', cutaway: 'Cutaway', seethrough: 'See-through' };
