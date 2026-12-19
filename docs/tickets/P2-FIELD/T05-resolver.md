# P2-FIELD-T05: the resolver, free-text assignee to one account or none (pure)

Status: ready (r3 2026-12-19; no S2a dependency)
Tier: haiku
Kind: ticket
Review: full (Sec-9: the wrong person must never be resolved; the cases below are the control)
Labels: core, security (identity text)
Depends on: S1 merged (head `f9e3216ea`; no S1 file is imported)
Branch: `p2/field-t05-resolver`
Worktree: `/home/user/wt/field-t05`

## Haiku-ability check (`01-tiers.md` section 6), run r3
1 reads: `tl_core/text.py`, `tl_core/auth/names.py` (the username rule, read only), this ticket: yes. 2 nothing it depends on is unbuilt (it takes an injected list; no account table, no session, no event): yes. 3 the test cases are listed below as a table: yes (not a provided file: r3 supervisor line budget, D20; the full reviewer checks every case). 4 about 90 lines of code and 140 of test, 2 files: yes. 5 `Auth, RBAC/ABAC` is not touched: it grants nothing, reads no table and never binds (binding is S2b, readability is S3); README F9 kept it `t` on exactly this basis: yes. 6 no schema, setting, dependency or interface change: yes. 7 yes.

## Goal
`tl_core/channels/resolver.py` holds `resolve_assignee(text, accounts) -> Resolution`: given the free text of a responsible person on a record (`assignee` of `PunchItem.Raised`) and the list of the project's accounts, it answers at most one account id, never a guess. S3 builds the list (reading accounts and filtering to the project) and calls it; whether the person may read the record and whether they are bound are S3 and S2b.

## Brief references (pasted; ADR-0036 d8, ADR-0038 d8, README D13, Sec-9)
The resolver maps a responsible-person text to at most one account: (a) an actor text `user:<name>` resolves to that account; (b) a name resolves only on an exact, unique match of an account's display name in the project; (c) anything else, or more than one match, resolves to none and the notice goes to the record's web feed with "no text contact". Exact means after NFKC, casefold and collapsed spaces on both sides (as the HALT area, D13); a prefix, a suffix, a nickname or a near spelling is no match. Only an account of kind `person` that is active can be resolved; `agent:` texts, `sim` and `agent` accounts never resolve.

## Interfaces (to create; the whole public surface)
```python
@dataclass(frozen=True)
class AccountRef:
    account_id: str
    username: str          # as stored (lower case)
    display_name: str
    kind: Literal["person", "agent", "sim"]
    active: bool = True

@dataclass(frozen=True)
class Resolution:
    account_id: str | None
    reason: Literal["actor", "name", "no_match", "ambiguous", "not_person", "inactive", "bad_text"]

MAX_TEXT_CHARS = 200
def resolve_assignee(text: str, accounts: Sequence[AccountRef]) -> Resolution
```
`account_id` is set only for reason `actor` or `name`. Rules, in order:
1. `text` empty after trim, longer than `MAX_TEXT_CHARS`, or holding a forbidden character (`tl_core.text.has_forbidden_text`): `bad_text`.
2. Fold `text`: NFKC, `casefold()`, spaces collapsed, trimmed. A folded text starting `agent:` gives `not_person` (no lookup).
3. A folded text starting `user:`: the rest, trimmed, is the username (empty: `no_match`); match `account.username` (folded the same way) against it. No account: `no_match`. One: apply rule 5. Usernames are unique, so two accounts with one username are `ambiguous`.
4. Any other text is a name: collect every account whose folded `display_name` equals it, whatever its kind or `active`. None: `no_match`; two or more: `ambiguous`; one: rule 5.
5. The one account: kind not `person` gives `not_person`; not `active` gives `inactive`; else `Resolution(account_id, "actor" or "name")`.
Pure: the input list is not changed, the result does not depend on its order, no I/O, no clock.

## Context (read these, nothing else)
`packages/tl-core/src/tl_core/text.py`, `packages/tl-core/src/tl_core/auth/names.py` (lines 1 to 30 and 77 to 80: the username rule; do NOT import `tl_core.auth`), `docs/templates/haiku-report.md`.

## Allowed paths
`packages/tl-core/src/tl_core/channels/resolver.py` (create); `packages/tl-core/tests/test_channels_resolver.py` (create); `docs/reports/P2-FIELD/T05.md`. Not allowed: `channels/__init__.py`, any other file, any import of `tl_core.auth`, `sqlalchemy`, `tl_core.settings`.

## Tests to add (`packages/tl-core/tests/test_channels_resolver.py`; one parametrized table plus the cases named)
Fixture list: `rgarcia` "Rob Garcia" person; `lchen` "Lin Chen" person; `cranebot` "Crane Bot" sim; `buildbot` "Build Bot" agent; `old` "Olga Dane" person, `active=False`; `kim1` and `kim2` both "Kim Park" persons; `jd1` "Jo Day" person, `jd2` "Jo Day" person `active=False`.
- Actor: `user:rgarcia` and `USER:RGarcia` and `  user: rgarcia ` give `rgarcia`, reason `actor`; `user:nobody` and `user:` give `no_match`; `user:cranebot` gives `not_person`; `user:old` gives `inactive`; `agent:buildbot` and `agent:anyone` give `not_person`.
- Name: `Rob Garcia`, ` rob   garcia `, `ROB GARCIA` and full-width `ＲＯＢ　ＧＡＲＣＩＡ` give `rgarcia`, reason `name`; `Rob`, `Garcia`, `Rob Garc`, `Rob Garcia (crane)`, `rgarcia` (a bare username is a name, and no name equals it) and `Rob Garcia Jr` give `no_match`; `Kim Park` gives `ambiguous`; `Jo Day` gives `ambiguous` (an inactive namesake still blocks); `Olga Dane` gives `inactive`; `Crane Bot` gives `not_person`; a Cyrillic `Rоb Garcia` (second letter U+043E) gives `no_match` (known gap, kept on purpose).
- Bad text: `""`, `"   "`, 201 characters, `"Rob\x00Garcia"`, `"Rob\nGarcia"`, a right-to-left mark in the text: `bad_text`, and `account_id` is `None` in every non-`actor`, non-`name` case.
- Empty account list: any text gives `no_match` (`bad_text` for bad text).
- Order and purity: the same result for the list reversed and shuffled (3 orders); the input list equals its copy after the call.
- AST of `resolver.py`: imports only `__future__`, `dataclasses`, `typing`, `unicodedata`, `collections.abc` and `tl_core.text`; no `socket`, `time`, `datetime`, `random`, `sqlalchemy`.

## Acceptance
```
just check
mkdir -p .gate && just gate packages/tl-core/tests/test_channels_resolver.py | tee .gate/summary.txt
```
Expected: `gate: PASS`. Commits `P2-FIELD-T05: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-FIELD/T05.md` (deviations first, at most 60 lines, at most 5 output lines per command).

## Decision envelope
D? the folding is `unicodedata.normalize("NFKC", s).casefold()` then `" ".join(s.split())`, the same rule as `normalize_username` plus casefold, default yes. D? a lookalike letter from another script is a different letter (no confusable table), default yes.

## Escalation triggers
Stop and report *Blocked* if: a case in the table cannot hold together with the rules (say which two); `tl_core.text` does not give `has_forbidden_text`; a file outside Allowed paths must change; two attempts at one failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D13 (plan); D20 (test specified here, not provided).
