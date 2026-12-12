// The Export menu: every export of the viewer in one list, grouped as a person thinks of them (the model, the look, pictures and film, issues,
// data). Pure (no DOM, no app): the list of entries and which are enabled; the view (ui/exportMenu.ts) draws them and the plugin
// (plugins/exportMenu.ts) runs them through the operators and actions that already exist. A row holds no export logic of its own.

import type { OpParams } from '../ops/types';

export const EXPORT_GROUPS = ['Model', 'Look', 'Pictures & film', 'Issues', 'Data'] as const;
export type ExportGroup = (typeof EXPORT_GROUPS)[number];

/** What a row does when it is picked: an operator (with its own dialog or the parameter form), a registered action, or a small api of a plugin. */
export type ExportRun =
  | { kind: 'op'; op: string; params?: OpParams }
  | { kind: 'action'; action: string }
  | { kind: 'api'; api: 'usdz' | 'paramsJson' | 'paramsShare' | 'paramsPython' | 'ledger' };

export interface ExportEntry {
  /** Stable id (`export.<what>`), the `data-export` of the row. */
  id: string;
  group: ExportGroup;
  label: string;
  /** One plain line: what you get. */
  description: string;
  run: ExportRun;
  enabled: boolean;
  /** Why a disabled row is disabled, in plain words. */
  reason?: string;
}

/** What the menu needs to know of the viewer. */
export interface ExportMenuState {
  hasModel: boolean;
  /** The model came from IFC files (there is something to save as IFC). */
  hasIfc: boolean;
  hasGeometry: boolean;
  /** The USDZ writer is in this build. */
  hasUsdz: boolean;
  /** Why an operator cannot run now (its needs and poll), or null. */
  refusal(op: string): string | null;
  /** An action is registered and enabled. */
  actionReady(action: string): boolean;
}

type Need = 'model' | 'ifc' | 'geometry' | 'usdz';
interface Def { id: string; group: ExportGroup; label: string; description: string; run: ExportRun; needs?: Need[] }

const op = (name: string, params?: OpParams): ExportRun => ({ kind: 'op', op: name, ...(params ? { params } : {}) });

export const EXPORT_DEFS: readonly Def[] = [
  // ---- Model
  { id: 'export.ifc', group: 'Model', label: 'Save IFC…', description: 'The open IFC with the viewer\'s classification, review state and element ids added.', run: { kind: 'action', action: 'ifc.save' }, needs: ['ifc'] },
  { id: 'export.ifcCleaned', group: 'Model', label: 'Save cleaned copy…', description: 'The IFC without the elements that model cleanup hid.', run: { kind: 'action', action: 'ifc.saveCleaned' }, needs: ['ifc'] },
  { id: 'export.glb', group: 'Model', label: 'Export as glb', description: 'The model as you see it now, as one glTF binary file.', run: op('export.glb'), needs: ['geometry'] },
  { id: 'export.usdz', group: 'Model', label: 'Export as USDZ', description: 'The model for AR Quick Look on an iPhone or iPad.', run: { kind: 'api', api: 'usdz' }, needs: ['geometry', 'usdz'] },
  // ---- Look
  { id: 'export.blender', group: 'Look', label: 'Export to Blender…', description: 'A Python script (and, if you like, the IFC) that rebuilds this look in Blender.', run: op('view.exportBlender') },
  { id: 'export.paramsJson', group: 'Look', label: 'Parameters (JSON)', description: 'Every viewer setting as a file you can load again.', run: { kind: 'api', api: 'paramsJson' }, needs: ['model'] },
  { id: 'export.shareLink', group: 'Look', label: 'Copy share link', description: 'A web link that opens this view with the same settings.', run: { kind: 'api', api: 'paramsShare' }, needs: ['model'] },
  { id: 'export.paramsPython', group: 'Look', label: 'Parameters (Python dict)', description: 'The settings as a Python dictionary, for scripts in Blender or Bonsai.', run: { kind: 'api', api: 'paramsPython' }, needs: ['model'] },
  { id: 'export.presets', group: 'Look', label: 'Presets file', description: 'Your saved presets as a JSON file.', run: op('preset.export') },
  { id: 'export.settings', group: 'Look', label: 'Settings file', description: 'The viewer\'s saved settings as a file.', run: op('settings.export') },
  // ---- Pictures & film
  { id: 'export.still', group: 'Pictures & film', label: 'Picture…', description: 'A still of the view, at the size you choose, as PNG or JPG.', run: op('still.take') },
  { id: 'export.stills', group: 'Pictures & film', label: 'Pictures of many shots…', description: 'One still for each saved shot, in one go.', run: op('still.batch') },
  { id: 'export.film', group: 'Pictures & film', label: 'Record a film…', description: 'A fly-through or a script as a video, or as picture frames in a zip.', run: op('film.record') },
  { id: 'export.drawingsPdf', group: 'Pictures & film', label: 'Drawings as PDF', description: 'Every saved view that has drawings on it, one page each.', run: op('markup.pdf') },
  { id: 'export.drawingsJson', group: 'Pictures & film', label: 'Drawings as JSON', description: 'The drawings of every saved view as data.', run: op('markup.json') },
  { id: 'export.shots', group: 'Pictures & film', label: 'Saved shots file', description: 'Your saved shots (camera and look) as a file to share.', run: op('shot.export') },
  { id: 'export.flythrough', group: 'Pictures & film', label: 'Fly-through file', description: 'A fly-through as a file to share.', run: op('flythrough.export') },
  // ---- Issues
  { id: 'export.field', group: 'Issues', label: 'Export for the field…', description: 'An interactive page or PDF sheets of the issues, to read on site.', run: { kind: 'action', action: 'issues.exportDialog' }, needs: ['model'] },
  { id: 'export.bcf', group: 'Issues', label: 'BCF file…', description: 'The issues as a BCF zip that other BIM programs read.', run: op('bcf.export') },
  { id: 'export.issuesPdf', group: 'Issues', label: 'Issue PDF sheets…', description: 'One PDF sheet for each issue, with its picture and text.', run: op('issues.report') },
  { id: 'export.overhead', group: 'Issues', label: 'Overhead view…', description: 'A plan of the issue pins from above, as SVG or HTML.', run: op('issues.overhead') },
  // ---- Data
  { id: 'export.sets', group: 'Data', label: 'A set as criteria…', description: 'A saved selection set written as a query you can run again.', run: op('sets.export') },
  { id: 'export.quantities', group: 'Data', label: 'Quantities (CSV)', description: 'Counts and sums by class, storey or material, for a spreadsheet.', run: op('quantities.export') },
  { id: 'export.classify', group: 'Data', label: 'Classification results…', description: 'The classification of every element, as a file.', run: op('classify.export') },
  { id: 'export.classifyDecisions', group: 'Data', label: 'Classification decisions', description: 'What reviewers accepted or changed (.xrd.json).', run: op('classify.decisions.export') },
  { id: 'export.concrete', group: 'Data', label: 'Concrete elements for rebar mapping…', description: 'The concrete elements and their ids, for the rebar mapping tool.', run: op('identity.export') },
  { id: 'export.penetrations', group: 'Data', label: 'Penetrations report (CSV)', description: 'Where pipes and ducts pass through walls and slabs, for a spreadsheet.', run: op('penetrations.export'), needs: ['geometry'] },
  { id: 'export.revision', group: 'Data', label: 'Revision report', description: 'What changed between two versions of the model.', run: op('revision.report') },
  { id: 'export.fourd', group: 'Data', label: '4D configuration', description: 'The 4D schedule setup as a file.', run: op('fourd.config.save') },
  { id: 'export.ledger', group: 'Data', label: 'Activity ledger…', description: 'What was done to this model, in order, with a hash chain.', run: { kind: 'api', api: 'ledger' }, needs: ['model'] },
];

