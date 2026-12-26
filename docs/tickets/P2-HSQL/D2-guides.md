# P2-HSQL D2: the guides say that a module declares its subject   kind: ticket   review: lite

After D is merged. Replace every text that says a core row (`SUBJECT_LINKS`) is needed: `packages/tl-schema/src/tl_schema/kit/ir.py` (comment), the kit guide and module guide under `docs/`, package READMEs and
`AGENTS.md` files, and the doc comments that name the old tuple. Find them: `grep -rn "SUBJECT_LINKS" docs packages --include=*.md --include=*.py`; ADRs, reports and closed tickets are history and
stay. New text: a hand-written module fills `ModuleSpec.subjects`; a kit record with `with_record` gets it by itself; a type that exists and gains a subject needs `tl projections rebuild --only core_subject`.
Gates: `just check`; `just gate dev/tests`; `just gate tests/kit`. Not `packages/tl-modules/models/**`.
