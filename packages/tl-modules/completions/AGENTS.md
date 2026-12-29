# AGENTS.md — tl-mod-completions

Read the root `AGENTS.md` first. These rules add to it.

- `_kit.py` is generated: change `schema/modules/completions/` and run `just gen`.
- A rule no declaration can say is in `handlers/`; a command calls route code, never the other way.
- Events are facts: a correction is a new event.
