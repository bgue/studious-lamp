# P2-VP2 S1 (FRAG-0) — the fragment parser and its vector file

Status: ready
kind: piece
tier: builder
review: full
Labels: core, contract
Depends on: nothing (base 482abb68 on `p2/vp2`; r2 spec revised for plan check F14: strict numbers)
Branch: `p2/vp2-s1-fragment` (the harness gives its own worktree path)
Approver: owner, ADR-0033 accepted in full 2026-12-09 (APPROVALS line "Tranche 2026-12-08 ADR-0033"). No schema, no new gate.

## Goal
`tl_core.locators.fragment` exists: one pure function pair that parses and prints the `tlf:1` fragment of ADR-0033
decision 1, and `docs/reference/viewer-contract/fragment-vectors.json`, the one vector file the parser's tests and the
owner's contract kit both read. The grammar and this parser FREEZE when this piece merges (the owner builds the viewer
side against them): a change after that is `tlf:2` and an owner decision. No resolver, no route, no entry point
(MOD-2 owns those). No xeokit or web-ifc code or name anywhere (ADR-0006).

## Brief references (pasted, ADR-0033 decision 1, abridged)
```
fragment = "tlf:1/" kind "/" doc "@" rev [ "?" param *( "&" param ) ]
kind     = "m" (model) | "d" (drawing)      doc = record id (26 characters)
rev      = revision record id | "~"
model params, in this order, each at most once:
  s=<scope id>                  26-character id
  e=<gid>*("."<gid>)            1 to 200 element ids; gid = [0-3][0-9A-Za-z_$]{21}, no repeats
  b=minx,miny,minz,maxx,maxy,maxz        min < max on each axis
  c=p,<pos x,y,z>,<target x,y,z>,<up x,y,z>,<fov 1..179>  or  c=o,<pos>,<target>,<up>,<scale > 0>
drawing params: p=<page 1..9999> then r=x0,y0,x1,y1 (fractions 0..1, x0<x1, y0<y1)
number = ["-"] 1*7DIGIT ["." 1*4DIGIT]    no exponent, no "+", no leading zeros, no "-0"
         STRICT (decided 2026-12-09, STATE D4): the form is the only form. A fraction never ends in "0", so 1.50, 2.0, 0.0,
         -0.0 are refused as bad_number, not normalised. Valid: 0, 0.5, -0.5, 10.25, 100.
```
Worked examples 1 to 8 (D, R, S = 26-character ids, G1 to G3 = GlobalIds): `tlf:1/m/D@~`; `tlf:1/m/D@R`;
`tlf:1/m/D@~?s=S`; `tlf:1/m/D@R?e=G1`; `tlf:1/m/D@R?s=S&e=G1.G2.G3`;
`tlf:1/m/D@R?e=G1&b=10.5,-4,100,22.5,8,106.25&c=p,30,-12,110,16,2,103,0,0,1,60`; `tlf:1/m/D@~?c=o,0,0,150,0,0,100,0,1,0,45`;
`tlf:1/d/D@R?p=2&r=0.41,0.22,0.47,0.28`.
Rules: the printed form is canonical and the only form stored or compared. Refused: more than 6 000 characters, any
byte outside printable ASCII, any `%`, an unknown key, a repeated key, keys out of order, a model key on a drawing or
the reverse, `r` without `p`, more than 200 ids, a bad id shape. Element ids are opaque: format-checked, never looked
up. The syntax check uses the string alone. One text for every refusal: **"That location is not available."**

## Interfaces (this piece defines them; they freeze at merge)
```python
# packages/tl-core/src/tl_core/locators/fragment.py   (stdlib only; no tl_core import except an id-shape constant if the ledger exports one)
REASONS: frozenset[str]            # the closed set of reason classes below; frozen at merge
class FragmentError(ValueError):   # str(err) is always "That location is not available."; err.reason in REASONS
    reason: str
@dataclass(frozen=True) class ModelFragment: doc: str; rev: str; scope: str | None; elements: tuple[str, ...]; box: tuple[str, ...] | None; camera: tuple[str, ...] | None
@dataclass(frozen=True) class DrawingFragment: doc: str; rev: str; page: int | None; region: tuple[str, ...] | None
Fragment = ModelFragment | DrawingFragment
def parse_fragment(text: str) -> Fragment      # raises FragmentError only; never any other exception for any str
def print_fragment(fragment: Fragment) -> str  # canonical form
```
Numbers are kept as canonical strings (no float: `10.5` must print `10.5`); compare with `Decimal`. A `rev` of `~` is the
string `"~"`. Reason classes (minimum; a new class needs a vector): `empty`, `too_long`, `bad_char`, `percent`,
`bad_prefix` (not `tlf:1/`), `bad_kind`, `bad_doc`, `bad_rev`, `malformed` (no `=`, empty value, trailing `?` or `&`),
`unknown_key`, `repeated_key`, `key_order`, `kind_mismatch`, `r_without_p`, `too_many_ids`, `repeated_id`, `bad_id`,
`bad_number`, `bad_box`, `bad_camera`, `bad_page`, `bad_region`. Check order: length, then character set, then `%`, then
structure left to right (so the reason of a double fault is stable). The length check runs before any pattern match.

