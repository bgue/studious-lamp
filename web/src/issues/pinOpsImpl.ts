// Implementation of the pin view operators (issues/pinOps.ts). They act on the state of the field issues (colouring, pin rules, filter),
// reached through the `field` service; nothing is stored in the project. The query is checked first: a syntax error stops the run with
// the position, a column no issue has is reported but not an error (it reads as NULL, as in the filter box).

import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { applyFilter } from './fieldFilter';
import type { FieldState } from './fieldState';
import { colourName, resolveColour } from './pinRules';
import type { PinRuleOp } from './pinRules';

const fail = (code: 'bad_params' | 'failed', message: string): OpOutcome => ({ ok: false, error: { code, message } });

function stateOf(ctx: OpContext): FieldState | null {
  return (ctx.services.get('field')?.state as FieldState | undefined) ?? null;
}

const plural = (n: number, one: string): string => `${n} ${one}${n === 1 ? '' : 's'}`;

/** Count what the pins show now, for the summary. */
function shown(st: FieldState): { pins: number; total: number } {
  const c = st.compute();
  return { pins: c.pinColours.size, total: c.all.filter((t) => t.pin).length };
}

export const pinsColour: OpImpl<{ by: string }> = {
  execute(ctx, p): OpOutcome {
    const st = stateOf(ctx);
    if (!st) return fail('failed', 'The field issues are not installed.');
    const table = st.compute().table;
    const by = resolveColour(table, p.by);
    if (!by) {
      const cols = ['Type', 'Status', 'Level', ...table.columns().filter((c) => c.source === 'pset' || (c.source === 'core' && c.count > 0 && ['unit', 'part', 'cell', 'priority', 'facility', 'zone', 'system'].includes(c.name))).map((c) => c.name)];
      return fail('bad_params', `by: no issue column "${p.by}". Use ${cols.slice(0, 12).join(', ')}.`);
    }
    st.setColour(by);
    const legend = st.compute().style.legend;
    return { ok: true, value: { by: colourName(by), groups: legend.length }, summary: `Pins coloured by ${colourName(by)}: ${plural(legend.length, 'group')}`, facts: { groups: legend.length } };
  },
};

function rule(op: PinRuleOp, verb: string): OpImpl<{ where: string }> {
  return {
    execute(ctx, p): OpOutcome {
      const st = stateOf(ctx);
      if (!st) return fail('failed', 'The field issues are not installed.');
      const where = p.where.trim();
      if (!where) return fail('bad_params', 'where: give an issue query, such as Type = \'RFI\'.');
      const hit = applyFilter(st.compute().table, where);
      if (hit.error) return fail('bad_params', `where: ${hit.error.message}`);
      st.addRule({ op, where });
      const n = shown(st);
      const note = hit.unknown.length ? `. No issue has: ${hit.unknown.join(', ')}` : '';
      return {
        ok: true,
        value: { matched: hit.rows.length, pinsShown: n.pins, pins: n.total, unknownColumns: hit.unknown },
        summary: `${verb} ${plural(hit.rows.length, 'issue')}: ${n.pins} of ${plural(n.total, 'pin')} show${note}`,
        facts: { matched: hit.rows.length, pinsShown: n.pins },
      };
    },
  };
}

export const pinsHide = rule('hide', 'Hid pins of');
export const pinsShow = rule('show', 'Showed pins of');
export const pinsOnly = rule('only', 'Only pins of');

export const pinsReset: OpImpl<Record<string, never>> = {
  execute(ctx): OpOutcome {
    const st = stateOf(ctx);
    if (!st) return fail('failed', 'The field issues are not installed.');
    st.resetPins();
    const n = shown(st);
    return { ok: true, value: { pinsShown: n.pins }, summary: `Pins reset: ${plural(n.pins, 'pin')} show, coloured by Type`, facts: { pinsShown: n.pins } };
  },
};

export const issuesFilter: OpImpl<{ where: string }> = {
  execute(ctx, p): OpOutcome {
    const st = stateOf(ctx);
    if (!st) return fail('failed', 'The field issues are not installed.');
    const where = (p.where ?? '').trim();
    if (where) {
      const hit = applyFilter(st.compute().table, where);
      if (hit.error) return fail('bad_params', `where: ${hit.error.message}`);
    }
    st.filter = { pick: {}, ...(where ? { query: where } : {}) };
    st.activeSet = null;
    st.emit();
    const c = st.compute();
    return {
      ok: true,
      value: { matched: c.filtered.length, total: c.all.length, unknownColumns: c.result.unknown },
      summary: where ? `Filtered: ${c.filtered.length} of ${plural(c.all.length, 'issue')}${c.result.unknown.length ? `. No issue has: ${c.result.unknown.join(', ')}` : ''}` : `Filter cleared: ${plural(c.all.length, 'issue')}`,
      facts: { matched: c.filtered.length, total: c.all.length },
    };
  },
};

export const issuesSplit: OpImpl<{ on?: boolean; ratio?: number }> = {
  async execute(ctx, p): Promise<OpOutcome> {
    const field = ctx.services.get('field');
    if (!field?.split) return fail('failed', 'The field issues are not installed.');
    if (p.ratio !== undefined && !(p.ratio >= 0.2 && p.ratio <= 0.8)) return fail('bad_params', 'ratio: 0.2 to 0.8.');
    const on = p.on !== false;
    const r = await field.split.set(on, p.ratio);
    return {
      ok: true,
      value: { on: r.on, ratio: r.ratio, orientation: r.orientation },
      summary: r.on ? `Split screen on: the plan beside the 3D view (${r.orientation === 'side' ? 'left and right' : 'top and bottom'}, ratio ${r.ratio})` : 'Split screen off',
      facts: { on: r.on, ratio: r.ratio },
    };
  },
};
