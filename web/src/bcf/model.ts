// BCF data model and the coordinate mapping between BCF (IFC project coordinates: metres, Z up) and the viewer
// (metres, Y up, shifted by the sidecar originShift).
//
// The converter (tools/glb_common.py write_model, web/src/model/ifcImport.ts) maps an IFC point p to the viewer as
//   v = ( p.x - s.x,  p.z - s.z,  -(p.y - s.y) )        s = originShift (IFC frame)
// that is: subtract the shift in the IFC frame, then rotate -90 degrees about X, (x, y, z) -> (x, z, -y).
// Directions only rotate: (x, y, z) -> (x, z, -y). The inverse is p = ( v.x + s.x,  -v.z + s.y,  v.y + s.z ).

import type { Attachment } from './attach';
import type { ModelIdentity } from '../markup/model';
import type { ClashRef } from '../issues/clash';
import type { IssueField } from '../issues/fieldTypes';
import { cloneField } from '../issues/fieldModel';
import type { IssuePhoto } from '../photos/model';
import type { ReturnUpdate } from './writeField';

export type Vec3 = [number, number, number];
export type BcfVersion = '2.1' | '3.0';

export function ifcToViewer(p: Vec3, shift: Vec3): Vec3 {
  return [p[0] - shift[0], p[2] - shift[2], -(p[1] - shift[1])];
}
export function viewerToIfc(v: Vec3, shift: Vec3): Vec3 {
  return [v[0] + shift[0], -v[2] + shift[1], v[1] + shift[2]];
}
export function dirIfcToViewer(d: Vec3): Vec3 {
  return [d[0], d[2], -d[1]];
}
export function dirViewerToIfc(d: Vec3): Vec3 {
  return [d[0], -d[2], d[1]];
}

// ---------------------------------------------------------------- viewpoint

export interface BcfCamera {
  kind: 'perspective' | 'orthogonal';
  /** CameraViewPoint (IFC coordinates). */
  position: Vec3;
  /** CameraDirection (IFC coordinates, not necessarily unit length). */
  direction: Vec3;
  up: Vec3;
  /** Perspective: vertical field of view in degrees. */
  fov?: number;
  /** Orthogonal: ViewToWorldScale (metres of visible height, BCF 3.0 semantics). */
  viewToWorldScale?: number;
  /** Width over height. Absent in BCF 2.x files (1.0 is assumed by the spec). */
  aspect?: number;
}

export interface BcfComponent {
  ifcGuid?: string;
  originatingSystem?: string;
  authoringToolId?: string;
}

export interface BcfVisibility {
  /** BCF 3.0 default is false. */
  defaultVisibility: boolean;
  exceptions: BcfComponent[];
  hints?: { spacesVisible?: boolean; spaceBoundariesVisible?: boolean; openingsVisible?: boolean };
}

export interface BcfColoring {
  /** Hex RRGGBB or RRGGBBAA, upper case. */
  color: string;
  components: BcfComponent[];
}

export interface BcfClippingPlane {
  location: Vec3;
  /** Points into the clipped (invisible) half-space. */
  direction: Vec3;
}

export interface BcfViewpoint {
  guid: string;
  camera: BcfCamera | null;
  selection: BcfComponent[];
  /** Null when the file has no Visibility element (nothing to apply). */
  visibility: BcfVisibility | null;
  coloring: BcfColoring[];
  clipping: BcfClippingPlane[];
  lines: Array<{ start: Vec3; end: Vec3 }>;
  /** Number of Bitmap elements that were read and ignored. */
  bitmapsIgnored?: number;
}

// ---------------------------------------------------------------- topic and project

/** A viewpoint that is a derived view (Plan or Section) of another viewpoint's sketch, not a view of its own. See src/issues/derivedViews.ts. */
export interface BcfDerived {
  kind: 'plan' | 'section';
  /** The id of the sketch it is a view of (session ids: informational in a file). */
  sketch?: string;
  /** The guid of the viewpoint it is derived from. */
  of: string;
}