## Decisions taken in this spec (STATE D4 to D6; record in the report)
- Canonical number, STRICT (D4 as amended by the orchestrator, plan check F14): the parser accepts exactly one spelling of each
  number and refuses every other as `bad_number`. No normalising and no second accepted form: a frozen contract the owner
  mirrors has one form. Refused: `1.50`, `2.0`, `0.0`, `-0`, `-0.0`, `-0.00`, `01`, `00.5`, `+1`, `1e3`, `.5`, `1.`, an empty number.
  Accepted: `0`, `0.5`, `-0.5`, `10.25`. So for every accepted vector `input == canonical`, and `print_fragment` never changes a number. The spelling of a number is checked before any range or order rule on it (so `b=1.50,...` is `bad_number`, not `bad_box`).
- No rule beyond the ADR (no "position differs from target", no unit-length up vector). A new rule is an owner decision.
- `p` alone is valid on a drawing (a whole page); `r` needs `p`.

## Vector file
`docs/reference/viewer-contract/fragment-vectors.json`, UTF-8, two-space indent, shape:
`{"version": "tlf:1", "accept": [{"id", "input", "canonical", "note"}], "refuse": [{"id", "input", "reason", "note"}]}`.
At least: ids `ex1` to `ex8` (the eight worked examples with fixed, throwaway 26-character ids and three GlobalIds, the
real id alphabet); every limit at its edge on both sides (200 and 201 ids; 6 000 and 6 001 characters; page 1, 9999, 0,
10000; fov 1, 179, 0, 180; number with 7 digits and 8, 4 fraction digits and 5); one refused vector per reason class; one
`bad_number` refusal for each non-canonical spelling listed under Decisions (in a box coordinate, a camera value and a region
fraction at least once each). Every accepted vector has `input == canonical`. At least 60 vectors. No real record id, project or person; no model name.

## Context (read these, nothing else)
- `docs/adr/0033-viewer-host-and-fragment-contract.md` (decision 1 only; pasted above)
- `docs/build-spec/viewer-contract-kit.md` (rules for the kit; the vector file is artefact 2)
- `packages/tl-core/src/tl_core/util.py` (`new_ulid`: a record id is a ULID, 26 characters of Crockford base32, upper case; the id shape is `[0-9A-HJKMNP-TV-Z]{26}`)
- `docs/tickets/P2-VP2/provided/test_fragment_vectors.py` (r2: now also pins the strict number rule; copy the r2 text)
may explore: `packages/tl-core/src/tl_core/files/` for the style of a small frozen-types module

## Allowed paths
- `packages/tl-core/src/tl_core/locators/__init__.py` (create; docstring and nothing else), `fragment.py` (create)
- `packages/tl-core/tests/locators/test_fragment_vectors.py` (create; byte-identical to the provided copy)
- `packages/tl-core/tests/locators/test_fragment_parser.py` (create)
- `docs/reference/viewer-contract/fragment-vectors.json` (create)
- `packages/tl-core/README.md` (one row for the module, only if the README lists modules), `docs/reports/P2-VP2/S1.md` (create)
Not allowed: `schema/**`, generated code, `pyproject.toml`, `uv.lock`, `contract.py`, any registry or entry-point group (MOD-2), any other doc of the kit (tickets T01 to T03 write them after this merges).

## Tests to add
- Provided: `test_fragment_vectors.py` (101: copy byte for byte). It fails until the vector file and the module exist.
- `test_fragment_parser.py`: (1) a generated valid fragment of every shape round-trips (`parse(print(x)) == x`); (2) 2 000 random strings
  (printable ASCII, non-ASCII, control characters, near-valid mutations of the eight examples) raise only `FragmentError` or parse and
  re-print stably; (3) a 6 001-character input and a 100 000-character input are refused as `too_long` fast (assert on reason, no
  timing); (4) the parser has no import of `re` patterns that backtrack on a 6 000-character input (run one adversarial case:
  `"tlf:1/m/" + "a" * 5000`); (5) `FragmentError` text is the one text for every reason; (6) every example id uses the id shape the ledger issues
  (generate one with the real id function and accept it); (7) the vector file has no string `xeokit` or `web-ifc`; (8) strictness:
  for generated valid fragments, a number respelled with a trailing zero, a leading zero or an exponent is refused `bad_number`, and
  `print_fragment(parse_fragment(x)) == x` for every accepted `x` (no number is ever rewritten).

## Mutation cap
Sentinel (flip the accepted prefix `tlf:1/` to `tlf:2/`: the vectors must fail) plus at most 5 targeted mutants, 3 lines in the report:
(1) drop the 200-id cap; (2) allow `%`; (3) accept keys out of order; (4) drop `min < max` on the box; (5) allow a trailing zero in a fraction (the strict rule). Name any survivor.

## Gate
`just check`, then once: `just gate packages/tl-core/tests/locators`. Nothing else (no suite, no demo).

## Report
Builder return at most 15 lines, report at most 60 lines at `docs/reports/P2-VP2/S1.md`; first line deviations or none. Name the
mutation result, the vector count, and any reason class added. Commit `P2-VP2-S1: ...` with the session trailers; no model names in committed text.

## Escalation triggers
Stop and write *Blocked* if: the ADR text and the examples disagree (the ADR wins; say where); the ledger's record id is not 26 characters or
has an alphabet the grammar's "26-character id" cannot hold; a rule seems to need more than the string alone; any change outside Allowed paths.

## Blocked
(builder writes here)

## Decision
(supervisor or orchestrator writes here)
