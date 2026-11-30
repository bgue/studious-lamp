// Bundle entry for the xray-classify CLI: tools/xray-classify.mjs builds this (vite ssr, one ES module; three and three-mesh-bvh stay
// external) into tools/xray-classify/classify.bundle.mjs when it is missing or older than the sources it reads. Same way as xray-4d.
export { BATCH_FACETS, classifyModel } from '../../src/classify/batch';
export type { BatchFacet, BatchResult } from '../../src/classify/batch';
export { buildPackage, checkPackage, serializePackage } from '../../src/classify/xrcPackage';
export { defaultSchema, facetsHash, parseSchema, propertyNames, schemaHash } from '../../src/classify/schema';
export { StorageCache, cacheKey } from '../../src/classify/cache';
export { StorageFacetCache, facetCacheKey } from '../../src/classify/facets/engine';
export { createFileCacheStore } from '../../src/classify/nodeStores';
export { createModelSource } from '../../src/classify/ports';
export { createJevProvider, redact } from '../../src/classify/providers/jev';
export { createMockProvider } from '../../src/classify/providers/mock';
export { chooseTemperatures } from '../../src/classify/calibrate';
export { normaliseRecord, normaliseRelations } from '../../src/model/loader';
export { createGlbGeometry } from './nodeGeometry';
// The configuration core: resolve a JSON or YAML file against the registered sections (src/config/sections registers `identity`).
import '../../src/config/sections';
export { configRegistry } from '../../src/config/sections';
export { resolveConfig, findSecrets } from '../../src/config';
// The decisions file, apply, and the IFC write-back (apply --write-ifc): the same code the viewer's review and save use.
export { buildXrd, checkXrd, mergeXrd, parseXrd, serializeXrd, XRD_SCHEMA_ID } from '../../src/classify/xrdFile';
export { applyToPackage, elementSigKey, packageFromDecisions } from '../../src/classify/xrdApply';
export { disciplineResult, facetSets } from '../../src/classify/xrcLoad';
export { SignatureContext } from '../../src/classify/decisionSig';
export { facetDefs } from '../../src/classify/schema';
export { facetSetProperties } from '../../src/classify/facets/write';
export { concreteSetProperties } from '../../src/classify/concrete/write';
export { planOf } from '../../src/ifcsave/collect';
export { DEFAULT_SAVE_OPTIONS } from '../../src/ifcsave/plan';
export { runSave } from '../../src/ifcsave/run';
export { scanStep } from '../../src/ifcsave/stepScan';
// The terminal review (xray-classify review): the queue, keys and screens; its link is the viewer's saved-view share link.
export { TerminalReview, buildQueue, reviewViewerLink } from '../../src/classify/reviewTerminal';