/**
 * A viewpoint that is a drawing sheet instead of a 3D view: a page of a PDF with a sketch on it (src/sheets). The viewpoint has no
 * .bcfv camera, only the snapshot image of the sheet region. The topic holds a DocumentReference to the PDF; this record (side file
 * xray-markup.json) names the sheet and carries the shapes, so opening the file again gives the sketch back.
 */
export interface BcfSheetRef {
  /** SHA-256 of the PDF (lowercase hex): the sheet is found again by it when the same PDF is open. */
  sha256: string;
  /** 1-based page. */
  page: number;
  /** Sheet name ("Plan, page 2") and the PDF file name. */
  name: string;
  docName: string;
  /** The sketch title. */
  title?: string;
  /** The region the snapshot shows, displayed-page points: x0, y0, x1, y1 from the top left. */
  bounds: [number, number, number, number];
  /** The shapes of the sketch, PDF user-space points (src/markup Markup). Refreshed from the sketch before export. */
  markups?: import('../markup/model').Markup[];
}

export interface BcfViewpointRef {
  guid: string;
  /** File name of the .bcfv inside the topic folder. */
  viewpointFile?: string;
  /** File name of the snapshot inside the topic folder. */
  snapshotFile?: string;
  index?: number;
  /** Parsed .bcfv (null when the file is missing or unreadable). */
  data: BcfViewpoint | null;
  /** Snapshot bytes (PNG or JPEG). */
  snapshot?: Uint8Array;
  snapshotMime?: 'image/png' | 'image/jpeg';
  /** Why the viewpoint file could not be read. */
  problem?: string;
  /** Viewer markup on this viewpoint (side file xray-markup.json, see sidecar.ts). */
  annotations?: BcfAnnotation[];
  /** The camera that took the snapshot (IFC coordinates). Used to burn the markup into the snapshot. */
  snapshotView?: BcfSnapshotView;
  /**
   * IfcGuids that are in `data.selection` only because annotations point at them (other BCF tools highlight them that
   * way). Applying the viewpoint in this viewer does not select them: they get the selection tint and keep the x-ray look.
   * Side file `markupSelection`; derived from the annotations when absent.
   */
  markupSelection?: string[];
  /**
   * The sketch (src/markup) that is this viewpoint's drawing, by id. `annotations` is then derived from the sketch (see
   * src/issues/link.ts) and refreshed on every edit and before export. Session only: the file stores the derived annotations
   * (side file xray-markup.json), and opening a file makes a sketch of them again.
   */
  sketchId?: string;
  /**
   * Set on a Plan or Section viewpoint written next to an attached sketch's viewpoint (an orthogonal camera, clipping planes).
   * Stored in the side file. It is a view of the same sketch: opening a file makes no sketch of it.
   */
  derived?: BcfDerived;
  /** Session only: element ids hidden at capture (hidden or ghosted), for the occlusion fade of the burned snapshot. */
  captureSeeThrough?: ReadonlySet<number>;
  /** This viewpoint is a page of a PDF drawing sheet (side file `sheet`), not a 3D view. */
  sheet?: BcfSheetRef;
}

// ---------------------------------------------------------------- viewer markup (pins and annotations)
// BCF 2.1 / 3.0 have no place for these. They live in a side file of the topic folder (sidecar.ts); all points are IFC
// project coordinates, like the viewpoint cameras.

/** The 3D point a topic is pinned to. */
export interface BcfPin {
  position: Vec3;
  /** IfcGuid of the element under the pin, when it was picked on one. */
  elementGuid?: string;
  /** Offset of `position` from the bounds centre of that element (IFC frame), so the pin follows the element when it moves. */
  local?: Vec3;
}

/** A measurement captured into an annotation, so it survives without the measure tool. IFC coordinates. */
export interface BcfMeasureLink {
  kind: 'point' | 'element';
  a: Vec3;
  b: Vec3;
  /** Metres. */
  distance: number;
  /** The label as shown, such as "2.345 m". */
  label: string;
  elementGuids?: string[];
  /** The measure tool id at link time (informational). */
  sourceId?: number;
}

