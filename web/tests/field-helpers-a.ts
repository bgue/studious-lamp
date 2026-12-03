// Shared builders for the piece-A field issue tests (named apart from the import tests' field-helpers.ts of piece B).
import type { BcfTopic } from '../src/bcf/model';
import type { FieldTopic, IssueField } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel, StoreyRecord } from '../src/types';

let n = 0;
export function topic(over: Partial<FieldTopic> = {}, field?: IssueField): FieldTopic {
  n++;
  const g = `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
  const t: BcfTopic = {
    guid: g, topicType: 'Punch', topicStatus: 'Open', title: `Topic ${n}`, labels: [], referenceLinks: [], creationDate: '2026-12-01T09:00:00Z',
    creationAuthor: 'unknown', headerFiles: [], documentReferences: [], relatedTopics: [], comments: [], viewpoints: [], ...over,
  };
  return field ? { ...t, field } : t;
}

export const STOREYS: StoreyRecord[] = [
  { id: 0, name: 'Erdgeschoss', elevation: 0, guid: 'S0000000000000000000a0' },
  { id: 1, name: 'Level 02', elevation: 2.7, guid: 'S0000000000000000000b1' },
  { id: 2, name: 'Dachgeschoss', elevation: 5.4 },
];

/** A small model: elements in IFC GlobalId order, bounds in the VIEWER frame (origin shift z = 3 as in fzk-haus: y = ifc z - 3). */
export function model(): SceneModel {
  const mk = (id: number, globalId: string, ifcClass: string, storey: number | null, props: Record<string, string | number | boolean> = {}): ElementRecord =>
    ({ id, globalId, expressId: id + 100, ifcClass, name: `E${id}`, storey, material: '', color: [1, 1, 1, 1], bounds: [0, -3, 0, 1, -2, 1], file: 'a.ifc', props } as unknown as ElementRecord);
  const elements = [
    mk(0, 'A00000000000000000000A', 'IfcWall', 0, { 'XR_Trade.Code': 'Electrical' }),
    mk(1, 'B00000000000000000000B', 'IfcPump', 1),
    mk(2, 'C00000000000000000000C', 'IfcSlab', null),
  ];
  return { storeys: STOREYS, elements, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])), originShift: [0, 0, 3] } as unknown as SceneModel;
}
