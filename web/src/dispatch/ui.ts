// "Plan who does what": the dispatch planner in the viewer (docs/design/dispatch-planner). Four short steps (who does which kind of issue, people or
// zones, times, what counts), then the plans next to each other with their walks on the plan of the building, and the pages of the one that is chosen.
// The issues are the ones the list shows. The settings are kept in this browser for each project, under a path of their own that is in no export: a
// team is a role, but somebody may type a name. The problem and the solution are files for a solver outside (`xray dispatch`, or any other program).

import type { ViewerApp } from '../app';
import { FX_CSS } from '../issues/fieldExportUi';
import type { FieldTopic } from '../issues/fieldTypes';
import { issueTable } from '../issues/issueTable';
import { issueKey } from '../issues/overheadSince';
import type { OverheadSource } from '../issues/overheadModel';
import { typeLabel } from '../issues/typeWords';
import { runOp } from '../ops/actionBridge';
import { viewerContext } from '../ops/viewerContext';
import { readStored, writeStored } from '../settings/stored';
import { downloadData } from '../tools/download';
import { el } from '../ui/dom';
import { buildProblem, minutesTable, peopleOf } from './build';
import type { Built } from './build';
import { propertyFor, readConfig, suggestTeams } from './config';
import type { DispatchConfig, TeamRow } from './config';
import { NOMINAL_LIMITS, minutesText, nominal, nominalLabel, timesText } from './nominal';
import { builtLine, choosePlan, inputOf, planLine, quickPlan, startConfig } from './opsImpl';
import { DispatchError, checkSolution, readProblem, readSolution } from './read';
import type { CheckedPlan } from './read';
import { backdropOf, walkColour, walksSvg } from './routeMap';
import type { Backdrop } from './routeMap';
import { waitsFor } from './site';
import { PROBLEM_FORMAT } from './types';
import type { Problem, Solution, UnassignedReason } from './types';

export interface DispatchOpen {
  app: ViewerApp;
  source: OverheadSource;
  say(text: string): void;
  /** Said at the top of the first step, such as what was just read in. */
  note?: string;
  /** Read files that came back from site, as Issues > Import field updates and Open BCF do, and open this dialog again. */
  readUpdates(files: File[]): Promise<void>;
  /** An issue that waited can go on (true), or waits again as it did (false). */
  goOn(guid: string, on: boolean): void;
}

const CSS = `
.dp{width:min(860px,100%)}
.dp .fx-bar button{white-space:nowrap}
.dp .dp-steps{display:flex;gap:4px;padding:6px 16px 4px;flex-wrap:wrap}
.dp .dp-steps button{min-height:28px;padding:3px 10px;border-radius:14px;font-size:12px}
.dp .dp-steps button[aria-current=step]{border-color:#1a73e8;background:rgba(26,115,232,.18)}
.dp .dp-page{padding:4px 16px 8px;min-height:250px}
.dp .dp-hint{font-size:12px;opacity:.8;padding:2px 0 6px}
.dp table{border-collapse:collapse;width:100%}
.dp th{text-align:left;font-size:12px;font-weight:600;opacity:.8;padding:2px 8px 4px 0}
.dp td{padding:2px 8px 2px 0;vertical-align:middle}
.dp td.dp-n,.dp th.dp-n{text-align:right;width:1%;white-space:nowrap}
.dp td input[type=text]{min-width:120px}
.dp .dp-scroll{max-height:min(46vh,380px);overflow:auto}
.dp .dp-wait{margin:0 0 10px;padding:6px 10px;border:1px solid var(--border,#3b424b);border-radius:6px}
.dp .dp-wait .dp-scroll{max-height:min(26vh,200px)}
.dp .dp-wait td{overflow-wrap:anywhere}.dp .dp-wait td:last-child{width:1%;text-align:center}.dp .dp-wait th:last-child{white-space:nowrap}
.dp .dp-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;padding:2px 0 8px}
.dp .dp-map{position:relative;border:1px solid var(--border,#3b424b);border-radius:6px;overflow:hidden;background:#fbfbfc;aspect-ratio:520/330}
.dp .dp-map>*{position:absolute;inset:0;width:100%;height:100%}
.dp .dp-map svg{width:100%;height:100%;display:block}
.dp .dp-held{display:flex;flex-wrap:wrap;column-gap:8px}
.dp .dp-nominal{margin-top:8px}.dp .dp-nominal td:not(:first-child){white-space:nowrap}
.dp .dp-two{display:grid;grid-template-columns:minmax(0,1fr) 250px;gap:12px}
.dp .dp-walks{max-height:330px;overflow:auto}
.dp .dp-walks button{display:grid;grid-template-columns:14px 1fr auto;gap:8px;align-items:center;width:100%;text-align:left;border-color:transparent;background:none;padding:4px 6px;min-height:30px}
.dp .dp-walks button[aria-pressed=true]{border-color:#1a73e8;background:rgba(26,115,232,.18)}
.dp .dp-walks i{width:12px;height:12px;border-radius:50%}
.dp .dp-walks span:last-child{font-size:12px;opacity:.8;white-space:nowrap}
@media (max-width:700px){.dp .dp-two{grid-template-columns:1fr}.dp .dp-walks{max-height:none}.dp .fx-bar{flex-wrap:wrap}}
`;

