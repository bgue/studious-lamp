// The sidecar `<name>.xray-concrete.json` (`xray-concrete-export/1`, concrete-v2.md section 2.6): the authority for an export. Other tools
// drop or rewrite custom property sets, so the import matches through this file. Pure. No user name, machine name or absolute path goes
// in (`sources[].file` is a base name); the export id comes from the time and the ids only.

import { sha256HexSync } from '../ledger/sha256';
import type { IdentityRecord, IdentityWarning } from './assign';
import { PHASE_UM, SHAPE_SCHEME, UID_SCHEME, crockford } from './scheme';

export const MANIFEST_FORMAT = 'xray-concrete-export/1';
export const MANIFEST_SUFFIX = '.xray-concrete.json';

export interface ManifestSource {
  /** Base name only. */
  file: string;
  sha256: string;
  schema: string;
  unitToMetre: number;
}

export interface ManifestElement {
  uid: string;
  baseUid: string;
  /** Index into `sources`. */
  source: number;
  globalId: string;
  ifcClass: string;
  cells: number[];
  boxUm: number[];
  shapeKey: string;
  signature: string;
  mark: string;
  role: string;
  duplicateOf: string;
  previousUid: string;
  /** Storey name, for the coverage lists by level. Optional. */
  level?: string;
  /** The rebar reference the element already carried when it was exported (an unchanged value in a returned file is not a mapping). */
  reference?: string;
}

export interface ManifestAggregate {
  globalId: string;
  source: number;
  children: string[];
}

export interface ConcreteManifest {
  format: typeof MANIFEST_FORMAT;
  exportId: string;
  exportedAt: string;
  classificationScheme: string;
  ledgerHead: string;
  identity: {
    scheme: string;
    resolutionMm: number;
    phaseUm: number;
    frame: 'ifc-project';
    shapeScheme: string;
    kernel: { name: string; version: string };
  };
  sources: ManifestSource[];
  elements: ManifestElement[];
  aggregates: ManifestAggregate[];
  /** Pre-export warnings that were confirmed. */
  warnings: string[];
}

export interface ManifestInput {
  exportedAt: string;
  classificationScheme: string;
  ledgerHead: string;
  resolutionMm: number;
  kernel: { name: string; version: string };
  sources: ManifestSource[];
  records: readonly IdentityRecord[];
  levels?: ReadonlyMap<string, string>;
  references?: ReadonlyMap<string, string>;
  aggregates?: ManifestAggregate[];
  warnings?: string[];
}

/** An export id from the time and the ids only (no name, no GlobalId). */
export const exportIdOf = (exportedAt: string, resolutionMm: number, uids: readonly string[]): string =>
  `XE1-${crockford(sha256HexSync(`xray-export/1|${exportedAt}|${resolutionMm}|${[...uids].sort().join(',')}`), 8)}`;

export function buildManifest(i: ManifestInput): ConcreteManifest {
  const elements: ManifestElement[] = i.records.map((r) => {
    const level = i.levels?.get(`${r.source}|${r.globalId}`);
    const reference = i.references?.get(`${r.source}|${r.globalId}`);
    return {
      uid: r.uid, baseUid: r.baseUid, source: r.source, globalId: r.globalId, ifcClass: r.ifcClass, cells: [...r.cells], boxUm: [...r.boxUm],
      shapeKey: r.shapeKey, signature: r.signature, mark: r.mark, role: r.role, duplicateOf: r.duplicateOf, previousUid: r.previousUid,
      ...(level ? { level } : {}), ...(reference ? { reference } : {}),
    };
  });
  return {
    format: MANIFEST_FORMAT,
    exportId: exportIdOf(i.exportedAt, i.resolutionMm, elements.map((e) => e.uid)),
    exportedAt: i.exportedAt,
    classificationScheme: i.classificationScheme,
    ledgerHead: i.ledgerHead,
    identity: { scheme: UID_SCHEME, resolutionMm: i.resolutionMm, phaseUm: PHASE_UM, frame: 'ifc-project', shapeScheme: SHAPE_SCHEME, kernel: i.kernel },
    sources: i.sources.map((s) => ({ ...s, file: baseName(s.file) })),
    elements,
    aggregates: i.aggregates ?? [],
    warnings: i.warnings ?? [],
  };
}

/** The file name without any folder part (Windows or POSIX). */
export const baseName = (p: string): string => p.replace(/^.*[\\/]/, '');

