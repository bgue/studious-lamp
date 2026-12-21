// The index page of a batch of overhead files (`issues.overhead` with splitBy, `issues.overheadBatch`): one self-contained HTML file that
// links the files with their issue counts. No script, no network request, no person names. Pure; tested in tests/issues-subset.test.ts.

import { contentSecurityPolicy } from './overheadGps';
import { xml } from './overheadSvg';

export interface IndexRow {
  file: string;
  /** What the file is: "Level Deck", "Priority High", the job name. */
  label: string;
  issues: number;
  bytes: number;
  /** One line: the region and the subset. */
  detail: string;
  /** The split picture as a small data URL (command line with --render): a thumbnail next to the link. */
  thumb?: string;
  /** The PNG files that go with the file, linked under it (command line with --render). */
  images?: ReadonlyArray<{ file: string; label: string }>;
  /** With `since`: what is new, changed and no longer listed on the file. */
  since?: { new: number; changed: number; gone: number };
  /** Dispatch mode: how many tasks and opportunistic ("if time") issues the file has. */
  dispatch?: { tasks: number; opportunistic: number };
}

export interface IndexInput {
  title: string;
  modelName: string;
  date: Date;
  rows: readonly IndexRow[];
  /** The date of the earlier pack the files compare with: the table gets New, Changed and Gone columns. */
  sinceDate?: string;
}

const CSS = `body{margin:0;background:#eef0f3;color:#1c2430;font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:900px;margin:0 auto;padding:24px 16px}h1{font-size:20px;margin:0 0 4px}p.m{margin:0 0 16px;color:#566271}
table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #d5dae1}th,td{text-align:left;padding:7px 10px;border-bottom:1px solid #e4e8ed;vertical-align:top}
th{background:#f6f7f9;font-weight:600}td.n,th.n{text-align:right;white-space:nowrap}a{color:#0b5cad}td small{color:#566271}
td.t{width:184px;padding:6px 6px 6px 10px}td.t img{display:block;width:168px;height:auto;border:1px solid #d5dae1;border-radius:3px}td .im{display:block;margin-top:2px;font-size:12px}
@media (prefers-color-scheme:dark){body{background:#12171d;color:#e3e8ee}p.m,td small{color:#9aa6b4}table{background:#1a2129;border-color:#2c3541}th{background:#202833}th,td{border-color:#2c3541}a{color:#7db6f2}}`;

/** The index page. Rows keep the order given. */
/** The detail of a row without the label it repeats (a level split says the level in both). */
function detailOf(r: { label: string; detail?: string }): string {
  const parts = (r.detail ?? '').split(' · ').filter((p) => p && p !== r.label);
  return parts.join(' · ');
}

export function buildIndexHtml(d: IndexInput): string {
  const total = d.rows.reduce((a, r) => a + r.issues, 0);
  const kb = (b: number): string => `${Math.max(1, Math.round(b / 1024))} KB`;
  const thumbs = d.rows.some((r) => r.thumb);
  const sinceCols = d.sinceDate !== undefined;
  const dispatchCols = d.rows.some((r) => r.dispatch);
  const link = (f: string, t: string): string => `<a href="${xml(encodeURI(f))}">${xml(t)}</a>`;
  const rows = d.rows.map((r) => {
    const im = (r.images ?? []).map((i) => `<span class="im">${link(i.file, i.label)}</span>`).join('');
    const pic = thumbs ? `<td class="t">${r.thumb ? `<a href="${xml(encodeURI(r.file))}"><img src="${xml(r.thumb)}" alt="${xml(`Plan and 3D view: ${r.label}`)}" width="168"></a>` : ''}</td>` : '';
    return `<tr>${pic}<td>${link(r.file, r.file)}<br><small>${xml(r.label)}${detailOf(r) ? ` \u00b7 ${xml(detailOf(r))}` : ''}</small>${im}</td><td class="n">${r.issues}</td>${dispatchCols ? `<td class="n">${r.dispatch?.tasks ?? 0}</td><td class="n">${r.dispatch?.opportunistic ?? 0}</td>` : ''}${sinceCols ? `<td class="n">${r.since?.new ?? 0}</td><td class="n">${r.since?.changed ?? 0}</td><td class="n">${r.since?.gone ?? 0}</td>` : ''}<td class="n">${kb(r.bytes)}</td></tr>`;
  }).join('\n');
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${xml(d.title)}</title>
<style>${CSS}</style></head><body><main>
<h1>${xml(d.title)}</h1>
<p class="m">${xml(d.modelName)} · ${d.date.toISOString().slice(0, 10)} · ${d.rows.length} file${d.rows.length === 1 ? '' : 's'}, ${total} issue${total === 1 ? '' : 's'} (an issue shows in each file whose subset holds it)${sinceCols ? `; compared with the pack of ${xml(d.sinceDate!)}` : ''}</p>
<table><thead><tr>${thumbs ? '<th></th>' : ''}<th>File</th><th class="n">Issues</th>${dispatchCols ? '<th class="n">Tasks</th><th class="n">If time</th>' : ''}${sinceCols ? '<th class="n">New</th><th class="n">Changed</th><th class="n">Gone</th>' : ''}<th class="n">Size</th></tr></thead><tbody>
${rows}
</tbody></table></main></body></html>
`;
}
