// Field import dialog (design 4.2, 4.4): file, column mapping, options, tag property choice, import. DOM only; the work is in
// importParse / importMap / tagIndex / stepTagSource / importPlan. Piece C mounts it: `createImportDialog(host, extras)`.

import { el } from '../ui/dom';
import type { ColumnMapping, FieldHost, FieldImportPort, ImportOptions, ImportReport, ImportTarget, LengthUnit, ParsedImport, TagTier } from './fieldTypes';
import { ImportLimitError, formatOfName, parseIssueListAsync } from './importParse';
import { CHECK_BELOW, DEFAULT_SET, cleanName, detectMapping, recallMapping, rememberMapping, samplesOf, sourceNameOf } from './importMap';
import { levelFn, planImportAsync, tagsOf } from './importPlan';
import { countSources, sourcesLine } from './importSources';
import type { LevelFn } from './importPlan';
import { ledgerData, logCancelled, logImport, reportOf } from './importLog';
import type { LogConsole } from './importLog';
import { DEFAULT_TIERS, modelTagSource, scanTags } from './tagIndex';
import type { TagScanX } from './tagIndex';
import { loadSampleIssueList, pickerLists } from './sampleLists';
import { importSchemaText, referenceMarkdown } from './importSchema';
import { importSchemaText2, referenceMarkdown2 } from './importSchema2';
import type { ImportSchemaFormat } from './importSchema';
import { stepExtra } from './stepTagSource';
import type { StepSourceFile, StepTagStats } from './stepTagSource';

export interface ImportDialogExtras {
  /** The IFC bytes of the loaded model (src/ifcsave/source.ts `sourcesOf`), when still available. Absent: only the 24 loaded properties are searched. */
  ifcSources?: () => StepSourceFile[];
  /** For the remembered mapping (per source name). Default: window.localStorage when usable. */
  storage?: { getItem(k: string): string | null; setItem(k: string, v: string): void } | null;
  console?: LogConsole;
  /** Level derivation; default is piece A's fieldLevel. */
  level?: (model: ReturnType<FieldHost['model']>) => LevelFn;
  /** Name of the loaded model (a sample's name selects its sample lists). Default: none, so the picker offers every list. */
  modelName?: () => string;
  /** Where the dialog goes. Default: document.body. */
  parent?: HTMLElement;
  /** The source tree of the loaded model, for the `upstreamId` anchor. */
  sourceIndex?: () => import('./importPlan').PlanCtx['sourceIndex'];
}

const TARGET_LABEL: Array<[Exclude<ImportTarget, { pset: string; prop: string }>, string]> = [
  ['ignore', 'Ignore'], ['externalId', 'External id'], ['title', 'Title'], ['description', 'Description'], ['type', 'Type'], ['status', 'Status'], ['priority', 'Priority'],
  ['dueDate', 'Due date'], ['labels', 'Labels'], ['level', 'Level'], ['tag', 'Tag (element)'], ['globalId', 'GlobalId'], ['x', 'X'], ['y', 'Y'], ['z', 'Z'], ['lat', 'Latitude'],
  ['source', 'Source (system of the issue)'], ['upstreamId', 'Upstream id (source tree)'], ['space', 'Room (IfcSpace name or number)'], ['lon', 'Longitude'], ['elevation', 'Elevation'], ['person', 'Person (dropped unless kept)'],
];
const PSET_PREFIX = 'pset:';
const encode = (t: ImportTarget): string => (typeof t === 'string' ? t : `${PSET_PREFIX}${t.pset}\u0000${t.prop}`);
const decode = (v: string): ImportTarget => {
  if (!v.startsWith(PSET_PREFIX)) return v as ImportTarget;
  const [pset = DEFAULT_SET, prop = ''] = v.slice(PSET_PREFIX.length).split('\u0000');
  return { pset, prop };
};

