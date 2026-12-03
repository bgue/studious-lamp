// The partitions dialog (docs/design/partitions.md, J2): the schemes with their coverage, the tag prefix to confirm, the cluster gap with the
// cluster counts at half, at and at twice the gap, switches for the derived schemes, and the rename of a cell. DOM only; the work is in
// `runtime.ts`. Works at phone width: one column, rows wrap.

import { el } from '../ui/dom';
import type { PartitionRuntime } from './runtime';
import type { PartitionScheme, SchemeKind } from './types';

const STYLE_ID = 'partitions-dialog-style';
const CSS = `
.pt-back { position: fixed; inset: 0; z-index: 70; background: rgba(6,8,12,.55); display: flex; align-items: flex-start; justify-content: center; padding: 5vh 12px 12px; }
.pt-box { background: var(--panel, #161b22); color: var(--sb-fg, #dfe6ee); border: 1px solid #2d3748; border-radius: 10px; width: min(760px, 100%); max-height: 90vh; overflow-y: auto; padding: 14px 16px; box-sizing: border-box; font: 13px/1.4 system-ui, -apple-system, 'Segoe UI', sans-serif; display: flex; flex-direction: column; gap: 10px; }
.pt-box h3 { margin: 0; font-size: 15px; }
.pt-box h4 { margin: 0 0 4px; font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: #8d99a8; }
.pt-note { color: #8d99a8; font-size: 12px; }
.pt-row { display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; }
.pt-scheme { border: 1px solid #262d3a; border-radius: 8px; padding: 6px 8px; display: flex; flex-direction: column; gap: 4px; }
.pt-scheme > button.pt-head { all: unset; cursor: pointer; display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: center; min-height: 28px; }
.pt-name { font-weight: 600; }
.pt-tag { font-size: 11px; padding: 0 7px; border-radius: 9px; border: 1px solid #2d3748; line-height: 18px; }
.pt-tag.path { background: #1f4a7a; border-color: #3b9cff; color: #fff; }
.pt-bar { flex: 1 1 80px; min-width: 60px; height: 6px; border-radius: 3px; background: #262d3a; overflow: hidden; }
.pt-bar > i { display: block; height: 100%; background: #3b9cff; }
.pt-cells { display: flex; flex-direction: column; gap: 3px; max-height: 240px; overflow-y: auto; }
.pt-cell { display: flex; gap: 6px; align-items: center; }
.pt-cell input { flex: 1 1 120px; min-width: 0; background: #0e1218; color: inherit; border: 1px solid #262d3a; border-radius: 4px; padding: 3px 6px; font: inherit; }
.pt-cell span.n { color: #8d99a8; font-size: 11px; min-width: 3.5em; text-align: right; }
.pt-box button.pt-btn { font: inherit; font-size: 12px; min-height: 32px; padding: 3px 12px; border-radius: 6px; border: 1px solid #2d3748; background: transparent; color: inherit; cursor: pointer; }
.pt-box button.pt-btn.primary { background: #1f4a7a; border-color: #3b9cff; color: #fff; }
.pt-box button.pt-btn:disabled { opacity: .45; cursor: default; }
.pt-counts { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; }
.pt-counts b { font-variant-numeric: tabular-nums; }
.pt-slider { width: 100%; min-height: 28px; }
.pt-ex { color: #8d99a8; font-size: 11px; overflow-wrap: anywhere; }
@media (max-width: 700px) { .pt-back { padding: 2vh 8px 8px; } .pt-box { padding: 10px 12px; max-height: 96vh; } }
`;

const CELL_LIST_CAP = 100;
const GAP_MIN = 0.5;
const GAP_MAX = 40;
const DERIVED: ReadonlyArray<[SchemeKind, string]> = [['tagPrefix', 'Tag prefix as the unit'], ['xyCluster', 'XY clusters as the unit'], ['elevationBand', 'Elevation bands as the part']];
const pct = (x: number): string => `${Math.round(x * 100)}%`;
const ROLE_TEXT: Record<string, string> = { unit: 'unit', part: 'part', cell: 'cell', facet: 'facet' };

export interface PartitionsDialog { close(): void; readonly element: HTMLElement }

