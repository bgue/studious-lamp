// Partitions: contract for docs/design/partitions.md. Types and constant data only; no DOM, no three.js, no web-ifc, so the viewer,
// the Node CLIs and the tests all import it.
//
// FRAME: every coordinate here is in the IFC PROJECT frame (metres, Z up), the frame of `StoreyRecord.elevation` and `BcfPin.position`
// (see issues/fieldLevel.ts). Element bounds of `ElementRecord` are in the viewer frame; `partition/fromModel.ts` converts them once.

export const PARTITION_SCHEMA = 'xray-partitions/1';
/** File name of the stored partitions at the root of a bcfzip and in the per-model store. */
export const PARTITION_FILE = 'xray-partitions.json';

/** [minx, miny, minz, maxx, maxy, maxz], IFC project frame. */
export type Box6 = [number, number, number, number, number, number];

// ------------------------------------------------------------------ what the readers must keep (section 2 of the design)

/** One IfcSpatialElement of the file (IFC2X3: IfcSpatialStructureElement): site, building, storey, space, bridge, bridge part, ... */
export interface SpatialNode {
  guid: string;
  expressId?: number;
  /** As written in the file, such as `IfcBridgePart`. */
  ifcClass: string;
  name: string;
  longName?: string;
  predefinedType?: string;
  /** Index into `SpatialData.nodes` of the node this one is aggregated under; -1 for a root. */
  parent: number;
  /** Storeys only, metres. */
  elevation?: number;
  /** Source file, for federated sets. */
  file?: string;
}

/** One straight IfcGridAxis as a segment in plan. A curved axis is not kept; its grid gets `curved: true`. */
export interface GridAxis { tag: string; a: [number, number]; b: [number, number] }
export interface GridRecord { guid: string; name: string; u: GridAxis[]; v: GridAxis[]; curved?: boolean; file?: string }

/** One IfcAlignment as a polyline: x, y, z interleaved. `startStation` is the station of the first point, metres. */
export interface AlignmentRecord { guid: string; name: string; startStation: number; points: number[]; file?: string }

/** IfcZone, IfcSystem and subtypes with their GlobalId. `nodes` are spatial nodes (a zone groups spaces), `elements` are GlobalIds. */
export interface GroupRecord { guid: string; ifcClass: string; name: string; nodes: number[]; elements: string[] }

/** How the file ties an element to a spatial node. */
export type ContainerHow = 'contained' | 'aggregate' | 'referenced';

/** `SceneModel.spatial`: optional, absent for models read before this build and for files with none of it. */
export interface SpatialData {
  nodes: SpatialNode[];
  /** Element GlobalId to node index and how. Elements the file ties to no node are absent (a storey the reader guessed by height is not here). */
  containers: Map<string, { node: number; how: ContainerHow }>;
  grids: GridRecord[];
  alignments: AlignmentRecord[];
  groups: GroupRecord[];
}

// ------------------------------------------------------------------ schemes, cells, the computed set

export type SchemeKind =
  | 'facility' | 'storey' | 'facilityPart' | 'space' | 'zone' | 'system'
  | 'tagPrefix' | 'gridBay' | 'chainage' | 'elevationBand' | 'xyCluster';

/** Stated by the file, derived by an algorithm, or drawn or edited by the user. */
export type SchemeOrigin = 'file' | 'derived' | 'user';

/**
 * The place of a scheme in a location path. A path holds at most one entry per role, in this order: unit, part, cell.
 * `facet` schemes (zone, system) are columns and filters only, never in the path.
 */
export type SchemeRole = 'unit' | 'part' | 'cell' | 'facet';

export const ROLE_OF_KIND: Readonly<Record<SchemeKind, SchemeRole>> = {
  facility: 'unit', tagPrefix: 'unit', xyCluster: 'unit',
  storey: 'part', facilityPart: 'part', elevationBand: 'part',
  space: 'cell', gridBay: 'cell', chainage: 'cell',
  zone: 'facet', system: 'facet',
};

/** Where a cell's name came from. A `user` name is never overwritten by a re-run. */
export type CellNaming = 'file' | 'tag' | 'grid' | 'auto' | 'user';

export interface PartitionCell {
  /** Stable within the scheme: GlobalId for file cells, the prefix for tag cells, axis tags for bays, bin start for chainage, a number that is never reused for clusters and bands. */
  key: string;
  name: string;
  naming: CellNaming;
  /** Members in the last run. */
  count: number;
  /** A cell computed inside a cell of another scheme (an elevation band of one unit). */
  parent?: { scheme: string; key: string };
  box?: Box6;
  /** Storeys and elevation bands: the deck level, metres. */
  elevation?: number;
  /** Chainage: [from, to) stations, metres. */
  station?: [number, number];
  /** Derived cells: first 16 hex of the sha256 of the sorted member GlobalIds joined by a line feed. */
  memberHash?: string;
  /** Derived cells: the 16 smallest FNV-1a hashes (8 hex each) of the member GlobalIds, for matching after a revision. */
  sketch?: string[];
  /** No member in the last run; kept so that issues that name it keep their text. */
  retired?: boolean;
}

