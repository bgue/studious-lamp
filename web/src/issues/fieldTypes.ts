// Field issues: the shared contract (types only, no runtime code). Design: docs/design/field-issues.md.
// Every field-issues module compiles against this file; change it only together with the design document.
//
// Frames: `Vec3` is IFC project coordinates (metres, Z up) wherever a BcfPin uses it; "viewer" is said explicitly otherwise.

import type { BcfTopic, Vec3 } from '../bcf/model';
import type { Georef } from '../map/geo';
import type { IssueLocator } from './fieldLocation';
import type { IssueLocation } from '../partition/types';
import type { QueryTable } from '../query';
import type { ElementId, SceneModel } from '../types';

// ---------------------------------------------------------------- data on a topic

/** The four seeded topic types (added to the BCF TopicType list; the list stays open). */
export type SeedIssueType = 'RFI' | 'Punch' | 'Inspection' | 'Work order';

export type FieldValue = string | number | boolean;
/** Property sets of an issue: set name -> property name -> value. Queried as `<Set>.<Prop>`, like element properties. */
export type IssuePsets = Record<string, Record<string, FieldValue>>;

export type LevelSource = 'element' | 'z' | 'import' | 'manual';
export interface IssueLevel {
  /** Storey name as shown. A name from a file that matches no storey is kept as it is (`storeyGuid` absent). */
  name: string;
  /** GlobalId of the IfcBuildingStorey when the level is a storey of the model. */
  storeyGuid?: string;
  /** Storey elevation, metres, when known (sorting and the `levelElevation` column). */
  elevation?: number;
  /** `manual` is never overwritten by re-derivation or re-import. */
  source: LevelSource;
}

export type PlacedHow = 'tag' | 'tag+xyz' | 'xyz' | 'latlon' | 'manual' | 'none';
export type TagTier = 'exact' | 'loose' | 'zeros' | 'token';

/** How the pin of the topic was found. The pin itself is the existing `BcfTopic.pin`. */
export interface IssueAnchor {
  how: PlacedHow;
  /** The engineered tag as it came (trimmed). */
  tag?: string;
  /** The element property that matched: `Attr.Tag`, `name`, `<Pset>.<Prop>`. */
  property?: string;
  tier?: TagTier;
  /** GlobalIds of the candidates when the tag matched 2 or more elements and nothing chose between them (at most 8). */
  candidates?: string[];
}

/** Where a property or a link came from: an import (replaced as a whole by the next import of its source) or the user (stays). */
export type FieldOrigin = 'import' | 'user';
/** How the value of an imported property is shown (`url` is text shown as a link). */
export type PropMetaType = 'text' | 'number' | 'boolean' | 'date' | 'url' | 'person';
/** What an import knows of a property beside its value. Absent for a property the user made. */
export interface PropMeta {
  origin: FieldOrigin;
  type?: PropMetaType;
  /** Shown after a number; not converted. */
  unit?: string;
}
/** Property metadata of an issue: set name -> property name -> meta. */
export type IssuePropMeta = Record<string, Record<string, PropMeta>>;

/** A hyperlink of an issue: an https, http or mailto URL, or another issue by its dedupe key. Shown as a link only after the URL is parsed again (importLinks.safeHref). */
export interface IssueLink {
  /** Exactly one of `url` and `issue`. */
  url?: string;
  issue?: { source: string; externalId: string };
  label?: string;
  /** `record`, `document`, `photo`, `related`, `other` or any word. */
  kind: string;
  origin: FieldOrigin;
}

/** The viewer-only block of a topic (side file `field`, see section 2 of the design). */
export interface IssueField {
  /** Imported properties: unit, type and origin (v2 import). */
  propMeta?: IssuePropMeta;
  links?: IssueLink[];
  /** Set by a `complete` import when the issue is no longer in its source: the date of that import (ISO). */
  notInSource?: string;
  level?: IssueLevel;
  psets?: IssuePsets;
  /** Dedupe key of an import: `source` names the list (file or system), `externalId` the row in it. */
  source?: string;
  externalId?: string;
  anchor?: IssueAnchor;
  /** The place in the partition schemes other than the storey (`level` stays the storey authority). See partition/types.ts. */
  location?: IssueLocation;
}

/** A topic with the field block. Identical to BcfTopic once piece A has added `field` to it. */
export type FieldTopic = BcfTopic & { field?: IssueField };

// ---------------------------------------------------------------- templates (user-defined property sets)

