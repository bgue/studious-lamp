// Types of the activity ledger (format `xray-activity-ledger/1`, docs/design/activity-ledger.md). No DOM.

export const LEDGER_SCHEMA = 'xray-activity-ledger/1';
export const LEDGER_EXT = '.xray-ledger.jsonl';

export const LEDGER_KINDS = [
  'model.load', 'model.add', 'model.remove',
  'settings.change',
  'classify.run', 'facets.run',
  'review.confirm', 'review.correct', 'review.candidate', 'review.unsure', 'review.revert', 'review.commit', 'review.import',
  'cleanup.apply', 'cleanup.revert',
  'selection.set.save', 'issue.create', 'issue.update', 'issue.import', 'issue.bulkCreate', 'view.save',
  'fourd.link', 'fourd.plan',
  'save.ifc', 'export.cleaned-ifc', 'export.manifest', 'export.concrete', 'import.rebar-mapping',
  'replay', 'op.run',
] as const;
export type LedgerKind = (typeof LEDGER_KINDS)[number];

/** The kinds that the "classification events only" export keeps. */
export const CLASSIFICATION_KINDS: ReadonlySet<LedgerKind> = new Set<LedgerKind>([
  'model.load', 'model.add', 'model.remove', 'classify.run', 'facets.run',
  'review.confirm', 'review.correct', 'review.candidate', 'review.unsure', 'review.revert', 'review.commit', 'review.import',
]);

/** Kinds whose result depends on the configuration: the recorder adds `data.configHash` (sha256 of the resolved configuration, src/config) to them. */
export const CONFIG_KINDS: ReadonlySet<LedgerKind> = new Set<LedgerKind>([
  'classify.run', 'facets.run', 'save.ifc', 'export.cleaned-ifc', 'export.manifest', 'export.concrete', 'import.rebar-mapping',
]);

/** Kinds that are never dropped by the cap (decisions, runs, saves, model changes). Everything else may thin out, oldest settings first. */
export const KEEP_KINDS: ReadonlySet<LedgerKind> = new Set<LedgerKind>(LEDGER_KINDS.filter((k) => k !== 'settings.change'));

export interface ModelSetEntry {
  file: string;
  sha256: string;
  bytes: number;
  schema: string;
  elements: number;
}

export interface LedgerHeader {
  schema: typeof LEDGER_SCHEMA;
  created: string;
  viewer: { version: string; release: number | null; commit: string | null };
  modelSet: ModelSetEntry[];
  /** The model set's id: the sha256 of the sorted file hashes. */
  modelSetId: string;
  settings: { params: Record<string, unknown>; classify: Record<string, unknown> };
  /** sha256 of the resolved configuration at the start (src/config `configHash`); null when none was known. */
  configHash: string | null;
  /** The resolved configuration at the start (no secrets: the config core strips them). Re-derive mode takes its settings from here. */
  config?: Record<string, unknown>;
  /** Set when the export is not the whole session. */
  filter?: { kind: 'classification' | 'range'; from?: string; to?: string; dropped: number };
}

export interface LedgerEvent {
  /** Counts from 1 in a written ledger. In memory the number is the position. */
  seq: number;
  /** ISO time. */
  t: string;
  kind: LedgerKind;
  target?: { gid: string; file?: string };
  /** The element signature the decision store uses for staleness, as a short string (see `encodeSig`). */
  sig?: string;
  data?: Record<string, unknown>;
  /** sha256 of the previous line (the header line for the first event). */
  prev?: string;
}

/** What a caller of the recorder passes. */
export interface EventInput {
  kind: LedgerKind;
  target?: { gid: string; file?: string };
  sig?: string;
  data?: Record<string, unknown>;
  t?: string;
}

export interface ChainResult {
  text: string;
  /** Events written (without the header). */
  count: number;
  /** sha256 of the last line (the head of the chain); of the header line when there are no events. */
  head: string;
  lines: number;
}

export interface VerifyResult {
  ok: boolean;
  /** Event lines read (header excluded). */
  events: number;
  head: string;
  /** The first bad line, 1-based (the header is line 1), and what is wrong. */
  badLine?: number;
  problem?: string;
  header?: LedgerHeader;
}
