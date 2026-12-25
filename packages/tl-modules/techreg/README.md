# Technical register (`techreg`)

What the module gives the platform is described in `src/tl_mod_techreg/module.py`.

## "CHANGED - check before work"

A revise that changes a value the live traveler of an item chose its steps from sets
`reconfig_due` (`reconfig.py`). A new traveler of the item sets it back (`projectors/`); voiding
the old traveler or confirming a step does not. A later revise can set it again.

On an existing database, one rebuild of projections (`just rebuild-projections`) applies the
clear to rows whose new traveler was made before this rule.
