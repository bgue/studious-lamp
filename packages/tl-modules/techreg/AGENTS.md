# AGENTS.md — tl-mod-techreg
Read the root `AGENTS.md` first. These rules add to it. Tests are in `tests/`.

- `_kit.py` is generated: change `schema/modules/techreg/` and run `just gen`.
- A member of a scope item is a `belongs_to` link a register command wrote (source `rule`); a generic link never counts
  (`test_credit_source.py::test_no_generic_link_command_makes_a_member`).
- `credit_source.py` holds the one read of the register with no viewer. It gives a fraction, a yes or no and scope item ids, never
  a key, name or count; every other read filters (`test_credit_source.py::test_hiding_a_member_changes_no_read`).
- A scope item takes credit one way: no traveler beside members, no second item type, through any command
  (`test_credit_source.py::test_no_traveler_on_a_scope_item_with_members`, `::test_no_member_of_a_second_type_joins`).
- A revise never changes a traveler; it only flags the item (`test_reconfig.py::test_a_revise_of_pwht_required_flags_the_item_and_leaves_the_traveler`).
- The class is the item's own, from its own events; lowering a parent keeps a child restricted by its own act
  (`test_child_class.py::test_the_class_of_a_child_follows_its_own_stream_not_its_parent`).