export interface BcfAnchor {
  kind: 'element' | 'measurement' | 'point';
  /** IFC coordinates. Element: the picked point on it. Measurement: the middle of the dimension line. */
  point: Vec3;
  elementGuid?: string;
  /**
   * Element anchors: `point` minus the bounds centre of the element (IFC frame). The anchor follows the element when it
   * moves (exploded view, a revised model where the element moved).
   */
  local?: Vec3;
  measurement?: BcfMeasureLink;
}

export const ANNOTATION_TYPES = ['callout', 'note', 'arrow', 'rect', 'freehand'] as const;
export type BcfAnnotationType = (typeof ANNOTATION_TYPES)[number];
/** Annotation types drawn as a 2D shape in the view of the viewpoint camera (not anchored by a click). */
export const SHAPE_TYPES = ['rect', 'freehand'] as const;
export type BcfShapeType = (typeof SHAPE_TYPES)[number];
export function isShapeType(t: string): t is BcfShapeType {
  return t === 'rect' || t === 'freehand';
}

/**
 * A highlight drawn on the screen: points in the view of the viewpoint camera (the snapshot camera), as fractions of the
 * view width and height (x right, y down, 0..1). `depth`: distance along the view direction (m) of the plane the shape
 * lies on, so it can be drawn from another camera too. A rectangle has 2 points (opposite corners).
 */
export interface BcfShape {
  points: Array<[number, number]>;
  depth: number;
}

export interface BcfAnnotation {
  guid: string;
  type: BcfAnnotationType;
  text: string;
  anchor: BcfAnchor;
  /** Text box position relative to the anchor, as fractions of the view height (x right, y down). */
  offset: [number, number];
  /** Rectangle and freehand annotations: the shape (fractions of the viewpoint camera's view; the view-locked form). */
  shape?: BcfShape;
  /**
   * Rectangle and freehand annotations: what the shape is attached to in 3D (src/bcf/attach.ts). Absent in files from before
   * attachments: the viewer then tries to attach it when the viewpoint is applied, else it stays view-locked.
   */
  attach?: Attachment;
  author?: string;
  date?: string;
}

export interface BcfSnapshotView {
  position: Vec3;
  direction: Vec3;
  up: Vec3;
  /** Vertical field of view, degrees. */
  fov: number;
  aspect: number;
}

export interface BcfComment {
  guid: string;
  date: string;
  author: string;
  text: string;
  viewpointGuid?: string;
  modifiedDate?: string;
  modifiedAuthor?: string;
}

export interface BcfHeaderFile {
  filename?: string;
  date?: string;
  reference?: string;
  ifcProject?: string;
  ifcSpatialStructureElement?: string;
  isExternal?: boolean;
}

export interface BcfDocumentReference {
  guid?: string;
  /** Internal document guid, or the url / file name when external. */
  target?: string;
  external: boolean;
  description?: string;
}

export interface BcfSnippet {
  snippetType: string;
  isExternal: boolean;
  reference: string;
  referenceSchema: string;
}

export interface BcfTopic {
  guid: string;
  serverAssignedId?: string;
  topicType: string;
  topicStatus: string;
  title: string;
  priority?: string;
  index?: number;
  labels: string[];
  referenceLinks: string[];
  creationDate: string;
  creationAuthor: string;
  modifiedDate?: string;
  modifiedAuthor?: string;
  dueDate?: string;
  assignedTo?: string;
  stage?: string;
  description?: string;
  headerFiles: BcfHeaderFile[];
  snippet?: BcfSnippet;
  documentReferences: BcfDocumentReference[];
  relatedTopics: string[];
  comments: BcfComment[];
  viewpoints: BcfViewpointRef[];
  /** Viewer markup: the 3D point of the topic (side file, see sidecar.ts). */
  pin?: BcfPin;
  /** Stable number on the pin marker: the next free number when the topic was made (side file `pinNumber`). */
  pinNumber?: number;
  /**
   * The model the topic was made on (side file `model`). Topics of another model are hidden while a different model is
   * loaded; a topic without it (made by another tool) is shown on any model, tagged "model unknown". See markup/scope.ts.
   */
  model?: ModelIdentity;
  /**
   * The check result this issue was raised from (side file `clash`): check type and sorted GlobalId pair, so raising again from a
   * later run finds it instead of making a second issue. See src/issues/clash.ts.
   */
  clash?: ClashRef;
  /**
   * Field issue data: level, property sets, import identity, anchor (side file `field`, see issues/fieldTypes.ts). Absent on ordinary
   * issues; every reader treats absent as empty. Labels `Level=...` and `<Prop>=...` are a mirror written on export, never stored here.
   */
  field?: IssueField;
  /**
   * Photos of the issue (src/photos): the small records only; the pictures are in IndexedDB (photos/store.ts). `data` on a record is session only: bytes just
   * read from a file, or about to be written. Side file `photos`, and a DocumentReference per photo in the archive (bcf/photoBcf.ts).
   */
  photos?: IssuePhoto[];
}

