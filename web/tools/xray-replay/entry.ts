// Bundle entry for the xray-replay CLI: tools/xray-replay.mjs builds this (vite ssr, one ES module; web-ifc, three and three-mesh-bvh stay
// external) into tools/xray-replay/replay.bundle.mjs when it is missing or older than the sources it reads. Same way as xray-classify.
export { rederiveLedger, replayLedger } from '../../src/ledger/replay';
export { readLedger, verifyLedger } from '../../src/ledger/jsonl';
export { privacyProblems } from '../../src/ledger/privacy';
export { nodeModels } from '../../src/ledger/nodeModels';
export { createHeadlessReplayHost } from '../../src/ledger/headlessHost';
// The configuration core: read a JSON or YAML file against the registered sections.
import '../../src/config/sections';
export { configRegistry } from '../../src/config/sections';
export { resolveConfig, configHash } from '../../src/config';