const FRIENDLY: ReadonlyArray<[RegExp, string]> = [
  [/^No model is open\.?$/, 'Open a model first.'],
  [/^This operator needs the viewer\.?$/, 'Open a model first.'],
  [/^No issues are loaded\.?$/, 'There are no issues yet. Add one in the Issues tab, or open a BCF file.'],
  [/^Nothing is selected\.?$/, 'Select something first.'],
  [/^This needs the model geometry/, 'The model geometry is not loaded.'],
];

/** The reason of a refusal in the menu's words. */
export function friendlyReason(why: string): string {
  for (const [re, text] of FRIENDLY) if (re.test(why)) return text;
  return why;
}

/** The entries with their state. Pure: the same state gives the same list. */
export function exportEntries(s: ExportMenuState): ExportEntry[] {
  return EXPORT_DEFS.map((d): ExportEntry => {
    let reason: string | undefined;
    const needs = d.needs ?? [];
    if (!s.hasModel) reason = 'Open a model first.';
    else if (needs.includes('ifc') && !s.hasIfc) reason = 'Open an IFC first. This model did not come from an IFC file.';
    else if (needs.includes('geometry') && !s.hasGeometry) reason = 'The model geometry is not loaded.';
    else if (needs.includes('usdz') && !s.hasUsdz) reason = 'This build has no USDZ writer.';
    else if (d.run.kind === 'op') {
      const why = s.refusal(d.run.op);
      if (why) reason = friendlyReason(why);
    } else if (d.run.kind === 'action' && !s.actionReady(d.run.action)) reason = 'Not available in this build.';
    const e: ExportEntry = { id: d.id, group: d.group, label: d.label, description: d.description, run: d.run, enabled: reason === undefined };
    if (reason !== undefined) e.reason = reason;
    return e;
  });
}

/** The entries by group, in the order of EXPORT_GROUPS. */
export function exportSections(entries: readonly ExportEntry[]): Array<{ group: ExportGroup; entries: ExportEntry[] }> {
  return EXPORT_GROUPS.map((group) => ({ group, entries: entries.filter((e) => e.group === group) })).filter((s) => s.entries.length > 0);
}

/** The action of the menu and its default key (Shift+E is free: E alone flies up in Walk mode, and no other action has it). */
export const EXPORT_ACTION = { id: 'export.open', label: 'Export…', key: 'Shift+e', keyLabel: 'Shift+E' } as const;