export type FieldPropKind = 'text' | 'number' | 'boolean' | 'date' | 'choice' | 'person';
export interface FieldPropDef {
  name: string;
  kind: FieldPropKind;
  /** `choice`: the offered values (free text stays allowed). */
  options?: string[];
  default?: FieldValue;
  /** Never in the console, the ledger, a label or an exported file unless the user opts in. `person` props are private by default. */
  private?: boolean;
  /** Written as a BCF label `<name>=<value>` on export so other tools keep it. */
  label?: boolean;
  /** Default the value from this element column of the anchor (for example `XR_Trade.Code` for Specialty). */
  fromElement?: string;
}
export interface FieldTemplate {
  /** The set name, such as `Field`. */
  name: string;
  props: FieldPropDef[];
  /** Topic types the template is offered for first (empty: all). */
  types?: string[];
}
export interface FieldTemplateFile {
  format: 'xray-field-templates';
  version: 1;
  templates: FieldTemplate[];
}

// ---------------------------------------------------------------- issue sets, filter, colouring

/** A saved issue search set. Stored apart from element sets (`xray.issueSets.<model>`). */
export interface IssueSet {
  name: string;
  kind: 'issue-criteria';
  /** Same language as element criteria sets (src/query), over the IssueTable columns. */
  query: string;
  /** Topic guids found by the last evaluation. */
  guids: string[];
}

export type IssueColumnSource = 'core' | 'pset' | 'element';
export interface IssueColumn {
  name: string;
  source: IssueColumnSource;
  count: number;
}
/** Query view of the issues: one row per topic. Columns in section 6 of the design. */
export interface IssueTable extends QueryTable {
  readonly topics: readonly FieldTopic[];
  columns(): IssueColumn[];
  /** Distinct non-NULL values of a column with counts, most frequent first (filter chips, legend). */
  values(column: string, limit?: number): Array<{ value: FieldValue; count: number }>;
}

export interface IssueFilter {
  /** Column -> accepted values (OR inside a column, AND between columns). Compiled to query text by `filterQuery`. */
  pick: Record<string, FieldValue[]>;
  /** Extra hand-written query, ANDed. */
  query?: string;
  text?: string;
}
export type GroupBy = 'none' | 'type' | 'status' | 'level' | { column: string };
export interface IssueGroup {
  key: string;
  label: string;
  guids: string[];
}
export type ColourBy = 'type' | 'status' | 'level' | { column: string };
export interface LegendEntry {
  label: string;
  /** `#RRGGBB`. */
  colour: string;
  count: number;
  hidden: boolean;
}
export interface PinStyle {
  /** Topic guid -> colour; a guid that is absent is filtered out (its pin is hidden). */
  colours: ReadonlyMap<string, string>;
  legend: LegendEntry[];
}

// ---------------------------------------------------------------- import: rows and mapping

export type ImportFormat = 'csv' | 'json';
/** One row as read: header (or JSON key path such as `psets.Field.Specialty`) -> text. `row` is 1-based, the header is row 1. */
export interface RawRow {
  row: number;
  cells: Record<string, string>;
  /** Format 2: the properties and links of the row (a JSON `properties` and `links`, or the typed and link columns of a CSV). */
  props?: RawProp[];
  links?: RawLink[];
  /** Format 2 JSON: the declared source this issue names (declared spelling). Absent: the default source. A CSV row gives its source in the cell of the `source` column. */
  source?: string;
}
/** A property as the file gave it. `set` absent: the source name. */
export interface RawProp {
  set?: string;
  name: string;
  value: FieldValue;
  type?: PropMetaType;
  unit?: string;
  private?: boolean;
  /** Where in the file: the JSON pointer or the CSV column, for the report. */
  at: string;
}
export interface RawLink {
  url?: string;
  issue?: { source: string; externalId: string };
  label?: string;
  kind?: string;
  at: string;
}
export interface ParsedImport {
  format: ImportFormat;
  columns: string[];
  rows: RawRow[];
  /** Rows that could not be read at all. */
  errors: ImportError[];
  /** JSON only: what the document says about itself (format `xray-issue-import/1`). */
  meta?: ImportMeta;
}
/** The header of a JSON document that declares `format`, and the result of checking it against the schema. */
export interface ImportMeta {
  /** The document declares `format`; its keys are the canonical names. */
  declared: boolean;
  format?: string;
  sourceName?: string;
  frame?: 'ifc' | 'viewer';
  units?: LengthUnit;
  validation?: ImportValidation;
  /** Format 2: `source.recordUrl` and `source.complete`, and the informative `system` and `exported`. */
  version?: 1 | 2;
  recordUrl?: string;
  complete?: boolean;
  system?: string;
  exported?: string;
  /** Format 2: every declared source (`source`, then `sources`), only when the file declares more than one. Then `recordUrl` and `complete` above are not set: each source has its own. */
  sources?: SourceEntry[];
}
/** One declared source of a format 2 file. */
export interface SourceEntry {
  name: string;
  system?: string;
  exported?: string;
  recordUrl?: string;
  complete?: boolean;
}
export interface ImportValidation {
  format: string;
  /** Issues looked at, issues with at least one error (they are not imported), errors in all (document level ones too). */
  issues: number;
  invalid: number;
  errors: number;
}

