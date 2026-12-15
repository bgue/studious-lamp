// A task run with no viewer (the `xray run-task` command, tests): operators run through the registry with the headless context; films,
// the camera and the person's dialogs are not there. `ask`, `answer` and `confirm` take the `answers` in order, else their defaults;
// a destructive operator needs `yes`.

import type { OpRegistry, OpContext, OpParams } from '../../ops/types';
import type { CompileOptions, ParamValue } from './compiler';
import { runTask } from './task';
import type { TaskIo, TaskResult } from './task';

export interface HeadlessTaskOptions {
  ctx: OpContext;
  ops: OpRegistry;
  params?: Record<string, ParamValue>;
  /** Answers in order for `ask` (the text), `answer` (a button) and `confirm` (yes or no). */
  answers?: string[];
  yes?: boolean;
  /** `use "Name"` libraries: name -> script text. */
  libraries?: Record<string, string>;
  log?(line: string): void;
  signal?: AbortSignal;
  maxSeconds?: number;
  /** Statements the task may run (default TASK_LIMITS.maxSteps). */
  maxSteps?: number;
}

export async function runTaskHeadless(text: string, o: HeadlessTaskOptions): Promise<TaskResult> {
  const answers = [...(o.answers ?? [])];
  const signal = o.signal ?? new AbortController().signal;
  const lib = o.libraries ?? {};
  const io: TaskIo = {
    signal,
    now: () => Date.now(),
    say: (l) => o.log?.(l),
    sleep: (ms, sig) => new Promise<void>((resolve) => {
      if (sig.aborted) { resolve(); return; }
      const t = setTimeout(done, ms);
      function done(): void { clearTimeout(t); sig.removeEventListener('abort', done); resolve(); }
      sig.addEventListener('abort', done);
    }),
    runOp: (id, params: OpParams, x) => o.ops.run(id, params, o.ctx, { ...(x.confirmed ? { confirmed: true } : {}), ...(x.exported ? { scriptExport: true } : {}) }),
    ask: async (_q, def) => answers.shift() ?? def ?? null,
    answer: async (_t, buttons) => { const a = answers.shift(); return a === undefined ? buttons[0] ?? null : buttons.find((b) => b.toLowerCase() === a.toLowerCase()) ?? a; },
    confirm: async () => { const a = answers.shift(); return a === undefined ? false : /^(y|yes|true|ok)/i.test(a); },
    confirmOp: async () => !!o.yes,
  };
  return runTask(text, {
    ops: o.ops,
    ...(o.params ? { params: o.params } : {}),
    library: (n) => lib[n] ?? Object.entries(lib).find(([k]) => k.toLowerCase() === n.trim().toLowerCase())?.[1] ?? null,
    libraryNames: () => Object.keys(lib),
  } satisfies CompileOptions, io, { ...(o.maxSeconds ? { maxSeconds: o.maxSeconds } : {}), ...(o.maxSteps ? { maxSteps: o.maxSteps } : {}) });
}
