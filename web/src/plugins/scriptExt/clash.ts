// Host side of the clash script extension (docs/design/script-extensions.md A.9): what it registers with the viewer at import time.
// The extension itself is pure (src/anim/script/ext/clash/); here it is given the viewer's checks.
//
// penetrations: the analysis of the Penetrations tool, in the scope that tool is set to, so the count a script sees is the count
//   the panel shows (the panel's rows are replaced by the run, as when "Analyse" is pressed; the markers stay as they were).
// clearance: the results the Clearance tool holds from its latest run.
import { setClashEngine } from '../../anim/script/ext/clash/engine';
import { clashSource } from '../../issues/clashRaise';
import { getPenetrations } from '../../ops/featureApis';

setClashEngine({
  penetrations() {
    const pen = getPenetrations();
    if (!pen) return null;
    return pen.analyse().rows;
  },
  clearance: () => clashSource('clearance')?.all() ?? null,
});