export const manifestName = (modelFile: string): string => `${baseName(modelFile).replace(/\.(ifc|ifczip)$/i, '').replace(/\.xray$/i, '')}${MANIFEST_SUFFIX}`;

/** The warnings of an assignment as short lines for the manifest and the dialog. */
export function warningLines(ws: readonly IdentityWarning[]): string[] {
  const out: string[] = [];
  let open = 0;
  for (const w of ws) {
    if (w.kind === 'duplicate') out.push(`duplicate: ${w.globalId} has the same box and shape as ${w.duplicateOf}`);
    else if (w.kind === 'discriminator-clash') out.push(`shape clash: ${w.globalIds.length} elements in box ${w.baseUid} share the first 4 shape characters`);
    else open++;
  }
  if (open) out.push(`open mesh: ${open} element${open === 1 ? '' : 's'} with a surface that is not closed`);
  return out;
}

const isInts = (v: unknown, n: number): boolean => Array.isArray(v) && v.length === n && v.every((x) => Number.isInteger(x));

/** A schema check by hand (the repository has no JSON schema library at run time). Returns the problems, empty when the document is valid. */
export function validateManifest(m: unknown): string[] {
  const bad: string[] = [];
  const o = m as Partial<ConcreteManifest> | null;
  if (!o || typeof o !== 'object') return ['The file is not a JSON object.'];
  if (o.format !== MANIFEST_FORMAT) bad.push(`format must be ${MANIFEST_FORMAT}`);
  for (const k of ['exportId', 'exportedAt', 'classificationScheme', 'ledgerHead'] as const) if (typeof o[k] !== 'string') bad.push(`${k} must be text`);
  const id = o.identity;
  if (!id || typeof id !== 'object') bad.push('identity is missing');
  else {
    if (id.scheme !== UID_SCHEME) bad.push(`identity.scheme must be ${UID_SCHEME}`);
    if (!Number.isInteger(id.resolutionMm) || id.resolutionMm < 1 || id.resolutionMm > 1000) bad.push('identity.resolutionMm must be a whole number from 1 to 1000');
    if (id.phaseUm !== PHASE_UM) bad.push(`identity.phaseUm must be ${PHASE_UM}`);
    if (id.frame !== 'ifc-project') bad.push('identity.frame must be ifc-project');
    if (typeof id.shapeScheme !== 'string') bad.push('identity.shapeScheme must be text');
    if (!id.kernel || typeof id.kernel.name !== 'string' || typeof id.kernel.version !== 'string') bad.push('identity.kernel needs a name and a version');
  }
  if (!Array.isArray(o.sources)) bad.push('sources must be a list');
  else o.sources.forEach((s, i) => {
    if (typeof s?.file !== 'string' || /[\\/]/.test(s.file)) bad.push(`sources[${i}].file must be a base name`);
    if (typeof s?.sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(s.sha256)) bad.push(`sources[${i}].sha256 must be 64 hex characters`);
  });
  if (!Array.isArray(o.elements)) bad.push('elements must be a list');
  else {
    const seen = new Set<string>();
    const ns = Array.isArray(o.sources) ? o.sources.length : 0;
    o.elements.forEach((e, i) => {
      const at = `elements[${i}]`;
      if (typeof e?.uid !== 'string' || !e.uid.startsWith('XR1-')) bad.push(`${at}.uid must start with XR1-`);
      if (typeof e?.baseUid !== 'string') bad.push(`${at}.baseUid must be text`);
      if (!Number.isInteger(e?.source) || e.source < 0 || e.source >= ns) bad.push(`${at}.source must index sources`);
      if (typeof e?.globalId !== 'string') bad.push(`${at}.globalId must be text`);
      if (typeof e?.ifcClass !== 'string') bad.push(`${at}.ifcClass must be text`);
      if (!isInts(e?.cells, 6)) bad.push(`${at}.cells must be 6 integers`);
      if (!isInts(e?.boxUm, 6)) bad.push(`${at}.boxUm must be 6 integers`);
      if (typeof e?.shapeKey !== 'string' || !e.shapeKey.startsWith('S1-')) bad.push(`${at}.shapeKey must start with S1-`);
      if (typeof e?.signature !== 'string') bad.push(`${at}.signature must be text`);
      const k = `${e?.source}|${e?.uid}`;
      if (seen.has(k)) bad.push(`${at}: (source, uid) ${k} is not unique`);
      seen.add(k);
    });
  }
  if (!Array.isArray(o.aggregates)) bad.push('aggregates must be a list');
  return bad.slice(0, 50);
}
