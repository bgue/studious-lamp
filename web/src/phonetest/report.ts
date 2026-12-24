// What the phone test found, as text that a person can read and send. Pure. It never holds a position, a picture or a name; it does say which
// browser and phone it was, because that is what the test is about.

export type State = 'ok' | 'part' | 'bad';
export interface Result { s: State; text: string }
export const STEPS = {
  keep: 'Keeps marks', photo: 'Photo', selfie: 'Selfie', compass: 'Compass', walk: 'Walk', way: 'Way back', file: 'File', send: 'Sending',
} as const;
export type Step = keyof typeof STEPS;
export const WORD: Record<State, string> = { ok: 'Works', part: 'Partly', bad: 'Problem' };
export interface Found { version: string; at: string; from: string; phone: string; page: string; results: Partial<Record<Step, Result>>; canSend: boolean }

export function reportText(f: Found): string {
  const lines = [`X-ray phone test, page v${f.version}, ${f.at}`, `Phone: ${f.phone}`, `Opened from: ${f.from || 'not said'}`, `Page: ${f.page}`, ''];
  for (const k of Object.keys(STEPS) as Step[]) {
    if (k === 'send' && !f.canSend) continue;
    const r = f.results[k];
    lines.push(`${STEPS[k]}: ${r ? `${WORD[r.s]}. ${r.text}` : 'not tested'}`);
  }
  return `${lines.join('\n')}\n\nNo position, picture or name is in this report.\n`;
}