export interface PartitionScheme {
  /** Stable id, the kind for single schemes (`storey`), `kind:n` otherwise (`gridBay:1`, `tagPrefix:area`). */
  id: string;
  kind: SchemeKind;
  role: SchemeRole;
  origin: SchemeOrigin;
  /** Column heading and path tooltip: "Storey", "Unit", "Deck", "Bay", "Chainage". */
  label: string;
  /** False when an element may be in several cells (systems, zones). `cellOf` then holds the first, `more` the rest. */
  exclusive: boolean;
  /** Chosen for the path in its role by the profile. */
  inPath: boolean;
  cells: PartitionCell[];
  /** Per element index of the input: index into `cells`, or -1. Not stored. */
  cellOf: Int32Array;
  more?: Map<number, number[]>;
  /** 0..1 for derived schemes (section 4 says how each is scored). */
  confidence?: number;
  /** Fraction of the elements with a cell. */
  coverage: number;
}

export type PartitionProfile = 'building' | 'plant' | 'linear';

export interface PartitionParams {
  /** Null: detect (section 3). */
  profile: PartitionProfile | null;
  /** XY clusters: footprints nearer than this join, metres. */
  clusterGap: number;
  /** XY clusters: a footprint longer than this is not a seed, metres. */
  seedMaxLength: number;
  /** Chainage bin, metres. Null: chosen so that there are at most 200 bins. */
  chainageBin: number | null;
  /** Chainage: elements further than this from the alignment get no cell, metres. */
  corridor: number;
  /** Elevation bands: peaks nearer than this merge, metres. */
  bandMinGap: number;
  /** A regular expression with named groups `unit` and optionally `area`. Null: infer (section 4.4). At most 200 characters. */
  tagPattern: string | null;
  /** Kinds the user turned off. */
  off: SchemeKind[];
  /** Derived kinds (tag prefix, XY cluster, elevation band) the user turned on: they run although a file scheme covers their role (and an unconfirmed tag suggestion is used), and take the path in their role. */
  on: SchemeKind[];
}

export const DEFAULT_PARTITION_PARAMS: PartitionParams = {
  profile: null, clusterGap: 6, seedMaxLength: 25, chainageBin: null, corridor: 50, bandMinGap: 1, tagPattern: null, off: [], on: [],
};

/** Input of the pure core: struct of arrays over the elements of the model set, in element index order. */
export interface PartitionInput {
  modelSetId: string;
  globalIds: readonly string[];
  classes: readonly string[];
  names: ReadonlyArray<string | undefined>;
  /** The engineering tag per element: the tag property confirmed in a field-issue import when there is one, else `Attr.Tag`. */
  tags: ReadonlyArray<string | undefined>;
  /** 6 numbers per element, IFC project frame. */
  boxes: Float64Array;
  spatial: SpatialData | null;
  /** The reader's storeys, for models without `spatial` (GLB sidecars written before this build). */
  storeys: ReadonlyArray<{ id: number; name: string; elevation: number; guid?: string }>;
  /** Per element: storey id or -1 (file-stated or guessed by height; `spatial.containers` tells which). */
  storeyOf: Int32Array;
}

export interface SkippedScheme { kind: SchemeKind; reason: string }

export interface PartitionSet {
  schema: typeof PARTITION_SCHEMA;
  modelSetId: string;
  profile: PartitionProfile;
  params: PartitionParams;
  schemes: PartitionScheme[];
  /** Kinds that were tried and gave nothing, with one plain sentence each ("the file has no IfcGrid"). */
  skipped: SkippedScheme[];
  /** sha256 over scheme ids, cell keys and member hashes: equal sets give equal hashes. */
  hash: string;
  /** The regular expression behind the tag prefix (configured or suggested); `locate` maps a tag text with it. Not stored: a reload uses `params.tagPattern`. */
  tagRule?: string | null;
}

// ------------------------------------------------------------------ storage (the side file)

/** A scheme as stored: no per-element arrays. Assignments are recomputed; they are deterministic. */
export type StoredScheme = Omit<PartitionScheme, 'cellOf' | 'more'>;

export interface StoredPartitions {
  schema: typeof PARTITION_SCHEMA;
  modelSetId: string;
  profile: PartitionProfile;
  params: PartitionParams;
  schemes: StoredScheme[];
  /** The next unused number per scheme id, so that a number is never given twice. */
  nextNumber: Record<string, number>;
  /** Manual corrections: element GlobalId -> scheme id -> cell key. Applied after every run. */
  overrides?: Record<string, Record<string, string>>;
  hash: string;
}

// ------------------------------------------------------------------ locations (elements and issues)

/** How an element or a point got its cell. `manual` is never overwritten. */
export type AssignHow = 'file' | 'tag' | 'geometry' | 'point' | 'import' | 'manual';

export interface LocationEntry {
  /** Scheme id. */
  scheme: string;
  kind: SchemeKind;
  /** Cell key. Absent for a text from an import that matched no cell. */
  key?: string;
  name: string;
  how: AssignHow;
}

/**
 * `IssueField.location` (added to issues/fieldTypes.ts at the join): the entries of every role but the storey, which stays in
 * `IssueField.level`. The displayed path is level and location put in role order.
 */
export interface IssueLocation {
  entries: LocationEntry[];
  /** `PartitionSet.hash` the entries were computed with; a different current hash marks them for a refresh. */
  hash?: string;
}

/** What `locate` is asked: an element, a point (IFC project frame), a tag text, or any of them together. */
export interface LocateQuery { globalId?: string; point?: [number, number, number]; tag?: string }

/** The path of an element or an issue: at most three entries, role order unit, part, cell. */
export interface LocationPath { entries: LocationEntry[]; text: string }

/** Timings and counts of one run, for the status line, the tests and the ledger (no names). */
export interface PartitionReport {
  elements: number;
  ms: number;
  perScheme: Array<{ id: string; kind: SchemeKind; cells: number; coverage: number; ms: number; matched: number; added: number; retired: number }>;
}