const STEPS = ['Who', 'How many', 'Times', 'What counts', 'Plans'] as const;
const WHY: Record<UnassignedReason, string> = { no_time: 'no time left', no_slot: 'nobody can do it', window: 'outside its times', max_jobs: 'the list is full', after: 'waits for other work', other: 'other' };
/** Not a setting in the registry: the settings of a project stay in this browser. */
const setupPath = (model: string): string => { let h = 0x811c9dc5; for (const ch of model) { h ^= ch.codePointAt(0)!; h = Math.imul(h, 0x01000193) >>> 0; } return `issues.dispatch.setup.${h.toString(16).padStart(8, '0')}`; };

/** The type a line of the teams is about, when it is about one type. */
export const typeOfRow = (r: TeamRow): string | null => { const m = /^type = '((?:[^']|'')*)'$/.exec(r.where); return m ? m[1]!.replace(/''/g, "'") : null; };

/** The settings kept for this project with a line for every type there is now; new ones get the usual team. */
export function mergeTeams(kept: readonly TeamRow[], now: readonly TeamRow[]): TeamRow[] {
  const have = new Set(kept.map((r) => r.where));
  return [...kept, ...now.filter((r) => !have.has(r.where))];
}

let open: { close(): void } | null = null;

export function openDispatch(o: DispatchOpen): void {
  open?.close();
  const src = o.source;
  const topics = src.issues(true).topics as readonly FieldTopic[];
  if (!topics.length) { o.say('There are no issues to plan. Add issues, or clear the filter of the list.'); return; }
  const table = issueTable(topics, src.scene);
  const path = setupPath(src.modelName);
  let c: DispatchConfig;
  try { c = readConfig(readStored(path)); c.teams = mergeTeams(c.teams, suggestTeams(topics, table, src.isPrivate)); } catch { c = startConfig(src, topics); }
  delete c.starts; delete c.issues;
  const discipline = propertyFor(table, ['Discipline', 'Trade', 'Specialty', 'Speciality'], src.isPrivate);
  const zoneWays: Array<[string, string]> = [['level', 'Level'], ...(['Area', 'Zone', 'Unit', 'System'].map((n) => propertyFor(table, [n], src.isPrivate)).filter((x): x is string => !!x).map((x): [string, string] => [x, x]))];
  if (!zoneWays.some(([v]) => v === c.zone_by)) zoneWays.push([c.zone_by, c.zone_by]);
  const counts = new Map<string, number>();
  for (const t of topics) counts.set(t.topicType ?? '', (counts.get(t.topicType ?? '') ?? 0) + 1);

  /** What waits for the office when the dialog opens; ticked ones stay in the list, so that a tick can be taken back. */
  const waiting = topics.flatMap((t) => { const w = waitsFor(t); return w ? [{ t, w, on: false }] : []; });

  const files = viewerContext(o.app, 'ui').model?.files ?? [];

  let step = 0;
  let built: Built | null = null;
  let running: AbortController | null = null;
  /** The plans shown, with the problem they are for. */
  let found: { problem: Problem; solution: Solution; checked: CheckedPlan[]; pick: string } | null = null;
  let only: string | null = null;
  let backdrop: { of: Problem; b: Backdrop | null } | null = null;

  if (!document.getElementById('fx-css')) { const st = el('style', undefined, { id: 'fx-css' }); st.textContent = FX_CSS; document.head.append(st); }
  if (!document.getElementById('dp-css')) { const st = el('style', undefined, { id: 'dp-css' }); st.textContent = CSS; document.head.append(st); }
  const back = el('div', 'fx-back', { 'data-dp': 'backdrop' });
  const box = el('form', 'fx dp', { role: 'dialog', 'aria-label': 'Plan who does what', 'aria-modal': 'true', 'data-dp': 'dialog' });
  back.append(box);
  const button = (text: string, data: string, cls?: string): HTMLButtonElement => el('button', cls, { type: 'button', 'data-dp': data }, text);
  const stepsEl = el('div', 'dp-steps', { role: 'navigation', 'aria-label': 'Steps' });
  const page = el('div', 'dp-page', { 'data-dp': 'page' });
  const msg = el('div', 'fx-msg', { 'data-dp': 'status', 'aria-live': 'polite' });
  const bar = el('progress', undefined, { 'data-dp': 'progress' });
  const closeBtn = button('Close', 'close'), readBtn = button('Read updates…', 'read-updates'), prevBtn = button('Back', 'back'), saveBtn = button('Save problem', 'save-problem'), openBtn = button('Open solution…', 'open-solution'), savePlan = button('Save plans', 'save-solution'), stopBtn = button('Stop', 'stop');
  const nextBtn = el('button', 'fx-go', { type: 'submit', 'data-dp': 'next' }, 'Next');
  const file = el('input', undefined, { type: 'file', accept: '.json,application/json', multiple: '', hidden: '', 'data-dp': 'file' });
  const upd = el('input', undefined, { type: 'file', accept: '.json,.bcfzip,application/json', multiple: '', hidden: '', 'data-dp': 'updates-file' });
  saveBtn.title = 'The problem as a file for a solver outside: xray dispatch solve, or a program of your own';
  readBtn.title = 'What came back from the crews: the .json of Save updates, or the .bcfzip a page sends';
  openBtn.title = 'The solution a solver wrote. Choose its problem file with it when the issues or the settings have changed since';
  const row = el('div', 'fx-bar');
  row.append(msg, bar, closeBtn, readBtn, upd, prevBtn, saveBtn, openBtn, savePlan, stopBtn, nextBtn, file);
  box.append(el('h2', undefined, undefined, 'Plan who does what'), stepsEl, page, row);

  const rebuild = (): void => {
    try { built = buildProblem(inputOf(src, topics, files, Date.now()), c); msg.textContent = builtLine(built); }
    catch (e) { built = null; msg.textContent = e instanceof DispatchError || e instanceof Error ? e.message : 'The plan cannot be set up.'; }
    writeStored(path, c);
    nextBtn.disabled = step === 3 && !built;
    saveBtn.disabled = !built;
  };
  let timer = 0;
  const later = (): void => { window.clearTimeout(timer); timer = window.setTimeout(rebuild, 200); };
  /** The settings changed: plans made before are for another problem. */
  const changed = (): void => { found = null; steps(); later(); };

  const number = (value: number, lo: number, hi: number, by: number, data: string, label: string, on: (v: number) => void, whole = false, then = changed): HTMLInputElement => {
    const i = el('input', undefined, { type: 'number', min: String(lo), max: String(hi), step: String(by), value: String(value), 'data-dp': data, 'aria-label': label });
    i.addEventListener('input', () => { const v = Number(i.value); const ok = i.value !== '' && v >= lo && v <= hi && (!whole || Number.isInteger(v)); i.setAttribute('aria-invalid', String(!ok)); if (ok) { on(v); then(); } });
    return i;
  };
  const labelled = (text: string, ...ctl: Array<HTMLElement | string>): HTMLLabelElement => { const l = el('label'); l.append(`${text} `, ...ctl); return l; };
  const grid = (heads: string[], rows: Array<Array<HTMLElement | string>>): HTMLElement => {
    const t = el('table'), h = el('tr'), scroll = el('div', 'dp-scroll');
    heads.forEach((x, i) => h.append(el('th', i > 0 && i < heads.length ? (x === 'Issues' || x === 'Jobs' ? 'dp-n' : undefined) : undefined, undefined, x)));
    t.append(h);
    for (const r of rows) { const tr = el('tr'); r.forEach((x, i) => { const td = el('td', heads[i] === 'Issues' || heads[i] === 'Jobs' ? 'dp-n' : undefined); td.append(x); tr.append(td); }); t.append(tr); }
    scroll.append(t);
    return scroll;
  };
  const cards = (items: ReadonlyArray<{ v: string; head: string; sub: string }>, now: string, data: string, label: string, on: (v: string) => void): HTMLElement => {
    const g = el('div', 'dp-cards', { role: 'radiogroup', 'aria-label': label });
    for (const it of items) {
      const b = el('button', 'fx-card', { type: 'button', role: 'radio', 'aria-checked': String(it.v === now), 'data-dp': `${data}-${it.v}` });
      b.append(el('b', undefined, undefined, it.head), el('span', undefined, undefined, it.sub));
      b.addEventListener('click', () => on(it.v));
      g.append(b);
    }
    return g;
  };

  // ---- the steps
  const who = (): void => {
    if (o.note) page.append(el('div', 'dp-hint', { 'data-dp': 'note' }, o.note));
    if (waiting.length) {
      const box2 = el('div', 'dp-wait', { 'data-dp': 'waiting', role: 'group', 'aria-label': 'Waiting' });
      box2.append(el('div', 'dp-hint', undefined, `${waiting.length === 1 ? '1 issue waits and stays' : `${waiting.length} issues wait and stay`} out of the plan. Tick what can go on now: it becomes open again.`));
      box2.append(grid(['Issue', 'Why it waits', 'Can go on'], waiting.map((x) => {
        const n = src.numberOf(x.t), tick = el('input', undefined, { type: 'checkbox', 'data-dp': 'go-on', 'aria-label': `#${n} can go on` });
        tick.checked = x.on;
        tick.addEventListener('change', () => { x.on = tick.checked; o.goOn(x.t.guid, x.on); changed(); });
        return [`#${n} ${x.t.title}`, `${x.w.why}${x.w.note ? `. ${x.w.note}` : ''}`, tick];
      })));
      page.append(box2);
    }
    page.append(el('div', 'dp-hint', undefined, `The ${topics.length} issue${topics.length === 1 ? '' : 's'} the list shows. A kind without a team is left out.`));
    page.append(grid(['Kind', 'Issues', 'Team'], c.teams.filter((r) => { const t = typeOfRow(r); return t === null || counts.has(t); }).map((r) => {
      const t = typeOfRow(r);
      const i = el('input', undefined, { type: 'text', maxlength: '80', placeholder: 'left out', 'data-dp': 'team', 'aria-label': `The team for ${t === null ? r.where : typeLabel(t)}` });
      i.value = r.team;
      i.addEventListener('input', () => { r.team = i.value.trim(); if (each && r.team && discipline) r.by ??= discipline; changed(); });
      return [t === null ? r.where : typeLabel(t), t === null ? '' : String(counts.get(t) ?? 0), i];
    })));
    let each = c.teams.some((r) => r.by);
    if (discipline || each) {
      const box1 = el('input', undefined, { type: 'checkbox', 'data-dp': 'each-discipline' });
      box1.checked = each;
      box1.addEventListener('change', () => { each = box1.checked; for (const r of c.teams) if (each && r.team && discipline) r.by = discipline; else delete r.by; changed(); });
      const l = el('label'); l.append(box1, `A team of its own for each ${(discipline ?? 'Discipline').replace(/^.*\./, '')}`);
      page.append(l);
    }
  };
  const howMany = (): void => {
    page.append(cards([{ v: 'people', head: 'People', sub: 'Each person gets one walk' }, { v: 'zones', head: 'Zones', sub: 'Each team gets one walk in each zone' }], c.divide, 'divide', 'Divide the work by', (v) => { c.divide = v as 'people' | 'zones'; found = null; rebuild(); show(); }));
    const start = el('input', undefined, { type: 'text', maxlength: '200', placeholder: 'at the first job', 'data-dp': 'start', 'aria-label': 'Start and end' });
    start.value = c.start;
    start.addEventListener('input', () => { c.start = start.value.trim(); changed(); });
    if (c.divide === 'zones') {
      const s = el('select', undefined, { 'data-dp': 'zone-by', 'aria-label': 'What makes a zone' });
      for (const [v, l] of zoneWays) s.append(el('option', undefined, { value: v }, l));
      s.value = c.zone_by;
      s.addEventListener('change', () => { c.zone_by = s.value; found = null; rebuild(); show(); });
      page.append(labelled('A zone is one', s));
      if (built) page.append(grid(['Zone', 'Jobs'], built.zones.map((z) => [z.label, String(z.jobs)])));
    } else {
      // a team with nobody has no jobs any more, but stays in the list
      const teams = new Map((built?.teams ?? []).map((t) => [t.label, t.jobs]));
      for (const [k, n] of Object.entries(c.people)) if (n === 0 && !teams.has(k)) teams.set(k, 0);
      page.append(grid(['Team', 'Jobs', 'People'], [...teams].map(([label, jobs]) => [label, jobs ? String(jobs) : '', number(peopleOf(c, label), 0, 50, 1, 'people', `People in ${label}`, (v) => { for (const k of Object.keys(c.people)) if (k.toLowerCase() === label.toLowerCase()) delete c.people[k]; if (v !== 1) c.people[label] = v; })])));
    }
    page.append(labelled('Each walk has', number(c.shift_hours, 0.25, 24, 0.25, 'hours', 'Hours for each walk', (v) => { c.shift_hours = v; }), 'hours'), labelled('Start and end at', start), el('div', 'dp-hint', undefined, 'An issue number such as #12, the tag of an element, or x, y in metres.'));
  };
  const times = (): void => {
    const all = minutesTable(c.minutes);
    const of = (kind: string): number => all[Object.keys(all).find((k) => k.toLowerCase() === kind.toLowerCase()) ?? '*'] ?? 15;
    page.append(el('div', 'dp-hint', undefined, 'Used to share out the work; they are not on the pages. An issue with its own estimate keeps it.'));
    page.append(grid(['Kind', 'Jobs', 'Minutes for one'], (built?.kinds ?? []).map((k) => [typeLabel(k.kind), String(k.jobs), number(of(k.kind), 0, 100000, 5, 'minutes', `Minutes for one ${typeLabel(k.kind)}`, (v) => { for (const x of Object.keys(c.minutes)) if (x.toLowerCase() === k.kind.toLowerCase()) delete c.minutes[x]; c.minutes[k.kind] = v; })])));
    page.append(labelled('Walking is', number(c.walking.access_factor, 1, 10, 0.1, 'access', 'Access factor', (v) => { c.walking.access_factor = v; }), 'times the distance along the grid of the building'), el('div', 'dp-hint', undefined, '1 when the way is free; 1.5 when people have to go round a lot.'));
    // these two change what a plan is held against, not the plan
    const keep = (): void => { writeStored(path, c); };
    const held = el('div', 'dp-held');
    held.append(labelled('Compare with up to', number(c.nominal.at_a_time, ...NOMINAL_LIMITS.at_a_time, 1, 'at-a-time', 'Issues at a time from the site office', (v) => { c.nominal.at_a_time = v; }, true, keep), 'at a time from the site office,'),
      labelled('with', number(c.nominal.trip_minutes, ...NOMINAL_LIMITS.trip_minutes, 5, 'trip', 'Minutes to the site office and back', (v) => { c.nominal.trip_minutes = v; }, false, keep), 'minutes there and back'));
    page.append(held);
  };
  const counts4 = (): void => {
    page.append(cards([{ v: 'best', head: 'One plan', sub: 'All the work first, then even, then little walking' }, { v: 'options', head: 'A few to choose from', sub: 'From the least walking to the most even' }], c.goal, 'goal', 'What to make', (v) => { c.goal = v as 'best' | 'options'; found = null; rebuild(); show(); }));
    const order = el('select', undefined, { 'data-dp': 'order', 'aria-label': 'Order in each walk' });
    for (const [v, l] of [['first', 'Priority 1 first, then the shortest way'], ['bands', 'By priority: 1, then 2, then 3'], ['free', 'The shortest way; priority decides only what is left out']] as const) order.append(el('option', undefined, { value: v }, l));
    order.value = c.order;
    order.addEventListener('change', () => { c.order = order.value as DispatchConfig['order']; changed(); });
    page.append(labelled('Order in each walk', order));
    page.append(el('div', 'dp-hint', undefined, 'Quick plan works here and is good, not the best there is. For a stronger one, save the problem, run a solver on it, and open its solution.'));
  };
  const plans = (): void => {
    if (!found) return;
    const { problem, checked } = found;
    const same = (label: string): CheckedPlan[] => checked.filter((x) => x.plan.label === label);
    const headOf = (x: CheckedPlan): string => { const l = x.plan.label; return !l ? (checked.length > 1 ? x.plan.id : 'The plan') : same(l).length > 1 ? `${l} ${same(l).indexOf(x) + 1}` : l; };
    page.append(cards(checked.map((x) => { return { v: x.plan.id, head: headOf(x), sub: x.ok ? planLine({ ...x, plan: { ...x.plan, id: '', label: '' } }).slice(2) : `Not allowed: ${x.broken[0]!.text}` }; }), found.pick, 'plan', 'Plans', (v) => { found!.pick = v; only = null; show(); }));
    const now = checked.find((x) => x.plan.id === found!.pick) ?? checked[0]!;
    if (backdrop?.of !== problem) {
      const ids = new Set(problem.jobs.map((j) => j.id)), guids = new Set<string>();
      for (const t of topics) if (ids.has(issueKey(t)) || ids.has(t.guid)) guids.add(t.guid);
      backdrop = { of: problem, b: backdropOf(src, guids, 520, 330) };
    }
    const two = el('div', 'dp-two'), map = el('div', 'dp-map', { 'data-dp': 'map' }), over = el('div'), walks = el('div', 'dp-walks', { 'data-dp': 'walks' });
    const b = backdrop.b;
    const draw = (): void => { over.replaceChildren(); if (b) over.append(new DOMParser().parseFromString(walksSvg(problem, now.plan, b, only), 'image/svg+xml').documentElement); };
    if (b) map.append(el('img', undefined, { alt: 'The plan of the building with the issues', src: `data:image/svg+xml;charset=utf-8,${encodeURIComponent(b.svg)}` }), over);
    draw();
    for (const r of now.plan.routes) {
      const i = problem.slots.findIndex((s) => s.id === r.slot), s = problem.slots[i];
      if (!s) continue;
      const w = button('', 'walk');
      const dot = el('i'); dot.style.background = walkColour(i);
      const min = Math.round((now.evaluation.routes.get(r.slot)?.finish ?? r.finish) - s.from_minute);
      w.append(dot, el('span', undefined, undefined, s.label), el('span', undefined, undefined, `${r.stops.length} job${r.stops.length === 1 ? '' : 's'}, ${min >= 60 ? `${Math.floor(min / 60)} h ${min % 60} min` : `${min} min`}`));
      w.setAttribute('aria-pressed', 'false');
      w.title = 'Show only this walk';
      w.addEventListener('click', () => { only = only === r.slot ? null : r.slot; for (const x of Array.from(walks.querySelectorAll('button'))) x.setAttribute('aria-pressed', String(x === w && only !== null)); draw(); });
      walks.append(w);
    }
    two.append(map, walks);
    page.append(two);
    if (now.ok) {
      const n = nominal(problem, c.nominal), way = [...now.evaluation.routes.values()].reduce((a, r) => a + r.walk, 0), of = problem.jobs.length;
      const t = grid(['In the same hours', 'Jobs done', 'Sent out', 'On the way'], [
        ['This plan', `${of - now.left.length} of ${of}`, timesText(now.plan.routes.filter((r) => r.stops.length).length), minutesText(way)],
        [nominalLabel(c.nominal), `${n.done} of ${of}`, timesText(n.lots.length), minutesText(n.way)],
      ]);
      t.setAttribute('data-dp', 'nominal'); t.classList.add('dp-nominal');
      page.append(t);
    }
    if (now.left.length) {
      const byId = new Map(problem.jobs.map((j) => [j.id, j])), why = new Map((now.plan.unassigned ?? []).map((u) => [u.job, u.reason]));
      const groups = new Map<string, string[]>();
      for (const id of now.left) { const j = byId.get(id), w = why.get(id), k = w ? WHY[w] : ''; groups.set(k, [...(groups.get(k) ?? []), j?.number !== undefined ? `#${j.number}` : j?.title ?? id]); }
      page.append(el('div', 'dp-hint', { 'data-dp': 'left' }, [...groups].map(([k, l]) => `Left out${k ? `, ${k}` : ''}: ${l.slice(0, 20).join(', ')}${l.length > 20 ? ` and ${l.length - 20} more` : ''}.`).join(' ')));
    }
    msg.textContent = '';
    nextBtn.disabled = !now.ok;
  };

  const steps = (): void => {
    stepsEl.replaceChildren(...STEPS.map((name, i) => {
      const b = button(name, `step-${i + 1}`);
      if (i === step) b.setAttribute('aria-current', 'step');
      b.disabled = !!running || (i === 4 && !found);
      b.addEventListener('click', () => { step = i; show(); });
      return b;
    }));
  };
  const show = (): void => {
    steps();
    page.replaceChildren();
    page.toggleAttribute('inert', !!running);
    if (step < 4) { window.clearTimeout(timer); rebuild(); }
    [who, howMany, times, counts4, plans][step]!();
    closeBtn.hidden = !!running;
    prevBtn.hidden = step === 0 || !!running;
    readBtn.hidden = step !== 0 || !!running;
    saveBtn.hidden = step !== 3 || !!running;
    openBtn.hidden = step !== 3 || !!running;
    savePlan.hidden = step !== 4 || !!running;
    stopBtn.hidden = !running; bar.hidden = !running; stopBtn.disabled = false;
    nextBtn.hidden = !!running;
    nextBtn.textContent = step < 3 ? 'Next' : step === 3 ? 'Quick plan' : 'Make the pages';
  };

  const run = async (what: string, work: (signal: AbortSignal, progress: (done: number, total: number, text?: string) => void) => Promise<string | null>): Promise<void> => {
    const ac = new AbortController();
    running = ac;
    show();
    bar.removeAttribute('value');
    msg.textContent = what;
    let said: string | null = null;
    try { said = await work(ac.signal, (done, total, text) => { if (total > 0) { bar.max = total; bar.value = Math.min(done, total); } if (text) msg.textContent = text; }); }
    catch (e) { said = e instanceof DispatchError ? e.message : `It did not work: ${e instanceof Error ? e.message : 'error'}`; }
    running = null;
    if (!document.body.contains(back)) return;
    show();
    if (said) msg.textContent = said;
  };
  const take = (problem: Problem, solution: Solution): void => {
    const checked = checkSolution(problem, solution);
    if (!checked.length) throw new DispatchError(`There is no plan in it${solution.message ? `: ${solution.message.slice(0, 200)}` : '.'}`);
    const pick = checked.find((x) => x.ok && x.plan.id === solution.recommended) ?? checked.find((x) => x.ok) ?? checked[0]!;
    found = { problem, solution, checked, pick: pick.plan.id };
    only = null;
    step = 4;
  };

  box.addEventListener('submit', (e) => {
    e.preventDefault();
    if (running) return;
    if (step < 3) { step++; show(); return; }
    if (step === 3) {
      window.clearTimeout(timer); rebuild();
      if (!built) return;
      const p = built.problem;
      void run('Working out the plan…', async (signal, progress) => {
        const s = await quickPlan(p, 10, signal, (n, of) => progress(n - 1, of, of > 1 ? `Working out plan ${n} of ${of}…` : undefined));
        if (!s) return 'Stopped.';
        if (s.outcome === 'failed') return s.message ?? 'No plan was found.';
        take(p, s);
        return null;
      });
      return;
    }
    if (!found) return;
    const f = found;
    void run('Making the pages…', async (signal, progress) => {
      const plan = choosePlan(f.solution, f.checked, f.pick);
      // the operator reads its two files from here and saves the zip as a download
      const text = { problem: JSON.stringify(f.problem), solution: JSON.stringify(f.solution) };
      const io = {
        read: (ref: { $file: string }) => Promise.resolve({ name: `${ref.$file}.json`, bytes: new TextEncoder().encode(text[ref.$file as 'problem' | 'solution']) }),
        write: (name: string, data: Uint8Array | string, mime?: string) => { downloadData(name, data as BlobPart, mime ?? 'application/octet-stream'); return Promise.resolve(); },
      };
      const r = await runOp(o.app, 'dispatch.pages', { problem: { $file: 'problem' }, solution: { $file: 'solution' }, plan: plan.plan.id, listSize: c.list_size }, 'ui', { signal, progress, io });
      if (!r.ok) return r.error.code === 'cancelled' ? 'Stopped. Nothing was saved.' : r.error.message;
      o.say(r.summary ?? 'The pages are saved.');
      return r.summary ?? null;
    });
  });
  const base = src.modelName.replace(/\.ifc$/i, '').replace(/[^\w.-]+/g, '-');
  saveBtn.addEventListener('click', () => { window.clearTimeout(timer); rebuild(); if (!built) return; downloadData(`${base}-dispatch-problem.json`, `${JSON.stringify(built.problem, null, 1)}\n`, 'application/json'); msg.textContent = 'Saved. Run a solver on it, then open its solution here.'; });
  savePlan.addEventListener('click', () => { if (found) downloadData(`${base}-dispatch-solution.json`, `${JSON.stringify(found.solution, null, 1)}\n`, 'application/json'); });
  readBtn.addEventListener('click', () => { upd.value = ''; upd.click(); });
  upd.addEventListener('change', () => { const l = Array.from(upd.files ?? []); if (l.length) void o.readUpdates(l); });
  openBtn.addEventListener('click', () => { file.value = ''; file.click(); });
  file.addEventListener('change', () => {
    const files = Array.from(file.files ?? []).slice(0, 2);
    if (!files.length) return;
    void (async () => {
      try {
        const texts = await Promise.all(files.map((f) => f.text()));
        const own = texts.find((t) => t.slice(0, 2000).includes(PROBLEM_FORMAT)), sol = texts.find((t) => t !== own);
        if (!sol) throw new DispatchError('That is the problem file. Choose the solution, or both together.');
        const s = readSolution(sol), p = own ? readProblem(own) : built?.problem;
        if (!p) throw new DispatchError('Choose the problem file and the solution together.');
        if (s.problem_id !== p.id) throw new DispatchError(own ? 'These two files do not belong together.' : 'The issues or the settings have changed since this problem was saved. Choose the problem file and the solution together.');
        take(p, s);
        show();
      } catch (e) { msg.textContent = e instanceof Error ? e.message : 'The file cannot be read.'; }
    })();
  });
  prevBtn.addEventListener('click', () => { step = Math.max(0, step - 1); show(); });
  stopBtn.addEventListener('click', () => { stopBtn.disabled = true; msg.textContent = 'Stopping…'; running?.abort(); });

  const close = (): void => { running?.abort(); window.clearTimeout(timer); back.remove(); document.removeEventListener('keydown', onKey, true); open = null; };
  const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); if (!running) close(); } };
  document.addEventListener('keydown', onKey, true);
  back.addEventListener('pointerdown', (e) => { if (e.target === back && !running) close(); });
  closeBtn.addEventListener('click', close);
  open = { close };
  show();
  document.body.append(back);
  nextBtn.focus({ preventScroll: true });
}
