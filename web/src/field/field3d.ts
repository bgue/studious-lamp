// Entry of the second runtime build, `field3d` (vite.field.config.ts): the interactive 3D mini-model of a field page. The page keeps it as gzip +
// base64 and the base runtime (src/field/model3d.ts) starts it when the person taps "Rotate 3D". It is `window.XF3D`.
export { open3d } from './view3d';
export type { View3d, View3dOptions, View3dState } from './view3d';
