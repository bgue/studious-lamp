// The agent chip (docs/design/agent-mcp.md section 4): a small fixed element at the top right with "Agent connected · Stop", the
// current say line and the "Allow screenshots" toggle (not persisted), and the caption that shows what the agent says. DOM only.

export interface ChipOptions {
  onStop(): void;
  onToggleScreenshots?(on: boolean): void;
  onToggleDestructive?(on: boolean): void;
}

export interface Chip {
  readonly el: HTMLElement;
  setConnected(on: boolean): void;
  setSay(text: string): void;
  showCaption(text: string): void;
  hideCaption(): void;
  allowScreenshots(): boolean;
  setAllowScreenshots(on: boolean): void;
  allowDestructive(): boolean;
  setAllowDestructive(on: boolean): void;
  destroy(): void;
}

export const CHIP_ID = 'xray-agent-chip';
export const CAPTION_ID = 'xray-agent-caption';

const CSS = `
#${CHIP_ID}{position:fixed;top:calc(var(--tb-h,0px) + 6px);right:8px;z-index:30;box-sizing:border-box;max-width:min(320px,calc(100vw - 16px));
 padding:6px 10px;border-radius:8px;background:rgba(18,22,30,.94);color:#e8edf5;border:1px solid #3d4a60;font:12px/1.35 system-ui,sans-serif;
 box-shadow:0 2px 10px rgba(0,0,0,.35);display:none;flex-direction:column;gap:4px}
#${CHIP_ID}.ag-on{display:flex}
#${CHIP_ID} .ag-row{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
#${CHIP_ID} .ag-dot{width:8px;height:8px;border-radius:50%;background:#4cc38a;flex:none}
#${CHIP_ID} button{font:inherit;color:#fff;background:#b3402f;border:0;border-radius:4px;padding:2px 8px;cursor:pointer}
#${CHIP_ID} button:hover{background:#cc4b38}
#${CHIP_ID} label{display:flex;align-items:center;gap:6px;cursor:pointer}
#${CHIP_ID} .ag-say{color:#b9c6da;overflow-wrap:anywhere;max-height:3.9em;overflow:hidden}
#${CHIP_ID} .ag-say:empty{display:none}
#${CAPTION_ID}{position:fixed;left:50%;bottom:56px;transform:translateX(-50%);z-index:29;max-width:min(640px,92vw);box-sizing:border-box;
 padding:8px 14px;border-radius:8px;background:rgba(10,14,22,.82);color:#fff;font:15px/1.35 system-ui,sans-serif;text-align:center;
 pointer-events:none;opacity:0;transition:opacity .2s;overflow-wrap:anywhere}
#${CAPTION_ID}.ag-on{opacity:1}
`;

export function createChip(opts: ChipOptions): Chip {
  if (!document.getElementById('xray-agent-css')) {
    const st = document.createElement('style');
    st.id = 'xray-agent-css';
    st.textContent = CSS;
    document.head.appendChild(st);
  }
  const el = document.createElement('div');
  el.id = CHIP_ID;
  el.setAttribute('role', 'status');
  el.setAttribute('data-help-key', 'Agent chip');
  el.setAttribute('data-help-title', 'Agent chip');

  const row = document.createElement('div');
  row.className = 'ag-row';
  const dot = document.createElement('span');
  dot.className = 'ag-dot';
  const label = document.createElement('span');
  label.textContent = 'Agent connected';
  const sep = document.createElement('span');
  sep.textContent = '·';
  const stop = document.createElement('button');
  stop.type = 'button';
  stop.textContent = 'Stop';
  stop.setAttribute('data-act', 'agent-stop');
  stop.setAttribute('data-help-key', 'Agent chip/Stop');
  stop.setAttribute('data-help-title', 'Stop');
  stop.addEventListener('click', () => opts.onStop());
  row.append(dot, label, sep, stop);

  const lab = document.createElement('label');
  lab.setAttribute('data-help-key', 'Agent chip/Allow screenshots');
  lab.setAttribute('data-help-title', 'Allow screenshots');
  const box = document.createElement('input');
  box.type = 'checkbox';
  box.checked = false;
  box.setAttribute('data-act', 'agent-screenshots');
  box.addEventListener('change', () => opts.onToggleScreenshots?.(box.checked));
  lab.append(box, document.createTextNode('Allow screenshots'));

  const labD = document.createElement('label');
  labD.setAttribute('data-help-key', 'Agent chip/Allow destructive operators');
  labD.setAttribute('data-help-title', 'Allow destructive operators');
  const boxD = document.createElement('input');
  boxD.type = 'checkbox';
  boxD.checked = false;
  boxD.setAttribute('data-act', 'agent-destructive');
  boxD.addEventListener('change', () => opts.onToggleDestructive?.(boxD.checked));
  labD.append(boxD, document.createTextNode('Allow destructive operators'));

  const say = document.createElement('div');
  say.className = 'ag-say';
  say.setAttribute('data-role', 'agent-say');
  el.append(row, lab, labD, say);
  document.body.appendChild(el);

  const cap = document.createElement('div');
  cap.id = CAPTION_ID;
  cap.setAttribute('aria-live', 'polite');
  document.body.appendChild(cap);

  return {
    el,
    setConnected: (on) => el.classList.toggle('ag-on', on),
    setSay: (t) => {
      say.textContent = t;
    },
    showCaption: (t) => {
      cap.textContent = t;
      cap.classList.add('ag-on');
    },
    hideCaption: () => cap.classList.remove('ag-on'),
    allowScreenshots: () => box.checked,
    setAllowScreenshots: (on) => {
      box.checked = on;
    },
    allowDestructive: () => boxD.checked,
    setAllowDestructive: (on) => {
      boxD.checked = on;
    },
    destroy: () => {
      el.remove();
      cap.remove();
    },
  };
}
