# P2-FIELD-T09: the grammar parse (pure, with a provided test)

Status: ready (r3 2026-12-19; no S2a dependency)
Tier: haiku
Kind: ticket
Review: full (Sec-13: a grammar word must never be read as an opt-out, and a stop-work word never lost; the parser feeds S4 and S6b)
Labels: core, security (word set)
Depends on: S1 merged (`tl_core/channels/reserved.py`, head `f9e3216ea`; in the tree of `p2/field`)
Branch: `p2/field-t09-grammar`
Worktree: `/home/user/wt/field-t09`

## Haiku-ability check (`01-tiers.md` section 6), run r3
1 reads: `reserved.py`, the provided test, this ticket: yes. 2 `first_word`, `is_opt_out`, `normalise_word`, `check_grammar_verbs` are in the tree: yes. 3 provided test (50 lines): yes. 4 about 80 lines of code, 1 new file: yes. 5 no Sonnet-table row (a pure text function; no access, no SQL, no word is granted): yes. 6 no schema, setting, dependency or interface change: yes. 7 yes.

## Goal
`tl_core/channels/grammar.py` holds `parse_line(text, extra_reserved=()) -> Parsed`, the one deterministic reading of an inbound text in this slice: opt-out word, `HELP`, `START`, `HALT <area or key>`, a bare `Y`, a bare `NO`, a record key, or free text. S4 calls it after the reserved-word check; S6b acts on `halt`, `confirm` and `decline`. No state, no clock, no import beyond the standard library and `tl_core.channels.reserved`.

## Brief references (pasted; ADR-0037 d2, d9; README D8, Sec-13)
Grammar in this slice: `HALT <permit key or area>`, `Y`, `NO`, `HELP`, `START`, record keys. `YES <code>`, `EDIT`, `CLEAR` are not built (D8): `YES` is free text. `Y`, `YES`, `NO` are not reserved words and never opt out. A message whose first word is a reserved opt-out word is only an opt-out (`STOP crane zone B`, `STOP-work`, `Stop.`, full-width letters). No grammar verb equals a reserved word or begins with one; `HALT` is the stop-work verb. A bare `Y` has no code, so it counts only when it is the whole message.

## Interfaces (to create; the whole public surface)
```python
GRAMMAR_VERBS: tuple[str, ...] = ("HALT", "Y", "NO", "HELP", "START")
MAX_TARGET_CHARS = 120      # a halt target is cut here (never refused)
MAX_PARSE_CHARS = 4000      # text is cut here first (the contract's inbound bound)
KEY_TOKEN = re.compile(r"[A-Z][A-Z0-9]{0,7}(?:-[A-Z0-9]{1,6}){1,2}")   # a record key's shape (at most 22 chars)

@dataclass(frozen=True)
class Parsed:
    kind: Literal["opt_out", "help", "start", "halt", "confirm", "decline", "key", "free"]
    target: str | None = None      # halt: the area or key text, upper case; key: the key token; else None

def parse_line(text: str, extra_reserved: Iterable[str] = ()) -> Parsed
```
Steps, in this order (the first that holds answers):
1. `text = text[:MAX_PARSE_CHARS]`. `is_opt_out(text, extra)` gives `opt_out` (it raises `ReservedWordError` when `extra` holds `Y`, `YES`, `NO` or `HALT`; let it propagate).
2. `norm = normalise_word(text)`; `head = first_word(text)`. `head` in (`HELP`, `INFO`) gives `help`; in (`START`, `UNSTOP`) gives `start`.
3. `head == "HALT"` gives `halt`, `target = norm[4:].strip(" ,:;.-")[:MAX_TARGET_CHARS] or None`.
4. `norm == "Y"` gives `confirm`; `norm == "NO"` gives `decline` (the whole message only: `Y please`, `NOPE`, `no way`, `YES` are free).
5. For each of the first 20 tokens of `norm.split()`, strip trailing `.,:;!?`; the first that fully matches `KEY_TOKEN` gives `key` with that token.
6. Otherwise `free`. Empty and blank text are `free`.

## Context (read these, nothing else)
`packages/tl-core/src/tl_core/channels/reserved.py` (read, do not edit), `docs/tickets/P2-FIELD/provided/test_channels_grammar.py.txt`, `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-core/src/tl_core/channels/grammar.py` (create); `packages/tl-core/tests/test_channels_grammar.py` (create: the provided test, byte-identical); `docs/reports/P2-FIELD/T09.md`. Not allowed: `reserved.py`, `channels/__init__.py` (no re-export), any other file.

## Tests to add
The provided test, copied byte-identical to `packages/tl-core/tests/test_channels_grammar.py` (`cmp` must print nothing). It pins: 31 parse cases, the adapter-word and confirm-word refusals, `check_grammar_verbs(GRAMMAR_VERBS, ("LEAVE",))` passing and a colliding verb failing, the bounds and the frozen result. Do not edit it; a case you think wrong is *Blocked*.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_grammar.py packages/tl-core/tests/test_channels_reserved.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T09: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T09.md` (deviations first, at most 60 lines, at most 5 output lines per command; phrase 101 for the byte-identical test).

## Decision envelope
D? the key shape `KEY_TOKEN` (only the shape; whether a key exists is S4's lookup), default as written. D? `INFO` is `help` and `UNSTOP` is `start`, default yes (ADR-0037 d2 core words).

## Escalation triggers
Stop and report *Blocked* if: a provided case fails for a reason other than your code; `reserved.py` must change; a helper you need is not in `reserved.py`; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D8 (plan).
