// Bundle entry for the xray-config CLI: tools/xray-config.mjs builds this (vite ssr, one ES module) into
// tools/xray-config/config.bundle.mjs when it is missing or older than the sources. Same way as xray-classify and xray-4d.
import '../../src/config/sections';
export { configRegistry } from '../../src/config/sections';
export { CONFIG_FORMAT_ID, canonicalConfig, configHash, detectFormat, parseConfigText, resolveConfig, stringifyConfig } from '../../src/config';
