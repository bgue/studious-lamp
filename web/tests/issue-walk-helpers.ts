// Fake issues for the tests of issue rounds in scripts: topics on a line and a grid, the real Issues table and filter behind them.
import { applyFilter } from '../src/issues/fieldFilter';
import { issueTable } from '../src/issues/issueTable';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { IssueRef, IssueSource } from '../src/issues/walkMath';
import { topic } from './field-helpers-a';

export interface Spec { type: string; status: string; priority?: string; x: number | null; y: number | null; title?: string; level?: string }

/** One topic per spec, numbered 1.. in order. A null x gives an issue without a pin. */
export function fakeTopics(specs: readonly Spec[]): FieldTopic[] {
  return specs.map((s, i) => topic(
    { topicType: s.type, topicStatus: s.status, title: s.title ?? `Issue ${i + 1}`, pinNumber: i + 1, ...(s.priority ? { priority: s.priority } : {}), ...(s.x !== null ? { pin: { position: [s.x, s.y ?? 0, 0] as [number, number, number] } } : {}) },
    { level: { name: s.level ?? 'Ground', elevation: 0, source: 'manual' }, psets: { Field: { Crew: `C${i + 1}` } } },
  ));
}

export function issueSourceOf(topics: readonly FieldTopic[], start: [number, number] | null = [0, 0]): IssueSource {
  const table = issueTable(topics, null);
  return {
    list: () => topics.map((t): IssueRef => ({ guid: t.guid, number: t.pinNumber ?? 0, title: t.title, type: t.topicType, status: t.topicStatus, priority: t.priority ?? '', level: t.field?.level?.name ?? '', elevation: t.field?.level?.elevation ?? null, x: t.pin?.position[0] ?? null, y: t.pin?.position[1] ?? null, z: t.pin?.position[2] ?? null })),
    filter: (q) => { const r = applyFilter(table, q); return { guids: r.guids, ...(r.error ? { error: r.error.message } : {}) }; },
    field: (g, col) => { const i = topics.findIndex((t) => t.guid === g); const a = table.accessor(col); return i < 0 || !a ? null : a(i); },
    start: () => start,
  };
}

/** Twelve issues: inspections and punch items on a line east of the origin, some In progress, one without a pin. */
export const DEMO: readonly Spec[] = [
  { type: 'Inspection', status: 'Open', priority: 'Low', x: 40, y: 0 },
  { type: 'Inspection', status: 'In progress', priority: 'High', x: 10, y: 0 },
  { type: 'Punch', status: 'Open', priority: 'High', x: 20, y: 5 },
  { type: 'Inspection', status: 'In progress', priority: 'Medium', x: 25, y: 0 },
  { type: 'Punch', status: 'Closed', priority: 'Low', x: 5, y: 5 },
  { type: 'Inspection', status: 'Open', priority: 'High', x: 60, y: 0 },
  { type: 'RFI', status: 'Open', priority: 'Medium', x: null, y: null },
];

export const demoSource = (start: [number, number] | null = [0, 0]): { topics: FieldTopic[]; source: IssueSource } => {
  const topics = fakeTopics(DEMO);
  return { topics, source: issueSourceOf(topics, start) };
};