export type ImportTarget =
  | 'ignore' | 'externalId' | 'title' | 'description' | 'type' | 'status' | 'priority' | 'dueDate' | 'labels'
  | 'level' | 'tag' | 'globalId' | 'upstreamId' | 'space' | 'source' | 'x' | 'y' | 'z' | 'lat' | 'lon' | 'elevation' | 'person'
  | { pset: string; prop: string };
export interface ColumnMapping {
  column: string;
  target: ImportTarget;
  /** 0 to 1: how sure the auto-detection is (header synonyms and a sample of the values). */
  confidence: number;
}
export type LengthUnit = 'm' | 'mm' | 'ft';
export interface ImportOptions {
  /** Names the list for dedupe. Default: the file name without extension. */
  source: string;
  mapping: ColumnMapping[];
  /** Frame of x, y, z: IFC project coordinates (default) or the viewer frame. */
  frame: 'ifc' | 'viewer';
  unit: LengthUnit;
  defaultType: string;
  /** The tag properties to anchor by, in priority order (confirmed by the user; empty: no tag anchoring). */
  tagProperties: string[];
  /** Tiers allowed for a match. Default: exact and loose. */
  tiers: TagTier[];
  /** Overwrite the status of an existing issue from the file (default false: status changed in the viewer wins). */
  updateStatus: boolean;
  /** Keep columns mapped to `person` (assignedTo). Default false: they are dropped. */
  keepPeople: boolean;
  /** Format 2: the link template of `source.recordUrl`; the dialog starts with the file's. */
  recordUrl?: string;
  /** Format 2: the file lists every issue of the source: the missing ones are flagged. */
  complete?: boolean;
  /** Format 2: with `complete`, close what the file no longer lists (default false: only flag). */
  closeMissing?: boolean;
  /** Format 2, several sources in one file: the record link and `complete` of each declared source. A source not named here uses `recordUrl` and `complete` above. */
  sources?: Array<{ name: string; system?: string; recordUrl?: string; complete?: boolean }>;
  /** Format 2: `source.system`, the name people know the system by; the record link says it. */
  system?: string;
}
export interface ImportError {
  row: number;
  column?: string;
  problem: string;
}

// ---------------------------------------------------------------- import: tag anchoring

/** What the tag scan reads of an element. `values` yields `[property, value]` for every string or integer value. */
export interface TagSource {
  readonly size: number;
  values(id: ElementId): Iterable<readonly [string, FieldValue]>;
  /** Centre of the element bounds, IFC project coordinates. */
  centre(id: ElementId): Vec3;
  globalId(id: ElementId): string;
  ifcClass(id: ElementId): string;
}
export interface TagCandidate {
  property: string;
  /** Tags of the import that match exactly one element through this property, where that element matches no other tag. */
  oneToOne: number;
  /** Tags that match 2 or more elements. */
  ambiguous: number;
  /** Tags matched by tier. */
  byTier: Record<TagTier, number>;
  /** oneToOne / distinct tags of the import. */
  coverage: number;
  /** Up to 3 `tag -> element name` examples for the confirmation dialog. */
  examples: Array<{ tag: string; element: string }>;
}
export interface TagScan {
  distinctTags: number;
  /** Best first. */
  candidates: TagCandidate[];
  /** The properties to preselect: empty when no candidate is clearly best. */
  suggested: string[];
  /** Elements scanned and milliseconds taken. */
  scanned: number;
  ms: number;
  /** Normalised tag -> property -> element ids (at most 8 per entry). Only tags of the import are kept. */
  hits: ReadonlyMap<string, ReadonlyMap<string, readonly ElementId[]>>;
}

// ---------------------------------------------------------------- import: plan and report

