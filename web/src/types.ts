// Shared contracts for the X-ray reference implementation.
// Keep these stable: algorithms (src/algo), geometry/render (src/render),
// loader (src/model) and the app all compile against this file.

import type { Box3, Vector3 } from 'three';
import type { SpatialData } from './partition/types';

export type ElementId = number;

export interface StoreyRecord {
  id: number;
  name: string;
  elevation: number;
  /** GlobalId of the IfcBuildingStorey, when the source gives one (IFC files read in the browser do). */
  guid?: string;
}

/**
 * IfcMapConversion with its IfcProjectedCRS, in metres: E + iN = (eastings + i northings) + scale (xAxisAbscissa + i xAxisOrdinate)
 * (x + iy) for the project coordinates x, y. `scale` is metres on the map per metre in the model. See src/model/ifcMap.ts.
 */
export interface MapConversion {
  eastings: number;
  northings: number;
  height: number;
  xAxisAbscissa: number;
  xAxisOrdinate: number;
  scale: number;
  crs: { epsg?: number; name?: string };
}

/**
 * IfcSite RefLatitude / RefLongitude / RefElevation and TrueNorth of the model context. Degrees and metres. `trueNorth` is the angle
 * by which true north is turned from project +Y, counter-clockwise from above (0 when project +Y is north). See src/model/ifcSite.ts.
 */
export interface SiteGeo {
  lat: number;
  lon: number;
  elevation?: number;
  trueNorth?: number;
}

export interface ElementRecord {
  id: ElementId;
  globalId: string;
  expressId?: number;
  ifcClass: string;
  name?: string;
  storey: number | null;
  material?: string;
  /** RGBA 0..1 */
  color: [number, number, number, number];
  /** [minx, miny, minz, maxx, maxy, maxz] in viewer coordinates */
  bounds: [number, number, number, number, number, number];
  file?: string;
  /**
   * Optional hover-info properties, at most 24: `Attr.ObjectType|Tag|Description|PredefinedType`,
   * `<PsetName>.<PropName>`, `<QtoName>.<QuantityName>`. SI values (m, m2, m3, kg), reals to 4 significant digits.
   */
  props?: Record<string, string | number | boolean>;
}

export interface Relations {
  /** [hostElementId, openingExpressId] */
  voids: Array<[number, number]>;
  /** [openingExpressId, fillerElementId] */
  fills: Array<[number, number]>;
  /** derived: [fillerElementId, hostElementId] */
  hosts: Array<[ElementId, ElementId]>;
  /** derived from IfcRelAggregates: [partElementId, parentElementId], only where both have geometry in the model. Absent when there are none. */
  parts?: Array<[ElementId, ElementId]>;
  /** element-level port connections */
  ports: Array<[ElementId, ElementId]>;
  systems: Array<{ name: string; elements: ElementId[] }>;
  /**
   * Bounds of the opening elements (IfcOpeningElement geometry is not drawn): viewer coordinates, like element
   * bounds. Absent when the source has no opening data. `host` is the voided element, `expressId` the opening's.
   */
  openings?: Array<{ expressId: number; host: ElementId; bounds: [number, number, number, number, number, number] }>;
}

export interface SceneModel {
  schema: 'xray-model/1';
  units: 'm';
  originShift: [number, number, number];
  storeys: StoreyRecord[];
  /** Where the project coordinates sit in a projected CRS, when the IFC file says so. */
  mapConversion?: MapConversion;
  /** IfcSite reference latitude and longitude with the TrueNorth of the context, when the file says so. */
  siteGeo?: SiteGeo;
  elements: ElementRecord[];
  relations: Relations;
  byGlobalId: Map<string, ElementId>;
  /**
   * The author's classification references (IfcRelAssociatesClassification) by GlobalId, as the reader found them. A side table: never in
   * `props` (so `decisionSig` and the property cap are untouched). Absent when no element has one; GLB-packed models have none.
   * Entries are structurally `AuthorRef`s of classify/evidenceTypes.ts, with the classification's `source` and the relation name kept.
   */
  authorRefs?: Map<string, Array<{ system: string; code: string; name: string; source?: string; rel?: string }>>;
  /** Spatial nodes, containment, grids, alignments, zones and systems as the file states them (partition/types.ts). Absent for models read before this build and for files with none of it. */
  spatial?: SpatialData;
  /** Class styles baked into the sidecar by the converter (`--config`). Optional. */
  styles?: ClassStyles;
  /** Material-class aliases baked into the sidecar. Optional. */
  materialAliases?: Record<string, string[]>;
}

/**
 * Per-class base appearance. Keyed in `ClassStyles` by ifcClass or by a material-class alias.
 * See src/styles.ts for resolution and SPEC-style semantics:
 * - alphaMax caps opacity in every bucket (also Far and x-ray off): alpha = min(alpha, alphaMax)
 * - alphaMin replaces sightlines.alphaMin for this class (floor of ghosting)
 * - floor feeds Algorithm 7 (replaces the categoryFloors entry for the class)
 * - color replaces the element base colour (rgb 0..1)
 * - hidden hides the class
 */
export interface ClassStyle {
  alphaMax?: number;
  alphaMin?: number;
  floor?: number;
  color?: [number, number, number];
  hidden?: boolean;
}
/** key: ifcClass, or a material-class alias (see XrayConfig.materialAliases). */
export type ClassStyles = Record<string, ClassStyle>;
export interface XrayConfig {
  schema: 'xray-config/1';
  classStyles: ClassStyles;
  /** alias -> ["IfcMember", "IfcBeam:steel"]: a bare class matches the class, "Class:text" also needs the material name to contain text (case-insensitive). */
  materialAliases?: Record<string, string[]>;
}