/** Hand a generated text to the browser as a file. */
function downloadText(format: ImportSchemaFormat, version: 1 | 2 = 1): void {
  const { text, name, mime } = version === 2 ? importSchemaText2(format) : importSchemaText(format);
  const url = URL.createObjectURL(new Blob([text], { type: mime }));
  const a = el('a', undefined, { href: url, download: name });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** The format row: `Format and schema...` shows the reference in the dialog, the two buttons download the schema and a CSV template. */
function formatRow(): HTMLElement {
  const wrap = el('div', undefined, { 'data-import': 'format', style: 'margin:0 0 8px' });
  const help = el('button', undefined, { 'data-act': 'import-format', type: 'button' }, 'Format and schema...');
  const schema = el('button', undefined, { 'data-act': 'import-schema', type: 'button' }, 'Download schema');
  const csv = el('button', undefined, { 'data-act': 'import-template', type: 'button' }, 'Download CSV template');
  const schema2 = el('button', undefined, { 'data-act': 'import-schema-2', type: 'button' }, 'Download schema (version 2)');
  const csv2 = el('button', undefined, { 'data-act': 'import-template-2', type: 'button' }, 'Download CSV template (version 2)');
  const panel = el('pre', 'xt-note', { 'data-import': 'format-help', style: 'display:none;white-space:pre-wrap;max-height:40vh;overflow:auto;margin:6px 0 0' });
  help.addEventListener('click', () => {
    if (!panel.textContent) panel.textContent = `${referenceMarkdown()}\n---\n${referenceMarkdown2()}\nFull guide: docs-features/issue-import.md, manual section 15.3a.`;
    panel.style.display = panel.style.display === 'none' ? 'block' : 'none';
  });
  schema.addEventListener('click', () => downloadText('json-schema'));
  csv.addEventListener('click', () => downloadText('csv-template'));
  schema2.addEventListener('click', () => downloadText('json-schema', 2));
  csv2.addEventListener('click', () => downloadText('csv-template', 2));
  wrap.append(help, ' ', schema, ' ', csv, ' ', schema2, ' ', csv2, panel);
  return wrap;
}

function defaultStorage(): ImportDialogExtras['storage'] {
  try { return typeof localStorage === 'undefined' ? null : localStorage; } catch { return null; }
}

const opt = (value: string, label: string, selected = false): HTMLOptionElement => {
  const o = el('option', undefined, { value }, label);
  o.selected = selected;
  return o;
};

export function createImportDialog(host: FieldHost, extras: ImportDialogExtras = {}): FieldImportPort {
  const out: LogConsole = extras.console ?? console;
  let open: HTMLElement | null = null;

  const port: FieldImportPort = {
    open(file) {
      open?.remove();
      return new Promise<ImportReport | null>((resolve) => {
        const storage = extras.storage === undefined ? defaultStorage() : extras.storage;
        const signal = { cancelled: false };
        const back = el('div', 'kx-backdrop', { role: 'dialog', 'aria-label': 'Import issue list', 'data-field-import': '' });
        open = back;
        const box = el('div', 'xt-import', { style: 'background:var(--panel,#1e1e1e);color:inherit;max-width:880px;max-height:90vh;overflow:auto;margin:5vh auto;padding:16px;border-radius:8px' });
        back.appendChild(box);
        (extras.parent ?? document.body).appendChild(back);

        let settled = false;
        const finish = (r: ImportReport | null): void => {
          if (settled) return;
          settled = true;
          back.remove();
          document.removeEventListener('keydown', onKey, true);
          if (open === back) open = null;
          if (!r) logCancelled(file.name, out);
          resolve(r);
        };
        const cancel = (): void => { signal.cancelled = true; finish(null); };
        const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.stopPropagation(); cancel(); } };
        document.addEventListener('keydown', onKey, true);
        back.addEventListener('mousedown', (e) => { if (e.target === back) cancel(); });

        box.appendChild(el('h3', undefined, undefined, `Import issue list: ${file.name}`));
        // Sample lists: pick one to replace the file by it (the dialog is rebuilt for that list; its result is this call's result).
        const lists = pickerLists(extras.modelName?.() ?? '');
        if (lists.length) {
          const row = el('label', 'xt-note', { style: 'display:block;margin:0 0 8px' }, 'Sample lists ');
          const pick = el('select', undefined, { 'data-import': 'sample-lists', 'aria-label': 'Sample lists' });
          pick.append(opt('', 'Choose a sample list...', true));
          for (const l of lists) { const o = opt(l.id, l.text); o.title = l.description; pick.appendChild(o); }
          pick.addEventListener('change', () => {
            const id = pick.value;
            if (!id) return;
            pick.disabled = true;
            void loadSampleIssueList(id).then((f) => {
              if (!f || settled) { pick.disabled = false; pick.value = ''; if (!f) status.textContent = 'The sample list could not be loaded.'; return; }
              settled = true;
              back.remove();
              document.removeEventListener('keydown', onKey, true);
              if (open === back) open = null;
              void port.open({ name: f.name, text: new TextDecoder().decode(f.bytes) }).then(resolve);
            });
          });
          row.appendChild(pick);
          box.appendChild(row);
        }
        box.appendChild(formatRow());
        const status = el('div', 'xt-note', { 'data-import-status': '' }, 'Reading the file...');
        box.appendChild(status);
        const closeRow = (): void => {
          const b = el('button', undefined, { 'data-act': 'import-close' }, 'Close');
          b.addEventListener('click', cancel);
          box.appendChild(b);
        };

        const t0 = performance.now();
        parseIssueListAsync(formatOfName(file.name), file.text, (d, n) => { status.textContent = `Reading rows ${d} of ${n}...`; })
          .then((parsed) => build(parsed, performance.now() - t0))
          .catch((err: unknown) => {
            status.textContent = err instanceof ImportLimitError ? err.message : 'The file could not be read. Nothing was imported.';
            status.setAttribute('data-import-error', '');
            closeRow();
          });

        function build(parsed: ParsedImport, parseMs: number): void {
          const model = host.model();
          const storeys = (model?.storeys ?? []).map((s) => s.name);
          let source = parsed.meta?.sourceName ?? sourceNameOf(file.name);
          let mapping: ColumnMapping[] = recallMapping(storage ?? null, source, detectMapping(parsed, { storeys, templates: host.templates() }));
          const o: ImportOptions = { ...(parsed.meta?.sources ? { sources: parsed.meta.sources.map((e) => ({ name: e.name, ...(e.system ? { system: e.system } : {}), ...(e.recordUrl ? { recordUrl: e.recordUrl } : {}), ...(e.complete ? { complete: true } : {}) })) } : {}), source, mapping, frame: parsed.meta?.frame ?? 'ifc', unit: parsed.meta?.units ?? 'm', defaultType: 'Punch', tagProperties: [], tiers: [...DEFAULT_TIERS], updateStatus: false, keepPeople: false };
          let scan: TagScanX | null = null;
          let scanMs = 0;
          let chosen: string[] = [];

          const nProps = parsed.rows.reduce((n, r) => n + (r.props?.length ?? 0), 0), nLinks = parsed.rows.reduce((n, r) => n + (r.links?.length ?? 0), 0);
          status.textContent = `${parsed.rows.length} rows, ${parsed.columns.length} columns${parsed.errors.length ? `, ${parsed.errors.length} rows could not be read` : ''}${nProps || nLinks ? `; ${nProps} typed properties and ${nLinks} links read` : ''}.`;

          // options
          const form = el('div', 'xt-import-options');
          const field = (label: string, input: HTMLElement): void => {
            const l = el('label', undefined, { style: 'display:inline-block;margin:0 12px 6px 0' }, `${label} `);
            l.appendChild(input);
            form.appendChild(l);
          };
          const srcIn = el('input', undefined, { type: 'text', value: source, 'data-import': 'source' });
          srcIn.addEventListener('change', () => { source = srcIn.value.trim() || source; o.source = source; showSources(); });
          const srcLabel = el('label', undefined, { style: 'display:inline-block;margin:0 12px 6px 0' }, 'Source ');
          srcLabel.appendChild(srcIn);
          form.appendChild(srcLabel);
          // several sources in one file: listed read-only with their rows (text only); the name box is then the default for rows naming none
          const srcList = el('div', 'xt-note', { 'data-import': 'sources' });
          const showSources = (): void => {
            const col = mapping.find((m) => m.target === 'source')?.column;
            const list = parsed.meta?.sources || col ? countSources(parsed.rows, (r) => r.source ?? (col ? (r.cells[col] ?? '') : ''), srcIn.value.trim() || source) : [];
            srcList.textContent = list.length > 1 ? `Sources in this file: ${sourcesLine(list)}` : '';
            srcLabel.firstChild!.textContent = list.length > 1 ? 'Default source ' : 'Source ';
          };
          const typeIn = el('input', undefined, { type: 'text', value: o.defaultType, 'data-import': 'type' });
          typeIn.addEventListener('change', () => { o.defaultType = typeIn.value.trim() || o.defaultType; });
          field('Default type', typeIn);
          form.appendChild(srcList);
          const frameSel = el('select', undefined, { 'data-import': 'frame' });
          frameSel.append(opt('ifc', 'IFC project coordinates', o.frame === 'ifc'), opt('viewer', 'Viewer coordinates', o.frame === 'viewer'));
          frameSel.addEventListener('change', () => { o.frame = frameSel.value as 'ifc' | 'viewer'; });
          field('Frame of x, y, z', frameSel);
          const unitSel = el('select', undefined, { 'data-import': 'unit' });
          unitSel.append(opt('m', 'm', o.unit === 'm'), opt('mm', 'mm', o.unit === 'mm'), opt('ft', 'ft', o.unit === 'ft'));
          unitSel.addEventListener('change', () => { o.unit = unitSel.value as LengthUnit; });
          field('Unit', unitSel);
          const checkBox = (label: string, set: (v: boolean) => void, key: string): void => {
            const c = el('input', undefined, { type: 'checkbox', 'data-import': key });
            c.addEventListener('change', () => set(c.checked));
            field(label, c);
          };
          checkBox('Update status from file', (v) => { o.updateStatus = v; }, 'updateStatus');
          // format 2: the link template and the complete list
          const recIn = el('input', undefined, { type: 'text', value: parsed.meta?.recordUrl ?? '', placeholder: 'https://system.example.com/items/{externalId}', 'data-import': 'recordUrl', title: 'Applies to every row; {source} is the source of the row.', style: 'min-width:260px' });
          recIn.addEventListener('change', () => { o.recordUrl = recIn.value.trim() || undefined; });
          if (parsed.meta?.recordUrl) o.recordUrl = parsed.meta.recordUrl;
          if (parsed.meta?.system) o.system = parsed.meta.system;
          field('Record link', recIn);
          const closeLabel = el('label', undefined, { style: 'display:none;margin:0 12px 6px 0' }, 'Close what the file no longer lists ');
          const closeBox = el('input', undefined, { type: 'checkbox', 'data-import': 'closeMissing' });
          closeBox.addEventListener('change', () => { o.closeMissing = closeBox.checked; });
          closeLabel.appendChild(closeBox);
          const completeBox = el('input', undefined, { type: 'checkbox', 'data-import': 'complete' });
          completeBox.checked = parsed.meta?.complete === true;
          if (completeBox.checked) { o.complete = true; closeLabel.style.display = 'inline-block'; }
          completeBox.addEventListener('change', () => { o.complete = completeBox.checked || undefined; closeLabel.style.display = completeBox.checked ? 'inline-block' : 'none'; if (!completeBox.checked) { o.closeMissing = undefined; closeBox.checked = false; } });
          field('The file lists every issue of the source', completeBox);
          form.appendChild(closeLabel);
          checkBox("Keep people's names", (v) => { o.keepPeople = v; }, 'keepPeople');
          box.appendChild(form);

          // mapping table
          const table = el('table', 'xt-import-map', { 'data-import': 'mapping', style: 'width:100%;border-collapse:collapse' });
          table.appendChild(el('thead')).appendChild(el('tr')).append(el('th', undefined, undefined, 'Column'), el('th', undefined, undefined, 'Samples'), el('th', undefined, undefined, 'Target'), el('th', undefined, undefined, 'Sure'));
          const body = table.appendChild(el('tbody'));
          const warn = el('div', 'xt-note', { 'data-import': 'warn' });
          const refresh = (): void => {
            o.mapping = mapping;
            const hasId = mapping.some((m) => m.target === 'externalId');
            warn.textContent = hasId ? '' : 'No external id column: a second import of this file will double the list.';
            tagBtn.disabled = !mapping.some((m) => m.target === 'tag');
            showSources();
          };
          mapping.forEach((m, idx) => {
            const tr = body.appendChild(el('tr', undefined, { 'data-col': m.column }));
            tr.appendChild(el('td', undefined, undefined, m.column));
            tr.appendChild(el('td', undefined, undefined, samplesOf(parsed, m.column).join(' | ')));
            const sel = el('select', undefined, { 'data-target': m.column });
            const cur = encode(m.target);
            for (const [v, label] of TARGET_LABEL) sel.appendChild(opt(v, label, cur === v));
            const own = typeof m.target === 'object' ? m.target : { pset: DEFAULT_SET, prop: cleanName(m.column) };
            if (own.prop) sel.appendChild(opt(encode(own), `Property ${own.pset}.${own.prop}`, typeof m.target === 'object'));
            const sure = el('td', undefined, undefined, m.confidence < CHECK_BELOW ? 'check' : '');
            sel.addEventListener('change', () => {
              mapping = mapping.map((x, i) => (i === idx ? { column: x.column, target: decode(sel.value), confidence: 1 } : x));
              sure.textContent = '';
              scan = null;
              refresh();
            });
            tr.appendChild(el('td')).appendChild(sel);
            tr.appendChild(sure);
          });
          box.appendChild(table);
          box.appendChild(warn);

          // tag property
          const tagBox = el('div', 'xt-import-tags', { 'data-import': 'tags' });
          const tagInfo = el('div', 'xt-note');
          const tagList = el('div');
          const tagBtn = el('button', undefined, { 'data-act': 'import-scan' }, 'Find the tag property');
          const renderTags = (): void => {
            tagList.textContent = '';
            if (!scan) return;
            tagInfo.textContent = `${scan.distinctTags} tags, ${scan.scanned} elements searched in ${scan.ms} ms.`;
            const ordered = [...scan.candidates.filter((c) => chosen.includes(c.property)).sort((a, b) => chosen.indexOf(a.property) - chosen.indexOf(b.property)), ...scan.candidates.filter((c) => !chosen.includes(c.property))];
            if (!ordered.length) tagList.appendChild(el('div', 'xt-note', undefined, 'No element property holds these tags. Rows are placed by coordinates.'));
            for (const c of ordered) {
              const line = el('div', undefined, { 'data-candidate': c.property });
              const cb = el('input', undefined, { type: 'checkbox' });
              cb.checked = chosen.includes(c.property);
              cb.addEventListener('change', () => { chosen = cb.checked ? [...chosen, c.property] : chosen.filter((p) => p !== c.property); o.tagProperties = chosen; renderTags(); });
              const up = el('button', undefined, { title: 'Earlier' }, '↑');
              const dn = el('button', undefined, { title: 'Later' }, '↓');
              const move = (d: number): void => {
                const i = chosen.indexOf(c.property), j = i + d;
                if (i < 0 || j < 0 || j >= chosen.length) return;
                const next = [...chosen];
                [next[i], next[j]] = [next[j]!, next[i]!];
                chosen = next; o.tagProperties = chosen; renderTags();
              };
              up.addEventListener('click', () => move(-1));
              dn.addEventListener('click', () => move(1));
              const ex = c.examples.map((e) => `${e.tag} -> ${e.element}`).join('; ');
              line.append(cb, el('span', undefined, undefined, ` ${c.property}: ${c.oneToOne} one-to-one, ${c.ambiguous} ambiguous, ${Math.round(c.coverage * 100)}% `), up, dn, el('span', 'xt-note', undefined, ` ${ex}`));
              tagList.appendChild(line);
            }
          };
          const tierRow = el('div');
          for (const t of ['exact', 'loose', 'zeros', 'token'] as TagTier[]) {
            const c = el('input', undefined, { type: 'checkbox', 'data-tier': t });
            c.checked = o.tiers.includes(t);
            c.disabled = t === 'exact';
            c.addEventListener('change', () => { o.tiers = (['exact', 'loose', 'zeros', 'token'] as TagTier[]).filter((x) => (x === t ? c.checked : o.tiers.includes(x))); scan = null; tagList.textContent = ''; });
            const l = el('label', undefined, { style: 'margin-right:10px', title: t === 'zeros' ? 'P-0101 and P-101 count as the same tag. Off by default: in many plants they are two pumps.' : '' }, ` ${t}`);
            l.prepend(c);
            tierRow.appendChild(l);
          }
          tagBtn.addEventListener('click', async () => {
            const tags = tagsOf(parsed, o);
            if (!model) { tagInfo.textContent = 'No model is loaded: rows are placed by coordinates.'; return; }
            tagBtn.disabled = true;
            tagInfo.textContent = 'Searching the model...';
            const files = extras.ifcSources?.() ?? [];
            let stepStats: StepTagStats | null = null;
            try {
              scan = await scanTags(tags, modelTagSource(model), {
                tiers: o.tiers, signal,
                onProgress: (d, n) => { tagInfo.textContent = `Searching the model: ${d} of ${n} elements...`; },
                ...(files.length ? { extra: stepExtra(files, model, { signal, onProgress: (d, n) => { tagInfo.textContent = `Searching the IFC text: ${Math.round((d / n) * 100)}%`; } }, (s) => { stepStats = s; }) } : {}),
              });
            } finally { tagBtn.disabled = false; }
            if (signal.cancelled) return;
            scanMs = scan.ms;
            chosen = [...scan.suggested];
            o.tagProperties = chosen;
            renderTags();
            tagInfo.textContent += files.length ? ` The IFC text was searched too (${(stepStats as StepTagStats | null)?.hitProps ?? 0} matching properties).` : ' Only the first 24 properties of each element are loaded; no IFC file text is available to search the rest.';
          });
          tagBox.append(el('h4', undefined, undefined, 'Anchor by tag'), tierRow, tagBtn, tagInfo, tagList);
          box.appendChild(tagBox);

          // actions
          const actions = el('div', undefined, { style: 'margin-top:12px' });
          const go = el('button', undefined, { 'data-act': 'import-go', class: 'primary' }, 'Import');
          const stop = el('button', undefined, { 'data-act': 'import-cancel' }, 'Cancel');
          stop.addEventListener('click', cancel);
          go.addEventListener('click', async () => {
            go.disabled = true;
            tagBtn.disabled = true;
            o.mapping = mapping;
            o.source = (srcIn.value.trim() || source);
            // the partitions are computed here on first use (in slices); the issues get their location from them
            status.textContent = 'Locating the issues...';
            const locator = host.locator ? await host.locator() : null;
            if (signal.cancelled) return;
            const tp = performance.now();
            const ctx = {
              topics: host.topics(), model, georef: host.georef(), level: extras.level ? extras.level(model) : levelFn(model), author: host.author(), now: host.now(),
              newGuid: () => host.newGuid(), nextPinNumber: () => host.nextPinNumber(), templates: host.templates(),
              ...(locator ? { locator } : {}),
              ...(extras.sourceIndex ? { sourceIndex: extras.sourceIndex() } : {}),
            };
            const plan = await planImportAsync(parsed, o, scan, ctx, { signal, onProgress: (d, n) => { status.textContent = `Planning rows ${d} of ${n}...`; } });
            if (!plan || signal.cancelled) return;
            const planMs = performance.now() - tp;
            const ta = performance.now();
            if (plan.templates) host.setTemplates?.(plan.templates);
            host.adopt(plan.create, plan.update);
            const adoptMs = performance.now() - ta;
            const report = reportOf(plan, { file: file.name, format: parsed.format, source: o.source, ms: { parse: parseMs, scan: scanMs, plan: planMs, adopt: adoptMs }, ...(parsed.meta?.validation ? { validation: parsed.meta.validation } : {}) });
            logImport(report, out);
            host.record('issue.import', ledgerData(report));
            rememberMapping(storage ?? null, o.source, mapping);
            finish(report);
          });
          actions.append(go, stop);
          box.appendChild(actions);
          refresh();
        }
      });
    },
  };
  return port;
}
