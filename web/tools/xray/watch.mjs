// `xray batch ... --watch`: run again when an input file changes. The loop is plain logic with its watcher and timers handed in, so tests can
// fake both (tests/xray-watch.test.ts); `fsWatch` is the real watcher. Nothing here reads a model or writes a file.

/** The clock time of a line: HH:MM:SS, local. */
const clock = (ms) => new Date(ms).toTimeString().slice(0, 8);

/**
 * The watch loop.
 *   files     Map of absolute path -> 'model' | 'list' (the jobs file, the issue lists, the since file are 'list')
 *   run       async ({ run: n, modelChanged }) => { files, issues } for a good run; it throws (its message is the refusal) for a failed one
 *   watch     (paths, onChange(path)) => { close() }; the paths are the files of `files`
 *   log       one line of output
 * Events inside `debounceMs` of each other make one run. A change during a run is kept and makes one more run after it. A path that is not in
 * `files` is ignored (a watcher on a folder reports its neighbours too).
 * Returns { done, stop }: done resolves 0 after stop() (Ctrl-C), once a run in progress has ended.
 */
export function createWatchLoop({ files, run, watch, log, debounceMs = 500, setTimer = setTimeout, clearTimer = clearTimeout, now = Date.now }) {
  let n = 0;
  let running = false;
  let stopped = false;
  let timer = null;
  let pendingModel = false;
  let pending = false;
  let watcher = null;
  let finish;
  const done = new Promise((r) => { finish = r; });

  async function once(modelChanged) {
    running = true;
    n++;
    const t0 = now();
    let line;
    try {
      const r = await run({ run: n, modelChanged });
      line = `[${clock(t0)}] run ${n}: ${r.files} file${r.files === 1 ? '' : 's'} written, ${r.issues ?? 0} issue${r.issues === 1 ? '' : 's'}, ${Math.round(now() - t0)} ms${modelChanged && n > 1 ? ' (model reloaded)' : ''}`;
    } catch (e) {
      line = `[${clock(t0)}] run ${n} failed (${Math.round(now() - t0)} ms): ${e?.message ?? e}`;
    }
    running = false;
    log(line);
    if (stopped) { finish(0); return; }
    if (pending) timer = setTimer(fire, debounceMs); // a change came during the run: one more run, after the same pause
  }

  function fire() {
    timer = null;
    if (stopped) return;
    if (running) return;
    const m = pendingModel;
    pendingModel = false;
    pending = false;
    void once(m);
  }

  function onChange(path) {
    if (stopped) return;
    const kind = files.get(path);
    if (!kind) return;
    pending = true;
    if (kind === 'model') pendingModel = true;
    if (running) return;
    if (timer !== null) clearTimer(timer);
    timer = setTimer(fire, debounceMs);
  }

  function stop() {
    if (stopped) return;
    stopped = true;
    if (timer !== null) { clearTimer(timer); timer = null; }
    watcher?.close();
    if (!running) finish(0);
  }

  return {
    done,
    stop,
    /** Starts watching, then the first run (it does not wait for a change). */
    start() {
      watcher = watch([...files.keys()], onChange);
      pending = false;
      void once(true);
      return done;
    },
  };
}

/**
 * The real watcher: one fs.watch on the folder of each file (a watch on the file itself is lost when an editor saves by writing a new file
 * and renaming it over the old one). A report without a name stands for every watched file of that folder.
 */
export function fsWatch(fsApi, dirnameOf, join) {
  return (paths, onChange) => {
    const byDir = new Map();
    for (const p of paths) { const d = dirnameOf(p); (byDir.get(d) ?? byDir.set(d, []).get(d)).push(p); }
    const handles = [];
    for (const [dir, list] of byDir) {
      const names = new Map(list.map((p) => [p.slice(dir.length + 1), p]));
      const h = fsApi.watch(dir, { persistent: true }, (_ev, name) => {
        if (name == null) { for (const p of list) onChange(p); return; }
        const p = names.get(String(name));
        if (p) onChange(join(dir, String(name)));
      });
      h.on('error', () => undefined);
      handles.push(h);
    }
    return { close() { for (const h of handles) { try { h.close(); } catch { /* closed */ } } } };
  };
}