/**
 * Everything the algorithms need from geometry. Implemented over the merged
 * geometry and BVH in src/render/geometry.ts; mocked with boxes in tests.
 */
export interface GeometryProvider {
  bounds(id: ElementId): Box3;
  /** Shortest surface-to-surface distance in metres. 0 when touching or overlapping. */
  surfaceDistance(a: ElementId, b: ElementId): number;
  /** True when the meshes overlap or one contains the other. */
  intersects(a: ElementId, b: ElementId): boolean;
  /** Area-weighted points on the surface of the element, in world space. */
  samplePoints(id: ElementId, count: number): Vector3[];
  /**
   * Every element in `candidates` whose surface the segment origin -> origin + dir * maxDistance
   * crosses, nearest to origin first. `dir` is unit length.
   */
  raycastAll(origin: Vector3, dir: Vector3, maxDistance: number, candidates: ReadonlySet<ElementId>): ElementId[];
}

export interface ClassificationSettings {
  focusClasses: string[];
  ctxClasses: string[];
  storeyBand: number;
  bufferBase: number;
  bufferScale: number;
  bufferLo: number;
  bufferHi: number;
}

export interface Classification {
  focus: Set<ElementId>;
  host: Set<ElementId>;
  near: Set<ElementId>;
  far: Set<ElementId>;
  /** Defined for every element in host (1.0) and near (0..1). */
  proximityWeight: Map<ElementId, number>;
  /** Buffer radius used for each focus element, metres. */
  bufferRadius: Map<ElementId, number>;
}

export interface SightlineSettings {
  samplesPerObject: number;
  maxSamples: number;
  alphaMin: number;
  alphaMax: number;
  gamma: number;
  /** 0..1, fraction of the remaining change applied per update; 1 disables smoothing */
  smoothingRate: number;
  /**
   * Which Context elements are ray candidates. 'near': Host + Near only (the report's Algorithm 2).
   * 'all': Host, Near and Far; a Far element that blocks the focus ghosts with weight `farWeight`
   * (deviation from the report, see README). Treated as 'all' when undefined.
   */
  occluderScope: OccluderScope;
  /** 0..1, proximity weight of Far elements under scope 'all' (Host and Near use their Algorithm 1 weight). */
  farWeight: number;
  /**
   * How a hit counts when several occluders stack on one ray (deviation from the report, see README).
   * Order k = 0 for the occluder nearest the camera, 1 for the next one behind it, and so on.
   * 'uniform': credit 1 for every occluder. 'front': credit layerFalloff^k. 'budget': credit 1 for
   * k < layerBudget, else 0. Treated as 'front' when undefined.
   */
  layerWeighting: LayerWeighting;
  /** 0..1, per-layer decay of the credit under 'front' (0.5: front 1, next 0.5, then 0.25). */
  layerFalloff: number;
  /** Integer >= 1, number of layers per ray that ghost under 'budget'. */
  layerBudget: number;
}

export type OccluderScope = 'near' | 'all';

export type LayerWeighting = 'uniform' | 'front' | 'budget';

export interface SightlineResult {
  occlusion: Map<ElementId, number>;
  importance: Map<ElementId, number>;
  targetAlpha: Map<ElementId, number>;
}

export interface OverrideSettings {
  userPins: Set<ElementId>;
  userHides: Set<ElementId>;
  /** Elements hidden by their source file (Models list). Kept apart from userHides: Show all does not touch it. */
  layerHides?: Set<ElementId>;
  userPinFloor: number;
  /** ifcClass -> floor */
  categoryFloors: Record<string, number>;
  /** elementId -> floor */
  projectPins: Record<ElementId, number>;
}

export const HIDDEN = -1;

export type FarMode = 'opaque' | 'hidden';

export const FLAG_FOCUS = 1;
export const FLAG_HIDDEN = 2;
export const FLAG_PINNED = 4;
export const FLAG_SELECTED = 8;

/** Per-element state the renderer uploads. Arrays are indexed by element id. */
export interface RenderState {
  alpha: Float32Array;
  /** rgb interleaved, 0..1 */
  color: Float32Array;
  flags: Uint8Array;
}

export const DEFAULT_CLASSIFICATION: ClassificationSettings = {
  focusClasses: [
    'IfcDuctSegment', 'IfcDuctFitting', 'IfcPipeSegment', 'IfcPipeFitting',
    'IfcCableCarrierSegment', 'IfcCableCarrierFitting', 'IfcFlowSegment', 'IfcFlowFitting', 'IfcFlowTerminal',
    // IFC4 subtypes of IfcFlowTerminal at the ends of duct and pipe runs
    'IfcAirTerminal', 'IfcSanitaryTerminal', 'IfcWasteTerminal', 'IfcFireSuppressionTerminal',
  ],
  ctxClasses: [
    'IfcSlab', 'IfcWall', 'IfcWallStandardCase', 'IfcBeam', 'IfcColumn', 'IfcFooting', 'IfcStair', 'IfcRoof',
  ],
  storeyBand: 1,
  bufferBase: 0.30,
  bufferScale: 0.50,
  bufferLo: 0.30,
  bufferHi: 1.50,
};

export const DEFAULT_SIGHTLINES: SightlineSettings = {
  samplesPerObject: 64,
  maxSamples: 500,
  alphaMin: 0.15,
  alphaMax: 0.85,
  gamma: 0.5,
  smoothingRate: 0.20,
  occluderScope: 'all',
  farWeight: 0.7,
  layerWeighting: 'front',
  layerFalloff: 0.5,
  layerBudget: 2,
};

export const DEFAULT_OVERRIDES: OverrideSettings = {
  userPins: new Set(),
  userHides: new Set(),
  userPinFloor: 0.60,
  categoryFloors: { IfcColumn: 0.50 },
  projectPins: {},
};
