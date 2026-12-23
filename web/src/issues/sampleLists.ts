// The sample field-issue lists that ship with the viewer (public/samples/*.csv, made by tools/make_sample_issue_lists.py). The Import issues
// dialog offers them in a "Sample lists" picker. The single-file build embeds them gzip-compressed as `window.__xrayEmbeddedSamples`; the served
// app fetches them from `/samples/`.
//
// HOOK for the owner of `issues/importUi.ts` (plugins/fieldIssues.ts): list `SAMPLE_ISSUE_LISTS` (those with `model` equal to the open sample's
// name first, or all of them) in a "Sample lists" select; on pick call `loadSampleIssueList(id)` and hand the result to the same path as a
// dropped file: `{ name, bytes }` is the shape of `OpFileRef` resolved by `IoPort.read` (`ops/types.ts`).
// No DOM at import.

import { typeText } from './typeWords';

export interface SampleIssueList {
  id: string;
  label: string;
  /** The sample project (a `name` of SAMPLE_PROJECTS) the list is written for. */
  model: string;
  /** File name under public/samples. */
  file: string;
  rows: number;
  description: string;
}

export const SAMPLE_ISSUE_LISTS: readonly SampleIssueList[] = [
  {
    id: 'process-plant-punch', label: 'Process plant: punch, RFI, inspection and work-order list', model: 'process-plant', file: 'process-plant-punch.csv', rows: 81,
    description: 'Tags of the real equipment, valves, instruments, lines, column platforms, pipe rack decks and the compressor shelter, on four levels; twelve rows have only x, y, z; two tags are not in the model on purpose.',
  },
  {
    id: 'process-plant-punch-json', label: 'Process plant: the same list as JSON (xray-issue-import/1)', model: 'process-plant', file: 'process-plant-punch.json', rows: 81,
    description: 'The punch list in the published JSON format: canonical keys, properties under props.Field. Checked against the schema on import.',
  },
  {
    id: 'fzk-haus-punch', label: 'FZK-Haus: punch, inspection, RFI and work-order list (JSON)', model: 'fzk-haus', file: 'fzk-haus-punch.json', rows: 28,
    description: 'Doors, windows, walls, the spiral stair, slabs and the roof, anchored by GlobalId, on the ground floor and the upper floor with attic; four rows have only x, y, z.',
  },
  {
    id: 'fzk-rfi', label: 'FZK-Haus: RFI log (xray-issue-import/2)', model: 'fzk-haus', file: 'fzk-rfi.json', rows: 4,
    description: 'Four RFIs of a sample RFI system: typed, unit and private properties, record and drawing links, a link to a punch item. Import with fzk-punch.json and fzk-workorders.csv to follow the links.',
  },
  {
    id: 'fzk-punch', label: 'FZK-Haus: punch list (xray-issue-import/2)', model: 'fzk-haus', file: 'fzk-punch.json', rows: 5,
    description: 'Five punch items of a sample quality system, with cost and warranty properties and links to the RFI and the work order. The file lists every item of its source: import it twice to see an item flagged not-in-source.',
  },
  {
    id: 'fzk-mixed', label: 'FZK-Haus: RFI, punch and inspection in one list (xray-issue-import/2)', model: 'fzk-haus', file: 'fzk-mixed.json', rows: 12,
    description: 'Twelve issues from three systems in one file: each issue names its source, the RFI source has a record link template and the punch source lists every item (complete).',
  },
  {
    id: 'fzk-workorders', label: 'FZK-Haus: work orders (CSV with typed headers)', model: 'fzk-haus', file: 'fzk-workorders.csv', rows: 4,
    description: 'Four work orders as a CSV: wo.Hours [number h], wo.Cost [number EUR], a private rate, a document link and issue.Closes to a punch item.',
  },
  {
    id: 'bridge-inspection', label: 'Bridge: inspection list by chainage and part', model: 'linear-bridge', file: 'bridge-inspection.csv', rows: 20,
    description: 'Twenty findings with chainage, bridge part and the girder, pier or slab they are on.',
  },
];

/** What the picker offers: only the lists written for the loaded sample model, or, for any other model, all of them with their model's name. */
export function pickerLists(modelName: string): Array<{ id: string; text: string; description: string }> {
  const own = SAMPLE_ISSUE_LISTS.filter((l) => l.model === modelName);
  return (own.length ? own : SAMPLE_ISSUE_LISTS).map((l) => ({ id: l.id, text: own.length ? `${typeText(l.label)} (${l.rows} rows)` : `${typeText(l.label)} (${l.rows} rows, for ${l.model})`, description: typeText(l.description) }));
}

/** The sample issue set written for a sample project: the JSON list (what "Load sample issues" and `issues.loadSample` add), else the first list; null for a model without one. */
export function sampleSetFor(modelName: string): SampleIssueList | null {
  const own = SAMPLE_ISSUE_LISTS.filter((l) => l.model === modelName);
  return own.find((l) => l.file.endsWith('.json')) ?? own[0] ?? null;
}

declare global {
  interface Window {
    /** Single-file bundles: sample list file name -> gzip-compressed bytes (base64). */
    __xrayEmbeddedSamples?: Record<string, string>;
  }
}

async function inflate(base64: string): Promise<Uint8Array> {
  const bin = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
  const stream = new Blob([bin]).stream().pipeThrough(new DecompressionStream('gzip'));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

/** The list with this id, as a file the importer reads: embedded in a single file, else fetched. Null for an unknown id or a failed fetch. */
export async function loadSampleIssueList(id: string, f: typeof fetch = (...a) => fetch(...a)): Promise<{ name: string; bytes: Uint8Array } | null> {
  const list = SAMPLE_ISSUE_LISTS.find((l) => l.id === id);
  if (!list) return null;
  const embedded = typeof window !== 'undefined' ? window.__xrayEmbeddedSamples?.[list.file] : undefined;
  if (embedded) return { name: list.file, bytes: await inflate(embedded) };
  try {
    const r = await f(`/samples/${list.file}`);
    return r.ok ? { name: list.file, bytes: new Uint8Array(await r.arrayBuffer()) } : null;
  } catch {
    return null;
  }
}
