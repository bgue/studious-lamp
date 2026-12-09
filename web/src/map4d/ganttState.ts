// The state of the interactive Gantt panel (src/map4d/ganttPanel.ts) that a viewer keeps: shown or closed, collapsed to its header or
// expanded, and its height. A per-viewer convenience in localStorage (never in a share link or the 4D configuration); the film reads the
// collapsed flag when a recording starts (`ganttStartCue`). Pure parts are tested (tests/gantt-state.test.ts).

import { readStoredFields, writeStoredFields } from '../settings/stored';
import type { Cue } from '../anim/score';
import type { FourDPlan } from '../schedule/types';

/** Kept as the settings fourd.gantt.shown, .collapsed and .height. */
export const GANTT_FIELDS = { shown: 'fourd.gantt.shown', collapsed: 'fourd.gantt.collapsed', height: 'fourd.gantt.height' } as const;
export const GANTT_MIN_H = 96;
export const GANTT_DEFAULT_H = 250;
export const GANTT_PHONE_H = 170;
export const GANTT_HEAD_H = 30;
export const PHONE_QUERY = '(max-width: 700px)';

export interface GanttViewState {
  /** The panel is on screen (the viewer has not closed it). */
  shown: boolean;
  /** Only the header bar shows. */
  collapsed: boolean;
  /** Height of the expanded panel in px; null: the default of the screen size. */
  height: number | null;
}

export const defaultState = (): GanttViewState => ({ shown: true, collapsed: false, height: null });

/** The stored state; anything wrong falls back to the defaults. */
export function parseState(raw: string | null): GanttViewState {
  const out = defaultState();
  try {
    const v = JSON.parse(raw ?? 'null') as Partial<GanttViewState> | null;
    if (v && typeof v.shown === 'boolean') out.shown = v.shown;
    if (v && typeof v.collapsed === 'boolean') out.collapsed = v.collapsed;
    if (v && typeof v.height === 'number' && Number.isFinite(v.height)) out.height = Math.round(v.height);
  } catch { /* corrupt: defaults */ }
  return out;
}

/** The height to use: the stored one, else the default of the screen, kept between the minimum and `maxH` (the part of the stage the panel may take). */
export function panelHeight(s: GanttViewState, phone: boolean, maxH: number): number {
  const want = s.height ?? (phone ? GANTT_PHONE_H : GANTT_DEFAULT_H);
  return Math.max(Math.min(GANTT_MIN_H, maxH), Math.min(maxH, want));
}

/** The largest height the panel may take on a stage of `stageH` px: 70 %, and always 120 px of 3D view. */
export const maxPanelHeight = (stageH: number): number => Math.max(GANTT_MIN_H, Math.min(stageH * 0.7, stageH - 120 - GANTT_HEAD_H));

let memory: GanttViewState | null = null;
const listeners = new Set<() => void>();


/** The shared state of this page (read once from localStorage). */
export function ganttState(): GanttViewState {
  if (!memory) memory = parseState(JSON.stringify(readStoredFields(GANTT_FIELDS)));
  return memory;
}

export function setGanttState(patch: Partial<GanttViewState>, persist = true): void {
  memory = { ...ganttState(), ...patch };
  if (persist) writeStoredFields(GANTT_FIELDS, memory as unknown as Record<string, unknown>); // a private window: kept for this page only
  for (const l of [...listeners]) l();
}

export function onGanttState(cb: () => void): () => void { listeners.add(cb); return () => listeners.delete(cb); }

/** The cue that starts a film with the Gantt panel as the viewer's panel is (expanded or collapsed); null unless the film's style is `panel`. */
export function ganttStartCue(plan: FourDPlan): Cue | null {
  if (plan.style.gantt !== 'panel') return null;
  return { kind: 'gantt', at: 0, dur: 0, mode: ganttState().collapsed ? 'collapse' : 'expand' };
}

/** What decides whether the Gantt panel is on screen. */
export interface GanttVisibleInput {
  /** There is a plan with activities. */
  present: boolean;
  /** The viewer has not closed the panel (the remembered state). */
  shown: boolean;
  /** The 4D tab is the active tab of the right sidebar (a wide screen: and the sidebar is open). */
  tab4d: boolean;
  /** A 4D film is playing or being recorded. */
  film: boolean;
}

/**
 * The Gantt shows only with the 4D tab, in the state the viewer left it (expanded, collapsed, closed). A film that plays or is
 * recorded keeps it up whatever tab is open, so the chart can be watched while the film runs.
 */
export function ganttVisible(i: GanttVisibleInput): boolean {
  return i.present && i.shown && (i.tab4d || i.film);
}
