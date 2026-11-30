// The headless classification core: everything a Node run needs, and nothing that touches window, document or localStorage.
// `index.ts` re-exports this plus the viewer's pieces (the service with its browser defaults, thumbnails, WebLLM).
// A test (tests/classify-headless.test.ts) imports this file under the Node environment and checks its import graph.

export { classifyInputs, decodeAnswers, estimateCalls } from './pipeline';
export type { ClassifyRun, ClassifyRunOptions } from './pipeline';
export { buildInput, buildInputs, splitProps } from './build';
export { signatureOf } from './state';
export { classByRules, isBuildingContext, resolveRule, RULE_FINAL } from './rules';
export { defaultSchema, parseSchema, schemaHash } from './schema';
export { MemoryCache, StorageCache, cacheKey } from './cache';
export type { CachedDecision, KeyValueStorage, SignatureCache } from './cache';
export { computeNeedsReview } from './review';
export { ResultStore, exportCsv, exportJson } from './results';
export { createMockProvider } from './providers/mock';
export { createJevProvider, redact } from './providers/jev';
export { BATCH_FACETS, classifyModel } from './batch';
export type { BatchFacet, BatchOptions, BatchProgress, BatchResult, BatchScope, BatchStats } from './batch';
export { buildPackage, checkPackage, serializePackage, XRC_SCHEMA_ID } from './xrcPackage';
export type { XrcElement, XrcFacetValue, XrcModel, XrcOptions, XrcPackage, XrcPart, XrcSignature } from './xrcPackage';
export { buildXrd, checkXrd, mergeXrd, parseXrd, serializeXrd, XRD_SCHEMA_ID } from './xrdFile';
export type { XrdDecision, XrdFile, XrdConflict } from './xrdFile';
export { applyToPackage, elementSigKey, packageFromDecisions } from './xrdApply';
export type { ApplyReport } from './xrdApply';
export { disciplineResult, facetSets } from './xrcLoad';
export { createModelSource, createMemoryCacheStore } from './ports';
export type { ModelSource, GeometrySource, CacheStore } from './ports';
export * from './types';
