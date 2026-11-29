// The release number this build carries: a build-time constant from tools/release-number.mjs (a vite plugin defines it).
// null when it is not defined (a tool that bundles src/ without the plugin) or the counter file was missing.
declare const __XRAY_RELEASE__: number | null | undefined;

export const RELEASE: number | null = typeof __XRAY_RELEASE__ === 'number' ? __XRAY_RELEASE__ : null;

// The source commit of this build (short hash), from the same plugin; null outside a git checkout or without the plugin.
declare const __XRAY_COMMIT__: string | null | undefined;

export const BUILD_COMMIT: string | null = typeof __XRAY_COMMIT__ === 'string' ? __XRAY_COMMIT__ : null;
