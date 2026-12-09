// The modal a task opens for `ask`, `answer`, `confirm` and for a destructive operator (viewer only). One small dialog, no dependencies.
// Smokes press it through data attributes: [data-task-dialog=kind], [data-task-input], [data-task-btn="Label"], [data-task-cancel].

export type TaskDialogKind = 'ask' | 'answer' | 'confirm' | 'op';

interface Spec {
  kind: TaskDialogKind;
  title: string;
  text: string;
  /** `ask`: the text field's start value; null shows no field. */
  input?: string | null;
  buttons: string[];
  /** The button that Enter presses. */
  primary?: string;
  signal?: AbortSignal;
}

/** Resolves with the button label (and the field text), or null when cancelled, Escape is pressed or the task stops. */
export function openTaskDialog(s: Spec): Promise<{ button: string; text: string } | null> {
  return new Promise((resolve) => {
    const back = document.createElement('div');
    back.dataset.taskDialog = s.kind;
    back.style.cssText = 'position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center';
    const box = document.createElement('div');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.style.cssText = 'background:var(--panel-bg,#1e2228);color:var(--fg,#e6e6e6);border:1px solid var(--border,#444);border-radius:8px;padding:16px;min-width:300px;max-width:min(520px,92vw);font:13px system-ui,sans-serif;box-shadow:0 8px 32px rgba(0,0,0,.5)';
    const h = document.createElement('div');
    h.textContent = s.title;
    h.style.cssText = 'font-weight:600;margin-bottom:8px';
    const p = document.createElement('div');
    p.textContent = s.text;
    p.style.cssText = 'white-space:pre-wrap;margin-bottom:10px';
    box.append(h, p);
    let field: HTMLInputElement | null = null;
    if (s.input !== undefined && s.input !== null) {
      field = document.createElement('input');
      field.type = 'text';
      field.value = s.input;
      field.dataset.taskInput = '1';
      field.style.cssText = 'width:100%;box-sizing:border-box;margin-bottom:10px;padding:5px 7px';
      box.append(field);
    }
    const row = document.createElement('div');
    row.style.cssText = 'display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap';
    let done = false;
    const finish = (r: { button: string; text: string } | null): void => {
      if (done) return;
      done = true;
      document.removeEventListener('keydown', onKey, true);
      s.signal?.removeEventListener('abort', onAbort);
      back.remove();
      resolve(r);
    };
    const onAbort = (): void => finish(null);
    const onKey = (e: KeyboardEvent): void => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finish(null); }
      else if (e.key === 'Enter' && field && document.activeElement === field) { e.preventDefault(); e.stopPropagation(); finish({ button: s.primary ?? s.buttons[0] ?? 'OK', text: field.value }); }
    };
    const cancel = document.createElement('button');
    cancel.textContent = 'Cancel';
    cancel.dataset.taskCancel = '1';
    cancel.addEventListener('click', () => finish(null));
    row.append(cancel);
    for (const b of s.buttons) {
      const btn = document.createElement('button');
      btn.textContent = b;
      btn.dataset.taskBtn = b;
      if (b === (s.primary ?? s.buttons[0])) btn.style.fontWeight = '600';
      btn.addEventListener('click', () => finish({ button: b, text: field?.value ?? '' }));
      row.append(btn);
    }
    box.append(row);
    back.append(box);
    document.body.append(back);
    document.addEventListener('keydown', onKey, true);
    if (s.signal?.aborted) { finish(null); return; }
    s.signal?.addEventListener('abort', onAbort);
    (field ?? (row.lastElementChild as HTMLElement | null))?.focus();
  });
}
