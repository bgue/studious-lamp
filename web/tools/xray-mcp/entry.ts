// Bundle entry for the xray-mcp CLI: tools/xray-mcp.mjs builds this (vite ssr, one ES module, Node built-ins external) into
// tools/xray-mcp/mcp.bundle.mjs when it is missing or older than src/mcp.
export * from '../../src/mcp/server/index';