export function openPartitionsDialog(rt: PartitionRuntime, o: { parent?: HTMLElement; onClose?: () => void } = {}): PartitionsDialog {
  if (!document.getElementById(STYLE_ID)) {
    const s = document.createElement('style');
    s.id = STYLE_ID;
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const back = el('div', 'pt-back', { role: 'dialog', 'aria-label': 'Partitions', 'data-partitions-dialog': '' });
  const box = el('div', 'pt-box');
  back.appendChild(box);
  (o.parent ?? document.body).appendChild(back);

  let busy = true;
  let error = '';
  let openScheme: string | null = null;
  let gap = rt.params().clusterGap;
  let timer: ReturnType<typeof setTimeout> | null = null;
  let closed = false;

  const run = (patch: Parameters<PartitionRuntime['compute']>[0]): void => {
    busy = true;
    error = '';
    render();
    rt.compute(patch).then(() => { busy = false; }, (e: unknown) => { busy = false; error = e instanceof Error ? e.message : 'The partitions could not be computed.'; }).finally(() => { if (!closed) render(); });
  };

  const close = (): void => {
    if (closed) return;
    closed = true;
    if (timer) clearTimeout(timer);
    off();
    back.remove();
    document.removeEventListener('keydown', onKey, true);
    o.onClose?.();
  };
  const onKey = (e: KeyboardEvent): void => {
    if (e.key === 'Escape' && !(e.target instanceof HTMLInputElement && e.target.dataset['cell'] !== undefined && e.target.value !== e.target.defaultValue)) { e.stopPropagation(); close(); }
  };
  document.addEventListener('keydown', onKey, true);
  back.addEventListener('mousedown', (e) => { if (e.target === back) close(); });
  const off = rt.onChange(() => { if (!busy && !closed) render(); });

  function schemeRow(s: PartitionScheme): HTMLElement {
    const live = s.cells.filter((c) => !c.retired).length;
    const wrap = el('div', 'pt-scheme', { 'data-scheme': s.id });
    const head = el('button', 'pt-head', { type: 'button', 'aria-expanded': String(openScheme === s.id), 'data-act': 'scheme-toggle' });
    head.append(el('span', 'pt-name', undefined, s.label === s.kind ? s.kind : `${s.label} (${s.kind})`));
    head.append(el('span', `pt-tag${s.inPath ? ' path' : ''}`, undefined, s.inPath ? `in path: ${ROLE_TEXT[s.role]}` : s.role === 'facet' ? 'facet' : `not in path (${ROLE_TEXT[s.role]})`));
    head.append(el('span', 'pt-note', undefined, `${s.origin} · ${live} cell${live === 1 ? '' : 's'} · ${pct(s.coverage)} of elements`));
    const bar = el('span', 'pt-bar');
    const fill = el('i');
    fill.style.width = pct(s.coverage);
    bar.appendChild(fill);
    head.appendChild(bar);
    head.addEventListener('click', () => { openScheme = openScheme === s.id ? null : s.id; render(); });
    wrap.appendChild(head);
    if (openScheme === s.id) {
      const list = el('div', 'pt-cells', { 'data-cells': s.id });
      for (const c of s.cells.filter((x) => !x.retired).slice(0, CELL_LIST_CAP)) {
        const row = el('div', 'pt-cell');
        const inp = el('input', undefined, { type: 'text', value: c.name, 'data-cell': c.key, 'aria-label': `Name of cell ${c.key}`, maxlength: '120' });
        inp.defaultValue = c.name;
        const commit = (): void => {
          const v = inp.value.trim();
          if (!v || v === c.name) { inp.value = c.name; return; }
          if (rt.rename(s.id, c.key, v)) render();
        };
        inp.addEventListener('change', commit);
        inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); commit(); } });
        row.append(inp, el('span', 'n', undefined, String(c.count)));
        list.appendChild(row);
      }
      if (live > CELL_LIST_CAP) list.appendChild(el('div', 'pt-note', undefined, `${live - CELL_LIST_CAP} more cells are not listed`));
      wrap.append(el('div', 'pt-note', undefined, 'Rename a cell: the name stays through every re-run and shows in the issue paths.'), list);
    }
    return wrap;
  }

  function render(): void {
    if (closed) return;
    const keep = box.scrollTop;
    box.textContent = '';
    box.appendChild(el('h3', undefined, undefined, 'Partitions: where an element or an issue is'));
    const run0 = rt.last();
    const set = rt.current();
    if (busy) box.appendChild(el('div', 'pt-note', { 'data-pt-status': 'busy' }, set ? 'Computing again…' : 'Computing the partitions…'));
    else if (error) box.appendChild(el('div', 'pt-note', { 'data-pt-status': 'error', style: 'color:#ff8a80' }, error));
    if (set && run0) {
      box.appendChild(el('div', 'pt-note', { 'data-pt-status': 'done' }, `${set.profile} model, ${run0.report.elements.toLocaleString('en')} elements, ${Math.round(run0.report.ms)} ms in ${run0.slices} slice${run0.slices === 1 ? '' : 's'} (longest ${Math.round(run0.maxSliceMs)} ms).`));
      const list = el('div', undefined, { 'data-schemes': '', style: 'display:flex;flex-direction:column;gap:6px' });
      box.appendChild(el('h4', undefined, undefined, 'Schemes'));
      for (const s of set.schemes) list.appendChild(schemeRow(s));
      if (!set.schemes.length) list.appendChild(el('div', 'pt-note', undefined, 'No scheme covers this model.'));
      box.appendChild(list);
      if (set.skipped.length) box.appendChild(el('div', 'pt-note', { 'data-skipped': '' }, `Not available: ${set.skipped.map((k) => `${k.kind} (${k.reason})`).join('; ')}`));

      // tag prefix
      const sug = run0.extras.tagSuggestion;
      const confirmed = set.params.tagPattern !== null;
      if (sug || confirmed) {
        const sec = el('div', 'pt-scheme', { 'data-section': 'tag-prefix' });
        sec.appendChild(el('h4', undefined, undefined, 'Tag prefix'));
        if (confirmed) {
          sec.appendChild(el('div', 'pt-note', undefined, 'The tag prefix is confirmed and is the unit where no file scheme covers 80% of the elements.'));
          const b = el('button', 'pt-btn', { type: 'button', 'data-act': 'tag-unconfirm' }, 'Stop using the confirmed prefix');
          b.disabled = busy;
          b.addEventListener('click', () => run({ tagPattern: null }));
          sec.appendChild(b);
        } else if (sug) {
          sec.appendChild(el('div', undefined, undefined, `Suggested: ${sug.label} (score ${Math.round(sug.score * 100) / 100}). It enters the path only after you confirm it.`));
          for (const c of sug.cells.slice(0, 8)) sec.appendChild(el('div', 'pt-ex', { 'data-tag-cell': c.value }, `${c.value} · ${c.count} elements · e.g. ${c.examples.join(', ')}`));
          if (sug.cells.length > 8) sec.appendChild(el('div', 'pt-ex', undefined, `${sug.cells.length - 8} more`));
          const b = el('button', 'pt-btn primary', { type: 'button', 'data-act': 'tag-confirm' }, 'Confirm tag prefix');
          b.disabled = busy;
          b.addEventListener('click', () => run({ tagPattern: sug.pattern }));
          sec.appendChild(b);
        }
        box.appendChild(sec);
      } else if (run0.extras.tagSkipped) box.appendChild(el('div', 'pt-note', { 'data-tag-skipped': '' }, `Tag prefix: ${run0.extras.tagSkipped}`));

      // cluster gap
      const cs = el('div', 'pt-scheme', { 'data-section': 'clusters' });
      cs.appendChild(el('h4', undefined, undefined, 'XY clusters'));
      const label = el('label', 'pt-row', { 'data-gap-label': '' });
      label.append(el('span', undefined, undefined, 'Cluster gap'), el('b', undefined, { 'data-gap-value': '' }, `${gap} m`));
      const slider = el('input', 'pt-slider', { type: 'range', min: String(GAP_MIN), max: String(GAP_MAX), step: '0.5', value: String(gap), 'data-gap': '', 'aria-label': 'Cluster gap in metres' });
      slider.addEventListener('input', () => {
        gap = Number(slider.value);
        (label.querySelector('[data-gap-value]') as HTMLElement).textContent = `${gap} m`;
        if (timer) clearTimeout(timer);
        timer = setTimeout(() => run({ clusterGap: gap }), 300);
      });
      cs.append(label, slider);
      const cc = run0.extras.clusterCounts;
      if (cc) {
        const counts = el('div', 'pt-counts', { 'data-cluster-counts': '' });
        const count = (label: string, n: number, key: string): HTMLElement => {
          const sp = el('span', undefined, { 'data-count': key }, `${label}: `);
          sp.appendChild(el('b', undefined, undefined, String(n)));
          return sp;
        };
        counts.append(count('Half the gap', cc.half, 'half'), count('This gap', cc.at, 'at'), count('Twice the gap', cc.twice, 'twice'));
        cs.append(counts, el('div', 'pt-note', undefined, cc.half === cc.at && cc.at === cc.twice ? 'The counts agree: the result is stable.' : 'The counts differ: the clusters depend on the gap.'));
      } else cs.appendChild(el('div', 'pt-note', { 'data-no-clusters': '' }, 'XY clusters did not run: a file scheme or a confirmed tag prefix already covers the unit. Switch them on below to compare.'));
      box.appendChild(cs);

      // switches
      const sw = el('div', 'pt-scheme', { 'data-section': 'switches' });
      sw.appendChild(el('h4', undefined, undefined, 'Use even when the file states one'));
      for (const [kind, text] of DERIVED) {
        const l = el('label', 'pt-row');
        const c = el('input', undefined, { type: 'checkbox', 'data-on': kind });
        c.checked = set.params.on.includes(kind);
        c.disabled = busy;
        c.addEventListener('change', () => run({ on: c.checked ? [...set.params.on.filter((k) => k !== kind), kind] : set.params.on.filter((k) => k !== kind) }));
        l.append(c, el('span', undefined, undefined, text));
        sw.appendChild(l);
      }
      box.appendChild(sw);
    }
    const bar = el('div', 'pt-row', { style: 'justify-content:flex-end' });
    const done = el('button', 'pt-btn', { type: 'button', 'data-act': 'partitions-close' }, 'Close');
    done.addEventListener('click', close);
    bar.appendChild(done);
    box.appendChild(bar);
    box.scrollTop = keep;
  }

  render();
  if (rt.current()) busy = false;
  if (rt.current()) render();
  else rt.ensure().then(() => { busy = false; }, (e: unknown) => { busy = false; error = e instanceof Error ? e.message : 'The partitions could not be computed.'; }).finally(() => { if (!closed) render(); });
  return { close, element: back };
}
