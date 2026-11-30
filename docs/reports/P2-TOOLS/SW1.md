# P2-TOOLS-SW1 report (blocked)

No code changed. Resume: `uv sync --frozen --all-packages`, then build once D5 "project admin" is decided.

## Blocked
Owner D5 needs a "project admin" notion. The code has none.
- `admin` is platform-only (`is_admin`; `module_roles.py` PLATFORM_WORDS = admin, company).
- Module roles (`tl admin roles grant --project P --module M --role superuser|user|...`) are per project AND per module.
- Access words are read/user/controller (`access_words.py`). No word means "administers this project".
- `grep -i "project.?admin"` over packages/*/src and ADR-0009/0016 finds nothing.

Options (pick one):
1. Superuser on EVERY module of that project (strict, may be unreachable in practice).
2. Superuser on ANY module of that project (loose: a documents controller could change project settings).
3. Add a new project-level grant (a new role or access word; needs schema/ADR and owner approval).
4. Defer: project layer stays platform-admin-only for now; others write personal only.

Platform and company layers (is_admin) and user layer (self, `ui.*`) need no decision.
