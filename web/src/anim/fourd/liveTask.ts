// The schedule that plays right now, for the HUD: label fields `activity`, `percent` and `finish` read the activity an element is
// in at the current plan time. The viewer host sets it while a schedule4d cue runs and clears it at the end.

export interface LiveSchedule {
  taskInfo(modelId: number): { code: string; name: string; percent: number; finish: number } | null;
  /** Change the look of the running film (the script's `inactive` and `temporary works` statements, the viewer's quick controls). */
  /** The look now (inactive percent, temporary works mode and opacity). */
  readonly look?: { inactive: number; temp: 'off' | 'on' | 'alpha'; tempOpacity: number };
  setInactive?(percent: number): void;
  setTempWorks?(mode: 'off' | 'on' | 'alpha', opacity?: number): void;
}

let live: LiveSchedule | null = null;
export function setLiveSchedule(s: LiveSchedule | null): void {
  live = s;
}
export function getLiveSchedule(): LiveSchedule | null {
  return live;
}
