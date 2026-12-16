// The results of `check` blocks (docs-features/script-checks.md): what each element came to, the counts per rule, and the reports made from
// them (CSV, JSON, the topics of a BCF file). Pure: no DOM, no storage. The task runner makes the rows; the viewer keeps the last run
// (`lastCheckRun`) for the Script tab and for `report.write`.

import { toCsv } from '../tools/csv';

export type CheckResult = 'pass' | 'fail' | 'warning' | 'not checked' | 'error';
export type CheckSeverity = 'error' | 'warning';

/** One element against one rule. */
export interface CheckRow {
  rule: string;
  globalid: string;
  name: string;
  class: string;
  result: CheckResult;
  /** The reason of a fail or warning, the message of an error, what could not be told of a "not checked"; empty for a pass. */
  reason: string;
  /** The line of the `expect` that failed, of the line that had an error, else the line of the rule. */
  line: number;
}

/** The counts of one rule. */
export interface CheckSummary {
  rule: string;
  severity: CheckSeverity;
  pass: number;
  fail: number;
  warning: number;
  notChecked: number;
  error: number;
  total: number;
  line: number;
}

/** What the check blocks of one run found. */
export interface CheckRun {
  checks: CheckSummary[];
  results: CheckRow[];
}

export const emptyRun = (): CheckRun => ({ checks: [], results: [] });

/** The counts of the rows of one rule. */
export function summarise(rule: string, severity: CheckSeverity, line: number, rows: readonly CheckRow[]): CheckSummary {
  const s: CheckSummary = { rule, severity, pass: 0, fail: 0, warning: 0, notChecked: 0, error: 0, total: rows.length, line };
  for (const r of rows) {
    if (r.result === 'pass') s.pass++;
    else if (r.result === 'fail') s.fail++;
    else if (r.result === 'warning') s.warning++;
    else if (r.result === 'not checked') s.notChecked++;
    else s.error++;
  }
  return s;
}

/** The rows of one rule that name an element that is wrong: failures and warnings. */
export const failureIds = (run: CheckRun, rule: string): string[] => {
  const seen = new Set<string>();
  for (const r of run.results) if (r.rule === rule && (r.result === 'fail' || r.result === 'warning') && r.globalid) seen.add(r.globalid);
  return [...seen];
};

/** One line for a rule: "Doors are rated: 12 passed, 3 failed". Zero counts are left out, but the passes always show. */
export function summaryLine(s: CheckSummary): string {
  const parts = [`${s.pass} passed`];
  if (s.fail) parts.push(`${s.fail} failed`);
  if (s.warning) parts.push(`${s.warning} ${s.warning === 1 ? 'warning' : 'warnings'}`);
  if (s.notChecked) parts.push(`${s.notChecked} not checked`);
  if (s.error) parts.push(`${s.error} ${s.error === 1 ? 'error' : 'errors'}`);
  return `${s.rule}: ${parts.join(', ')}`;
}

/** The exit code of a run on the command line: 0 all passed or only warnings, 4 when some element failed or a rule of error severity could
 *  not be worked out for an element (an "error" row): a rule that cannot be evaluated is not a pass. */
export const exitCodeOf = (run: CheckRun): number => (run.checks.some((c) => c.fail > 0 || (c.severity === 'error' && c.error > 0)) ? 4 : 0);

// ------------------------------------------------------------------ reports

export type ReportFormat = 'csv' | 'json' | 'bcf';

export const CSV_COLUMNS = ['rule', 'severity', 'result', 'reason', 'globalid', 'name', 'class', 'line'] as const;

/** The severity of each rule, by name. */
const severityMap = (run: CheckRun): Map<string, CheckSeverity> => new Map(run.checks.map((c) => [c.rule, c.severity] as const));

/** Every result of the run as CSV: rule, severity, result, reason, globalid, name, class, line (a cell that would read as a formula is made text). */
export function reportCsv(run: CheckRun): string {
  const sev = severityMap(run);
  return toCsv(CSV_COLUMNS, run.results.map((r) => [r.rule, sev.get(r.rule) ?? 'error', r.result, r.reason, r.globalid, r.name, r.class, r.line]));
}

/** `{checks, results}` as JSON text. */
export function reportJson(run: CheckRun): string {
  return `${JSON.stringify({ checks: run.checks, results: run.results }, null, 2)}\n`;
}

/** What goes into one BCF topic: a fail or a warning with its element. */
export interface TopicPlan {
  title: string;
  description: string;
  type: string;
  priority: string;
  guid: string;
}

const cut = (t: string, n: number): string => (t.length > n ? `${t.slice(0, n - 1)}…` : t);

/** One topic for each fail or warning row: the title is "<rule>: <reason>", the element is the selection of its viewpoint. No person is named. */
export function topicPlans(run: CheckRun): TopicPlan[] {
  const sev = severityMap(run);
  const out: TopicPlan[] = [];
  for (const r of run.results) {
    if ((r.result !== 'fail' && r.result !== 'warning') || !r.globalid) continue;
    const label = r.name ? `${r.class} ${r.name}`.trim() : r.class;
    out.push({
      title: cut(`${r.rule}: ${r.reason || 'did not pass'}`, 200),
      description: cut(`${label || r.globalid} (${r.globalid}), line ${r.line} of the script. Result: ${r.result}${sev.get(r.rule) === 'warning' ? ' (the rule is a warning)' : ''}.`, 1000),
      type: r.result === 'warning' ? 'Warning' : 'Error',
      priority: r.result === 'warning' ? 'Low' : 'High',
      guid: r.globalid,
    });
  }
  return out;
}

/** A name for a file: letters, digits, dot, dash and underscore; the extension of the format is added when the name has none. */
export function reportFileName(name: string, format: ReportFormat): string {
  const ext = format === 'bcf' ? 'bcf' : format;
  let base = name.trim().replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '-').replace(/\s+/g, '-').replace(/^[.-]+/, '').slice(0, 80);
  if (!base) base = 'check-report';
  const dot = base.lastIndexOf('.');
  const has = dot > 0 && base.slice(dot + 1).toLowerCase() === ext;
  return has ? base : `${base.replace(new RegExp(`\\.(csv|json|bcf|bcfzip)$`, 'i'), '')}.${ext}`;
}