export interface BcfExtensions {
  topicTypes: string[];
  topicStatuses: string[];
  priorities: string[];
  topicLabels: string[];
  users: string[];
  snippetTypes: string[];
  stages: string[];
}

export interface BcfDocument {
  guid: string;
  filename: string;
  description?: string;
  data?: Uint8Array;
  /** Session only: SHA-256 of `data`, to share one document between topics. */
  sha256?: string;
}

export interface BcfProject {
  /** Version found in bcf.version (or the version to write). Older files report their own id here as text. */
  versionId: string;
  projectId?: string;
  projectName?: string;
  extensions: BcfExtensions;
  documents: BcfDocument[];
  topics: BcfTopic[];
  /** Non-fatal problems met while reading. */
  warnings: string[];
  /** The project side file `xray-project.json` of the archive (templates, issue sets, partitions), when it had one. See projectFile.ts. */
  projectFile?: import('./projectFile').ProjectFile;
  /** Set when the archive is a field return (src/bcf/writeField.ts, `xray-field.json`): when the page was exported and sent. Opening it merges; see fieldReturn.ts. */
  fieldReturn?: { exported: string; sent: string; page: string; title: string; /** Topic guid (lower case) -> its last mark. Absent in a file of a page before v64. */ updates?: Map<string, ReturnUpdate> };
}

export function emptyExtensions(): BcfExtensions {
  return { topicTypes: [], topicStatuses: [], priorities: [], topicLabels: [], users: [], snippetTypes: [], stages: [] };
}

export function emptyProject(version: BcfVersion = '2.1'): BcfProject {
  return { versionId: version, extensions: emptyExtensions(), documents: [], topics: [], warnings: [] };
}

// ---------------------------------------------------------------- ids and validation helpers

/** RFC 4122 version 4 UUID, lower case. */
export function newGuid(): string {
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c && typeof c.randomUUID === 'function') return c.randomUUID();
  const b = new Uint8Array(16);
  if (c && typeof c.getRandomValues === 'function') c.getRandomValues(b);
  else for (let i = 0; i < 16; i++) b[i] = Math.floor(Math.random() * 256);
  b[6] = (b[6]! & 0x0f) | 0x40;
  b[8] = (b[8]! & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

export const GUID_RE = /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/;
export const IFC_GUID_RE = /^[0-9A-Za-z_$]{22}$/;

export function isGuid(s: string | undefined): s is string {
  return !!s && GUID_RE.test(s);
}

/** The IfcGuid to write for a viewer GlobalId: federation suffixes (`<id>~2`) are removed; null when not a valid IfcGuid. */
export function toIfcGuid(globalId: string): string | null {
  const g = globalId.replace(/~\d+$/, '');
  return IFC_GUID_RE.test(g) ? g : null;
}

export function nowIso(): string {
  return new Date().toISOString();
}

export function componentGuids(cs: BcfComponent[]): string[] {
  const out: string[] = [];
  for (const c of cs) if (c.ifcGuid) out.push(c.ifcGuid);
  return out;
}

export function normaliseColor(c: string): string | null {
  const m = /^#?([0-9a-fA-F]{6})([0-9a-fA-F]{2})?$/.exec(c.trim());
  return m ? (m[1]! + (m[2] ?? '')).toUpperCase() : null;
}

export function cloneTopicShallow(t: BcfTopic): BcfTopic {
  return { ...t, labels: [...t.labels], comments: [...t.comments], viewpoints: [...t.viewpoints], ...(t.field ? { field: cloneField(t.field) } : {}) };
}