export type RowOutcome = 'create' | 'update' | 'skip-duplicate' | 'error';
export interface PlannedRow {
  row: number;
  outcome: RowOutcome;
  externalId?: string;
  /** The guid of the existing topic (update) or the new one (create). */
  guid?: string;
  anchor: IssueAnchor;
  elementGuid?: string;
  /** Pin position, IFC project coordinates; absent when unplaced. */
  position?: Vec3;
  /** Why the row is unplaced or ambiguous, one short phrase without any cell value except the tag. */
  reason?: string;
}
export interface ImportCounts {
  rows: number;
  created: number;
  updated: number;
  duplicatesInFile: number;
  errors: number;
  byTag: number;
  byTagXyz: number;
  ambiguous: number;
  byXyz: number;
  byLatLon: number;
  unplaced: number;
  /** Existing issues of the same source that the file no longer has (never deleted). */
  notInFile: number;
  /** Format 2: properties and links read, properties dropped (a person without the opt-in), links refused, issues flagged `not-in-source`, issues closed for it. */
  props?: number;
  links?: number;
  propsDropped?: number;
  flagged?: number;
  closed?: number;
}
export interface ImportPlan {
  rows: PlannedRow[];
  /** New topics and changed copies of existing ones, ready for `FieldHost.adopt`. */
  create: FieldTopic[];
  update: FieldTopic[];
  errors: ImportError[];
  counts: ImportCounts;
}
/** What the console prints and the ledger records. Holds no title, description, person or private value. */
export interface ImportReport {
  file: string;
  format: ImportFormat;
  source: string;
  /** Rows per source, when the file holds more than one source. */
  sources?: Array<{ name: string; rows: number }>;
  counts: ImportCounts;
  /** Matched tags per property and per tier. */
  tagProperties: Array<{ property: string; matched: number }>;
  tiers: Record<TagTier, number>;
  levels: Record<LevelSource | 'none', number>;
  ms: { parse: number; scan: number; plan: number; adopt: number };
  /** Rows without an element: unplaced, ambiguous, or placed by coordinates after a tag miss. */
  unmatched: Array<{ row: number; externalId: string; tag: string; placed: PlacedHow; reason: string; candidates: number }>;
  errors: ImportError[];
  validation?: ImportValidation;
}

// ---------------------------------------------------------------- seams to the viewer

/** What the pure cores and the dialogs need from the running viewer. Implemented once, in plugins/fieldIssues.ts. */
export interface FieldHost {
  model(): SceneModel | null;
  georef(): Georef | null;
  /** The topics in scope of the loaded model. */
  topics(): readonly FieldTopic[];
  /** Add new topics and replace changed ones in one step: one change event, no snapshot, no viewpoint. */
  adopt(create: readonly FieldTopic[], update: readonly FieldTopic[]): void;
  /** The configured author, or `unknown`. */
  author(): string;
  now(): Date;
  newGuid(): string;
  nextPinNumber(): number;
  selection(): ElementId[];
  select(ids: readonly ElementId[], o?: { frame?: boolean }): void;
  /** One ledger event (`issue.import`, `issue.bulkCreate`): counts and property names only. */
  record(kind: 'issue.import' | 'issue.bulkCreate', data: Record<string, unknown>): void;
  templates(): FieldTemplate[];
  /** Replace the templates (an import of private or person properties adds their definitions). Absent: the import cannot add any. */
  setTemplates?(templates: FieldTemplate[]): void;
  /** The partitions for `IssueField.location`, computed on first use (in slices); null when they are not available. */
  locator?(): Promise<IssueLocator | null>;
}

/** The import dialog, offered by piece B to the panel of piece C. */
export interface FieldImportPort {
  /** Opens the mapping dialog for a dropped or chosen file. Resolves with the report, or null when cancelled. */
  open(file: { name: string; text: string }): Promise<ImportReport | null>;
}

export interface QuickCreate {
  type: string;
  title: string;
  level?: IssueLevel;
  psets?: IssuePsets;
  /** Anchor element; the pin goes to its bounds centre unless `position` is given. */
  elementGuid?: string;
  position?: Vec3;
}
export interface BulkCreate {
  type: string;
  /** `{type}`, `{name}`, `{tag}`, `{class}`, `{level}` are replaced per element. */
  titleTemplate: string;
  psets?: IssuePsets;
  elementGuids: string[];
  /** Skip an element that an open issue of the same type is already anchored to. */
  skipAnchored: boolean;
}
