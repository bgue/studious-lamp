// Helpers of the tests of piece B (the data-set extensions): a fake prepare host over a scene, and compile-with-data.
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions, CompileResult } from '../src/anim/script/compiler';
import { parseScript } from '../src/anim/script/parser';
import { prepareScript, clearPrepared } from '../src/anim/script/prepare';
import type { ExtHost } from '../src/anim/script/ext/types';
import { modelTable, runQuery } from '../src/query';
import type { SceneModel } from '../src/types';
import { modelOptions } from './scriptk-helpers';

export interface HostOver {
  model?: boolean;
  modelKey?: string;
  services?: ExtHost['services'];
}

export function fakeHost(scene: SceneModel | null, over: HostOver = {}): ExtHost {
  const ctl = new AbortController();
  return {
    model: scene && over.model !== false
      ? {
          modelSetId: 'test',
          scene,
          files: [],
          query: (criteria: string) => {
            const r = runQuery(scene, criteria);
            if (r.error) throw r.error;
            return [...r.ids].map((i) => scene.elements[i]!.globalId);
          },
        }
      : null,
    services: over.services ?? ({ get: () => undefined, has: () => false, provide: () => () => undefined, when: () => Promise.reject(new Error('none')) } as unknown as ExtHost['services']),
    io: { read: () => Promise.reject(new Error('no files here')), write: () => Promise.resolve() },
    params: {},
    signal: ctl.signal,
    progress: () => undefined,
    ...(over.modelKey ? { modelKey: over.modelKey } : {}),
  };
}

/** Prepare what the script needs, then compile it with that data over the scene. */
export async function compileWithData(text: string, scene: SceneModel, extra: Partial<CompileOptions> = {}, over: HostOver = {}): Promise<CompileResult> {
  clearPrepared();
  const program = parseScript(text).program;
  const prepared = await prepareScript(program, fakeHost(scene, over));
  return compileScript(text, { ...modelOptions(scene), prepared, ...extra });
}

export const errorsOf = (r: CompileResult): string[] => r.errors.filter((e) => e.severity === 'error').map((e) => `${e.code ?? ''} ${e.message}`);
export const codesOf = (r: CompileResult): string[] => r.errors.map((e) => e.code ?? e.message);
export { modelTable };

/** A scene read from an IFC file the way the viewer reads it, with its spatial block (systems with their own names, as the file states them). */
export async function sceneOfIfc(path: string): Promise<SceneModel> {
  const { readFileSync } = await import('node:fs');
  const { buildMergedData } = await import('../src/model/ifcBuild');
  const { createIfcApi, extractIfc } = await import('../src/model/ifcRaw');
  const { normaliseRelations } = await import('../src/model/loader');
  const { spatialFromJson } = await import('../src/model/ifcSpatial');
  const { ifcApi } = await import('./revision-helpers');
  void createIfcApi;
  const name = path.replace(/^.*[\\/]/, '');
  const raw = await extractIfc(await ifcApi(), new Uint8Array(readFileSync(path)), name);
  const built = buildMergedData([raw], { edges: 'none' });
  const spatial = spatialFromJson(built.head.spatial, built.records.map((e) => e.globalId));
  return {
    schema: 'xray-model/1', units: 'm', originShift: built.head.originShift, storeys: built.head.storeys, elements: built.records,
    relations: normaliseRelations(built.head.relations), byGlobalId: new Map(built.records.map((e) => [e.globalId, e.id])),
    ...(spatial ? { spatial } : {}),
  };
}
