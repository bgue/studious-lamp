# SP4 pypdf and docutils upgrades for published advisories   kind: piece   review: full   base: p2/register

## Why
`just audit-deps` went red on 2026-12-23 (run 51376642991): pypdf 6.21.4 (CVE-2026-150312, memory use when a crafted PDF's
character maps are loaded, fixed in 7.2.0), docutils 0.22.4 (CVE-2026-144963, CVE-2026-144966, fixed in 0.23.1), pillow 13.0.0
(CVE-2026-137940, ImageMath, no fixed release). None is on a path we call: `tl_extract.pdfinfo` reads document properties only,
docutils comes with linkml, nothing uses ImageMath.

## Build
1. `packages/tl-extract/pyproject.toml`: `pypdf>=7.3.1,<7.4` (capped after review: a later release may rename the constant a guard sets); lock `pypdf==7.3.1` and `docutils==0.23.1` (releases at least two weeks
   old). If the resolver needs another version, say which and why; no other package moves except what these need. One docutils
   version in the lock, not two by Python version, if the resolver allows it.
2. pypdf 7 is a major release and `pdfinfo.py` leans on its internals (`_BudgetStream`, `apply_configuration`, `getbuffer`,
   strict mode). Read the 7.0 to 7.3 changes in the installed package, then each guard: does it still bind? No limit raised, no
   refusal text changed, no test loosened. A new decode path in pypdf 7 that skips the byte or operation budget is a finding.
3. Licences of moved packages stay in the allowed set (`just licences` or the step inside `just check`).
4. pillow: leave it. No ignore entry in `audit-deps` (owner's decision).

## Tests
`+t` a PDF with an oversized character map: properties are read or refused inside the budget. Mutants: sentinel plus 3 on the
budget. Gate: `just check` (red only at compat and openapi, owner-held); `just gate packages/tl-extract/tests
packages/tl-schema/tests`; `just audit-deps` shows pillow only; `just gen` leaves no diff.
