// Typed readers for the features that are still reached through their `window.__xray*` global and have no entry in `app.services` yet. The
// one place the operators read them; when a feature provides a service, change its getter here and the operators follow. Browser only.

import type { ClassifyApi } from '../plugins/classify';

type Globals = Window & typeof globalThis;
const w = (): Globals | undefined => (typeof window === 'undefined' ? undefined : (window as Globals));

export const getClassifyApi = (): ClassifyApi | undefined => w()?.__xrayClassify;
export const getTopBar = (): Window['__xrayTopBar'] => w()?.__xrayTopBar;
export const getPenetrations = (): Window['__xrayPenetrations'] => w()?.__xrayPenetrations;
export const getIfcSave = (): Window['__xrayIfcSave'] => w()?.__xrayIfcSave;
export const getCleanup = (): Window['__xrayCleanup'] => w()?.__xrayCleanup;
export const getGantt = (): Window['__xrayGantt'] => w()?.__xrayGantt;
export const getSchedule4d = (): Window['__xray4dSchedule'] => w()?.__xray4dSchedule;
export const getCinematic = (): import('../plugins/cinematic').Cinematic | undefined => (w() as (Globals & { __cinematic?: import('../plugins/cinematic').Cinematic }) | undefined)?.__cinematic;
export const getIdentity = (): Window['__xrayIdentity'] => w()?.__xrayIdentity;
export const getMarkup = (): Window['__xrayMarkup'] => w()?.__xrayMarkup;
export const getPointCloud = (): Window['__xrayPointCloud'] => w()?.__xrayPointCloud;
export const getRevision = (): Window['__xrayRevision'] => w()?.__xrayRevision;
export const getViewModes = (): Window['__xrayViewModes'] => w()?.__xrayViewModes;
export const getImaging = (): Window['__xrayImaging'] => w()?.__xrayImaging;
/** The clearance tool's scripting object (plugins/measure.ts); it is not declared on `Window`. */
export const getClearance = (): { readonly enabled: boolean; setEnabled(on: boolean): void } | undefined => (w() as (Globals & { __xrayClearance?: { readonly enabled: boolean; setEnabled(on: boolean): void } }) | undefined)?.__xrayClearance;
export const getConfigApi = (): Window['__xrayConfig'] => w()?.__xrayConfig;
export const getSheets = (): Window['__xraySheets'] => w()?.__xraySheets;
