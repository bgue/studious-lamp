// Site progress in the 4D tab (no DOM): the records of this model and schedule, "Apply site progress", adding, undoing and removing records,
// the `.progress.json` export and import, and what the overlay did (src/schedule/progress.ts). The records live in IndexedDB per model and
// schedule file (progressStore.ts). The schedule controller applies them when it builds the plan and the report; this class tells it when
// they changed (`host.changed`). Tested in tests/map4d-progress.test.ts.

import type { FourDLinks, Schedule } from '../schedule/types';
import { applyProgress, mergeRecords, parseProgress, readRecord, serializeProgress, summarizeOverlay } from '../schedule/progress';
import type { OverlayResult, ProgressRecord, ProgressState } from '../schedule/progress';
import { ProgressStore } from './progressStore';

export interface ProgressHost {
  schedule(): Schedule | null;
  links(): FourDLinks | null;
  /** Identity key of the model, or null before one is open. */
  modelKey(): string | null;
  modelName(): string;
  elementName(globalId: string): string | undefined;
  /** GlobalIds of the elements selected in 3D. */
  selection(): string[];
  /** Records or the switch changed: build the plan and the report again. */
  changed(): void;
}

export interface MarkInput {
  state: ProgressState;
  percent?: number;
  /** ISO day; default today. */
  date?: string;
  note?: string;
  by?: string;
  /** An activity code, or absent: the elements selected in 3D. */
  activity?: string;
}

export const MAX_ELEMENT_RECORDS = 5000;

