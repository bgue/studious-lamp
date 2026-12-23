// A chosen plan to pages: one job of issues.overheadBatch for each walk, a long one in lists of about ten. The order of the plan is given to the page
// (dispatchOrder = given). The issues are compared with today's: one that is closed or gone since is left off, one that moved is told. Pure; tested in
// tests/dispatch-pages.test.ts.

import type { FieldTopic } from '../issues/fieldTypes';
import { isClosedStatus } from '../issues/issueTable';
import { levelNameOf } from '../issues/issueSubset';
import { issueKey } from '../issues/overheadSince';
import { priorityRank } from '../issues/priorityRank';
import type { SceneModel } from '../types';
import type { Problem } from './types';

export interface PageJob {
  name: string; title: string; fileName: string; ids: string[]; dispatch: string; dispatchOrder: 'given'; region?: string; format: 'html'; look: string; gps?: boolean; updates?: boolean; photos?: boolean;
}
export interface PageList { slot: string; name: string; jobs: number }
export interface Pages { jobs: PageJob[]; lists: PageList[]; notes: string[] }
export interface PageOptions { listSize: number; gps: boolean; updates: boolean; photos?: boolean; look?: string }

/** Split a walk into lists of about `size`: even ones, never a last list of one or two. */
export function splitList<T>(all: readonly T[], size: number): T[][] {
  const n = Math.max(1, Math.round(all.length / Math.max(1, size)));
  const out: T[][] = [];
  for (let i = 0; i < n; i++) out.push(all.slice(Math.round((i * all.length) / n), Math.round(((i + 1) * all.length) / n)));
  return out.filter((l) => l.length);
}

const few = (l: readonly string[]): string => `${l.slice(0, 8).join(', ')}${l.length > 8 ? ` and ${l.length - 8} more` : ''}`;

export function pageJobs(p: Problem, routes: ReadonlyArray<{ slot: string; jobs: readonly string[] }>, topics: readonly FieldTopic[], scene: SceneModel | null, o: PageOptions): Pages {
  const byKey = new Map<string, FieldTopic>();
  for (const t of topics) { const k = issueKey(t); if (!byKey.has(k)) byKey.set(k, t); byKey.set(t.guid, t); }
  const jobs = new Map(p.jobs.map((j) => [j.id, j]));
  const places = new Map(p.locations.map((l) => [l.id, l]));
  const gone: string[] = [], closed: string[] = [], moved: string[] = [];
  const out: Pages = { jobs: [], lists: [], notes: [] };
  const storeys = new Set((scene?.storeys ?? []).map((s) => s.name));
  for (const r of routes) {
    const label = p.slots.find((s) => s.id === r.slot)?.label ?? r.slot;
    const list: FieldTopic[] = [];
    for (const id of r.jobs) {
      const j = jobs.get(id), t = byKey.get(id);
      const name = j?.number !== undefined ? `#${j.number}` : id;
      if (!t?.pin) { gone.push(name); continue; }
      if (isClosedStatus(t.topicStatus)) { closed.push(name); continue; }
      const at = j && places.get(j.location);
      if (at && Math.hypot(at.x - t.pin.position[0], at.y - t.pin.position[1]) > 1) moved.push(name);
      list.push(t);
    }
    if (!list.length) continue;
    const parts = splitList(list, o.listSize);
    parts.forEach((part, i) => {
      // the priority 1 jobs that lead the list are Do now and the rest If time; a list without them is a plain list
      let lead = 0;
      while (lead < part.length && priorityRank(part[lead]!.priority) === 1) lead++;
      const tasks = lead > 0 && !part.slice(lead).some((t) => priorityRank(t.priority) === 1) ? part.slice(0, lead) : part;
      const name = parts.length > 1 ? `${label}, list ${i + 1} of ${parts.length}` : label;
      const levels = [...new Set(part.map((t) => levelNameOf(t, scene) ?? ''))];
      out.lists.push({ slot: r.slot, name, jobs: part.length });
      out.jobs.push({
        name, fileName: '{model}-{job}', title: `${name}: ${part.length} job${part.length === 1 ? '' : 's'}`, ids: part.map((t) => t.guid), dispatch: `ids:${tasks.map((t) => t.guid).join(',')}`, dispatchOrder: 'given',
        ...(levels.length === 1 && storeys.has(levels[0]!) ? { region: `level:${levels[0]!}` } : {}), format: 'html', look: o.look ?? 'cutaway', ...(o.gps ? { gps: true } : {}), ...(o.updates ? { updates: true } : {}), ...(o.photos ? { photos: true } : {}),
      });
    });
  }
  if (closed.length) out.notes.push(`Closed since the plan was made, so left off: ${few(closed)}.`);
  if (gone.length) out.notes.push(`Not in the issues any more, so left off: ${few(gone)}.`);
  if (moved.length) out.notes.push(`Moved since the plan was made: ${few(moved)}. The order may no longer be the best.`);
  return out;
}
