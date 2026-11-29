// Add mode plugin: the chip "Add · N selected · Clear · Done" while the sticky Add mode is on (input/addMode.ts has the rules,
// plugins/topBar.ts the button and the key Shift+A, app.ts the Esc order). Per session: off at start, not in the params,
// share links, saved views or presets. The chip sits under the top bar, so it never covers the gizmo or the bottom bar.

import type { AppPlugin, ViewerApp } from '../app';
import { isAddMode, onAddModeChange, setAddMode } from '../input/addMode';

const CHIP_ID = 'xray-add-chip';
const CSS = `
#${CHIP_ID}{position:absolute;left:8px;top:calc(var(--tb-h,0px) + 8px);z-index:13;box-sizing:border-box;max-width:calc(100% - 16px);
  display:none;align-items:center;gap:4px;padding:3px 4px 3px 12px;border-radius:14px;white-space:nowrap;
  background:var(--sb-bg,#141820);color:var(--sb-fg,#dfe6ee);border:1px solid var(--sb-accent,#3b9cff);
  font:600 12px/1.2 system-ui,-apple-system,'Segoe UI',sans-serif;box-shadow:0 2px 10px rgba(0,0,0,.25);user-select:none;-webkit-user-select:none}
#${CHIP_ID}.on{display:inline-flex}
#${CHIP_ID} .ac-txt{margin-right:4px;overflow:hidden;text-overflow:ellipsis}
#${CHIP_ID} button{font:inherit;color:inherit;background:transparent;border:1px solid transparent;border-radius:11px;padding:3px 9px;margin:0;cursor:pointer;min-height:24px}
#${CHIP_ID} button:hover{background:#243049}
#${CHIP_ID} button:focus-visible{outline:2px solid var(--sb-accent,#3b9cff);outline-offset:1px}
`;

let refreshChip: (() => void) | null = null;

export const addModePlugin: AppPlugin = {
  name: 'addMode',

  install(app: ViewerApp) {
    const stage = app.canvas.parentElement ?? document.body;
    const st = document.createElement('style');
    st.id = 'xray-add-css';
    st.textContent = CSS;
    document.head.appendChild(st);

    const chip = document.createElement('div');
    chip.id = CHIP_ID;
    chip.setAttribute('role', 'status');
    const txt = document.createElement('span');
    txt.className = 'ac-txt';
    const clear = document.createElement('button');
    clear.type = 'button';
    clear.className = 'ac-clear';
    clear.textContent = 'Clear';
    clear.title = 'Empty the selection and stay in Add mode';
    const done = document.createElement('button');
    done.type = 'button';
    done.className = 'ac-done';
    done.textContent = 'Done';
    done.title = 'Leave Add mode (Esc)';
    clear.addEventListener('click', () => app.clearSelection());
    done.addEventListener('click', () => setAddMode(false));
    chip.append(txt, clear, done);
    stage.appendChild(chip);

    const refresh = (): void => {
      const on = isAddMode();
      chip.classList.toggle('on', on);
      if (on) {
        const n = app.selection.length;
        const t = `Add · ${n} selected`;
        if (txt.textContent !== t) txt.textContent = t;
        clear.disabled = n === 0;
      }
      if (on) app.canvas.dataset['addMode'] = '1';
      else delete app.canvas.dataset['addMode'];
    };
    onAddModeChange(refresh);
    refresh();
    refreshChip = refresh;
  },

  onStatic() {
    refreshChip?.();
  },

  onModel() {
    refreshChip?.();
  },
};
