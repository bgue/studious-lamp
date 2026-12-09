// Run a script through the score player. Pure apart from the player it is given (src/anim/score.ts getScorePlayer()).

import type { Cue, Score, ScorePlayerApi } from '../score';
import { compileScript } from './compiler';
import type { CompileOptions } from './compiler';
import { formatDiagnostic } from './diagnostics';
import { internalDiagnostic, splitSource } from './trace';
import type { ScriptDiagnostic } from './diagnostics';
import { parseScript } from './parser';
import { prepareScript } from './prepare';
import type { ExtHost } from './ext/types';

export interface RunHooks {
  /** The script line of the cue that started, or null when playback ended. */
  onLine?(line: number | null, cue?: Cue): void;
  onEnd?(): void;
}

export interface RunResult {
  ok: boolean;
  /** For the status line. */
  message: string;
  errors: ScriptDiagnostic[];
  score: Score | null;
  /** When the score player threw: a run-phase diagnostic with the JS error in its trace. `errors` stays the compile diagnostics. */
  failure?: ScriptDiagnostic;
}

export const NO_PLAYER_MESSAGE = 'The score player is not available in this build, so the script cannot run.';

/** Compile `text` and hand the score to `player`. Never throws. */
export function runScript(text: string, opts: CompileOptions, player: ScorePlayerApi | null, hooks: RunHooks = {}): RunResult {
  const { score, errors, task } = compileScript(text, opts);
  if (task && !errors.some((e) => e.severity === 'error')) return { ok: false, message: 'This script is a task (its first line is `script task`). Run it with Run task, not as a film.', errors, score: null };
  if (!score) {
    const first = errors.find((e) => e.severity === 'error');
    return { ok: false, message: first ? formatDiagnostic(first) : 'The script has errors.', errors, score: null };
  }
  if (!player) return { ok: false, message: NO_PLAYER_MESSAGE, errors, score };
  if (score.cues.length === 0) return { ok: false, message: 'The script makes no steps: nothing to play.', errors, score };
  let started = false;
  try {
    started = player.play(score, {
      onCue: (cue) => hooks.onLine?.(cue.line ?? null, cue),
      onEnd: () => {
        hooks.onLine?.(null);
        hooks.onEnd?.();
      },
    });
  } catch (e) {
    const failure = internalDiagnostic(e, { line: 1 }, 'run', splitSource(text));
    failure.code = 'run.player-failed';
    failure.message = `The player failed: ${e instanceof Error ? e.message : String(e)}`;
    failure.hint = 'The script compiled; the score player threw while starting it.';
    return { ok: false, message: failure.message, errors, score, failure };
  }
  if (!started) return { ok: false, message: 'The player did not start (it may be busy).', errors, score };
  return { ok: true, message: `Playing: ${score.cues.length} step${score.cues.length === 1 ? '' : 's'}, ${Math.round(score.duration * 10) / 10} seconds.`, errors, score };
}

/** Run always prepares first (docs/design/script-extensions.md A.8): what the extensions need is worked out, then the script is compiled with it. */
export async function runScriptPrepared(text: string, opts: CompileOptions, player: ScorePlayerApi | null, host: ExtHost, hooks: RunHooks = {}): Promise<RunResult> {
  const prepared = await prepareScript(parseScript(text).program, host);
  return runScript(text, { ...opts, prepared: { ...opts.prepared, ...prepared } }, player, hooks);
}