const today = (now = new Date()): string => `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;

export class ProgressController {
  records: ProgressRecord[] = [];
  /** The user's switch; undefined: on when there are records. */
  private applyChoice: boolean | undefined;
  private loadedKey: string | null = null;
  private token = 0;
  persistent = false;
  private cache: { key: string; schedule: Schedule | null; links: FourDLinks | null; records: ProgressRecord[]; result: OverlayResult } | null = null;

  constructor(private readonly host: ProgressHost, readonly store = new ProgressStore(), private readonly now: () => Date = () => new Date()) {}

  today(): string { return today(this.now()); }

  /** Key of the records: model and schedule file. */
  key(): string | null {
    const m = this.host.modelKey();
    const s = this.host.schedule();
    return m && s ? `${m}|${s.sourceHash}` : null;
  }

  /** Load the records of the current model and schedule when they are not loaded (call before reading). Resolves when they are there. */
  async sync(): Promise<void> {
    const k = this.key();
    if (k === this.loadedKey) return;
    const my = ++this.token;
    this.loadedKey = k;
    this.records = []; this.applyChoice = undefined;
    if (!k) return;
    const rec = await this.store.get(k);
    if (my !== this.token) return;
    this.persistent = this.store.persistent;
    if (rec) { this.records = mergeRecords(rec.records); this.applyChoice = rec.apply; }
    this.host.changed();
  }

  /** Cheap check the schedule controller runs in buildPlan: starts a load when the key changed (the plan is rebuilt when it arrives). */
  private touch(): void { if (this.key() !== this.loadedKey) void this.sync(); }

  get applying(): boolean { return this.applyChoice ?? this.records.length > 0; }

  setApplying(on: boolean): void { this.applyChoice = on; this.save(); this.host.changed(); }

  /** The records the plan and the report take: all of them when "Apply site progress" is on, else none. */
  active(): ProgressRecord[] | undefined {
    this.touch();
    return this.applying && this.records.length ? this.records : undefined;
  }

  /** What the overlay does with the records now (also with the switch off, to say what it would do). */
  overlay(): OverlayResult | null {
    const s = this.host.schedule();
    const k = this.key();
    if (!s || !k || !this.records.length) return null;
    const c = this.cache;
    if (c && c.key === k && c.schedule === s && c.links === this.host.links() && c.records === this.records) return c.result;
    const result = applyProgress(s, this.host.links(), this.records);
    this.cache = { key: k, schedule: s, links: this.host.links(), records: this.records, result };
    return result;
  }

  summary(): string { const o = this.overlay(); return o ? summarizeOverlay(o) : 'No site progress yet.'; }

  private save(): void {
    const k = this.key();
    if (!k) return;
    if (!this.records.length && this.applyChoice === undefined) { void this.store.delete(k); return; }
    void this.store.put({ schema: 'xray-4d-progress/1', key: k, saved: this.now().toISOString(), ...(this.applyChoice !== undefined ? { apply: this.applyChoice } : {}), records: this.records });
  }

  private set(records: ProgressRecord[]): void {
    this.records = records;
    this.save();
    this.host.changed();
  }

  /** The activities a person can mark: the build activities of the schedule, those with accepted elements first. */
  activities(): Array<{ code: string; name: string; elements: number }> {
    const s = this.host.schedule();
    if (!s) return [];
    const n = new Map<string, number>();
    for (const l of this.host.links()?.links ?? []) if (l.status === 'accepted' && l.role === 'build') n.set(l.activity, (n.get(l.activity) ?? 0) + l.elements.length);
    return s.tasks.filter((t) => t.type === 'task' || t.type === 'resource').map((t) => ({ code: t.code, name: t.name, elements: n.get(t.code) ?? 0 })).sort((a, b) => (b.elements > 0 ? 1 : 0) - (a.elements > 0 ? 1 : 0) || a.code.localeCompare(b.code, undefined, { numeric: true }));
  }

  /** Mark the selected elements or an activity. */
  mark(input: MarkInput): { ok: boolean; message: string; added: number } {
    const k = this.key();
    if (!k) return { ok: false, message: 'Open a model and a schedule first.', added: 0 };
    const date = input.date ?? this.today();
    const at = this.now().toISOString();
    const by = input.by?.trim();
    const base = { state: input.state, ...(input.state === 'percent' ? { percent: input.percent } : {}), date, ...(input.note?.trim() ? { note: input.note } : {}), ...(by ? { by } : {}), recordedAt: at, origin: 'viewer' as const };
    const raws: unknown[] = [];
    if (input.activity) {
      const t = this.host.schedule()!.tasks.find((x) => x.code === input.activity);
      if (!t) return { ok: false, message: `Activity ${input.activity} is not in the schedule.`, added: 0 };
      raws.push({ ...base, target: { kind: 'activity', id: t.code }, label: t.name });
    } else {
      const sel = this.host.selection();
      if (!sel.length) return { ok: false, message: 'Select elements in 3D, or pick an activity.', added: 0 };
      if (sel.length > MAX_ELEMENT_RECORDS) return { ok: false, message: `${sel.length} elements are selected; mark at most ${MAX_ELEMENT_RECORDS} at once.`, added: 0 };
      for (const g of sel) raws.push({ ...base, target: { kind: 'element', id: g }, ...(this.host.elementName(g) ? { label: this.host.elementName(g) } : {}) });
    }
    const made: ProgressRecord[] = [];
    for (const [i, raw] of raws.entries()) {
      const r = readRecord({ ...(raw as object), id: `v-${at}-${i}-${Math.random().toString(36).slice(2, 8)}` }, this.now());
      if ('problem' in r) return { ok: false, message: r.problem, added: 0 };
      made.push(r.record);
    }
    this.set(mergeRecords(this.records, made));
    return { ok: true, message: input.activity ? `Marked ${input.activity}.` : `Marked ${made.length} element${made.length === 1 ? '' : 's'}.`, added: made.length };
  }

  remove(id: string): boolean {
    if (!this.records.some((r) => r.id === id)) return false;
    this.set(this.records.filter((r) => r.id !== id));
    return true;
  }

  /** The last record made, taken back. */
  undo(): ProgressRecord | null {
    const last = [...this.records].sort((a, b) => (a.recordedAt < b.recordedAt ? 1 : a.recordedAt > b.recordedAt ? -1 : 0))[0];
    if (!last) return null;
    // everything made in the same marking (same time) goes together
    this.set(this.records.filter((r) => r.recordedAt !== last.recordedAt));
    return last;
  }

  clear(): void { this.set([]); }

  // ------------------------------------------------------------ the file

  fileName(now = this.now()): string {
    const name = this.host.modelName().replace(/\.[a-z0-9]+$/i, '').replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '') || 'model';
    return `${name}-site-progress-${today(now)}.progress.json`;
  }

  exportText(): string {
    const s = this.host.schedule();
    return serializeProgress(this.records, {
      model: { name: this.host.modelName(), ...(this.host.modelKey() ? { identityKey: this.host.modelKey()! } : {}) },
      ...(s ? { schedule: { project: s.project.shortName, sourceHash: s.sourceHash, ...(s.project.dataDate ? { dataDate: s.project.dataDate } : {}) } } : {}),
    }, this.now());
  }

  /** Merge a `.progress.json` into the records. */
  importText(text: string, name = 'file'): { ok: boolean; message: string; added: number } {
    if (!this.key()) return { ok: false, message: 'Open a model and a schedule first.', added: 0 };
    let parsed;
    try { parsed = parseProgress(text); } catch (e) { return { ok: false, message: `${name}: ${e instanceof Error ? e.message : String(e)}`, added: 0 }; }
    const s = this.host.schedule()!;
    const other = parsed.file.schedule?.sourceHash && parsed.file.schedule.sourceHash !== s.sourceHash;
    const before = new Set(this.records.map((r) => r.id));
    const merged = mergeRecords(this.records, parsed.file.records);
    const added = merged.filter((r) => !before.has(r.id)).length;
    if (merged.length !== this.records.length || added) this.set(merged);
    if (this.applyChoice === false && added) this.applyChoice = true;
    const bits = [`${name}: ${added} new record${added === 1 ? '' : 's'} of ${parsed.file.records.length}`];
    if (parsed.problems.length) bits.push(`${parsed.problems.length} left out (${parsed.problems[0]})`);
    if (other) bits.push('made for another schedule file; activities not in this one are listed as conflicts');
    return { ok: true, message: `${bits.join('; ')}.`, added };
  }
}
