// The page parts of "what is new since the last pack" (overheadSince.ts has the comparison): the ring round a pin, the legend, the Since
// column, the "New and changed only" checkbox and the list of issues no longer listed. Strings only; issue text goes through xml().
// Nothing here appears when `OverheadData.since` is absent, so a page made without `since` is as it always was.

import type { OverheadData } from './overheadModel';
import type { Mark } from './overheadSince';
import { sinceCell, sinceText } from './overheadSince';
import { xml } from './overheadSvg';

export const RING_COLOUR = '#ff9f0a';

/** The ring of a pin: solid for new, dashed for changed. In the pin's own pixels, outside the halo. Inline style, so that no look or selection rule changes it. */
export function pinRing(m: Mark | undefined, r: number): string {
  if (!m) return '';
  return `<circle class="xo-rg" r="${r}" style="fill:none;stroke:${RING_COLOUR};stroke-width:2.4${m === 'changed' ? ';stroke-dasharray:3.5 2.5' : ''}"/>`;
}

/** The attribute of a pin group or table row that the "New and changed only" rule reads. */
export const markAttr = (m: Mark | undefined): string => (m ? ` data-sn="${m === 'new' ? 'n' : 'c'}"` : '');

/** Which of the two rings the page uses: its legend lists those. */
export function ringKinds(d: OverheadData): Mark[] {
  const s = d.since;
  if (!s) return [];
  return [...(s.counts.new ? ['new' as const] : []), ...(s.counts.changed ? ['changed' as const] : [])];
}

const RING_LABEL: Record<Mark, string> = { new: 'New (solid ring)', changed: 'Changed (dashed ring)' };
export const ringLabel = (m: Mark): string => RING_LABEL[m];

/** A swatch of the ring for an HTML legend. */
export const ringSwatch = (m: Mark): string => `<svg class="xo-rgs" width="14" height="14" viewBox="-7 -7 14 14" aria-hidden="true"><circle r="5" style="fill:none;stroke:${RING_COLOUR};stroke-width:2${m === 'changed' ? ';stroke-dasharray:3 2' : ''}"/></svg>`;

/** The legend spans of the rings, for the strip and the GPS page legend. */
export const ringLegend = (d: OverheadData): string => ringKinds(d).map((m) => `<span>${ringSwatch(m)}${xml(ringLabel(m))}</span>`).join('');

/** The text of the meta strip. */
export const metaText = (d: OverheadData): string => (d.since ? sinceText(d.since) : '');

export const SINCE_CSS = `.xo-sn{margin:14px 0 6px;font-size:13px}.xo-sn label{display:inline-flex;gap:6px;align-items:center;cursor:pointer;min-height:28px}
.xo-rgs{vertical-align:-2px;margin-right:4px}
ul.xo-gone{margin:0 0 8px;padding-left:20px;font-size:13px}
body.xo-new .xo-pin:not([data-sn]){display:none}body.xo-new #xo-table tbody tr:not([data-sn]){display:none}`;

export const SINCE_SCRIPT = `(function(){var c=document.getElementById('xo-newonly');if(!c)return;c.addEventListener('change',function(){document.body.classList.toggle('xo-new',c.checked)})})();`;

/** The checkbox, above the table. Empty without `since`. */
export const sinceControls = (d: OverheadData): string => (d.since ? '<p class="xo-sn"><label><input type="checkbox" id="xo-newonly"> New and changed only</label></p>' : '');

/** The list of the issues no longer listed, under the table. Empty when there are none. */
export function goneBlock(d: OverheadData): string {
  const g = d.since?.gone ?? [];
  if (!g.length) return '';
  return `<h2>No longer listed (${g.length})</h2><ul class="xo-gone" id="xo-gone">${g.map((x) => `<li>${x.n ? `#${x.n} ` : ''}${xml(x.title)}${x.status ? ` (last status ${xml(x.status)})` : ''}</li>`).join('')}</ul>`;
}

/** The inline script and style of the page, and the pieces to put in the markup. */
export function sincePart(d: OverheadData, what: 'css' | 'controls' | 'gone' | 'script'): string {
  if (!d.since) return '';
  switch (what) {
    case 'css': return `\n${SINCE_CSS}`;
    case 'controls': return sinceControls(d);
    case 'gone': return goneBlock(d);
    case 'script': return `<script>${SINCE_SCRIPT}</script>`;
  }
}

export { sinceCell };
