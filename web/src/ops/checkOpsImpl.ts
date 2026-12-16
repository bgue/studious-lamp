// Implementation of `report.write` (checkOps.ts). The file goes through `ctx.io` (a download in the viewer, a file under --out on the command line).

import { writeBcf } from '../bcf/write';
import { emptyProject, newGuid, nowIso } from '../bcf/model';
import type { BcfTopic } from '../bcf/model';
import { headlessProjectData } from '../bcf/projectFile';
import { BUILTIN_TEMPLATES } from '../issues/fieldModel';
import { lastCheckRun } from '../checks/store';
import { reportCsv, reportFileName, reportJson, topicPlans } from '../checks/results';
import type { CheckRun, ReportFormat } from '../checks/results';
import type { OpImpl, OpOutcome } from './types';

/** The BCF 2.1 file of a run: one topic for each fail or warning, its element the selection of its viewpoint. The author is "unknown": no person is named. */
export async function reportBcf(run: CheckRun): Promise<{ bytes: Uint8Array; topics: number }> {
  const plans = topicPlans(run);
  const now = nowIso();
  const topics: BcfTopic[] = plans.map((p) => {
    const vpGuid = newGuid();
    return {
      guid: newGuid(), topicType: p.type, topicStatus: 'Open', title: p.title, priority: p.priority, labels: ['check'], referenceLinks: [], creationDate: now, creationAuthor: 'unknown',
      description: p.description, headerFiles: [], documentReferences: [], relatedTopics: [], comments: [],
      viewpoints: [{ guid: vpGuid, data: { guid: vpGuid, camera: null, selection: [{ ifcGuid: p.guid }], visibility: null, coloring: [], clipping: [], lines: [] } }],
    };
  });
  const project = { ...emptyProject('2.1'), topics };
  const pd = headlessProjectData(null, null, BUILTIN_TEMPLATES);
  const bytes = await writeBcf(project, '2.1', { templates: pd.templates, project: pd });
  return { bytes, topics: topics.length };
}

export const reportWrite: OpImpl<{ name?: string; format?: ReportFormat }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const run = lastCheckRun();
    if (!run) return { ok: false, error: { code: 'poll_refused', message: 'No check has run yet. Run a script that has a `check` block first.' } };
    const format: ReportFormat = p.format ?? 'csv';
    const file = reportFileName(p.name ?? 'check-report', format);
    let rows = run.results.length;
    let topics = 0;
    let bytes: number;
    if (format === 'csv') {
      const text = reportCsv(run);
      bytes = new TextEncoder().encode(text).length;
      await ctx.io.write(file, text, 'text/csv;charset=utf-8');
    } else if (format === 'json') {
      const text = reportJson(run);
      bytes = new TextEncoder().encode(text).length;
      await ctx.io.write(file, text, 'application/json');
    } else {
      const r = await reportBcf(run);
      topics = r.topics;
      rows = topics;
      bytes = r.bytes.length;
      await ctx.io.write(file, r.bytes, 'application/octet-stream');
    }
    const what = format === 'bcf' ? `${topics} issue${topics === 1 ? '' : 's'}` : `${rows} result${rows === 1 ? '' : 's'}`;
    return { ok: true, value: { file, format, rows, topics, bytes }, summary: `Wrote ${what} to ${file}`, facts: { format, rows, topics, bytes } };
  },
};
