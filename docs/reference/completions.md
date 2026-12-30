# Reference: completions (commands, refusals, checks, agent tools)

Purpose: the exact names and texts of completions slice 1. How to do the work:
[completions runbook](../runbooks/completions.md). Module: [completions](../modules/completions/README.md).

## Commands and words
| Command | `tl completions` | Word |
|---|---|---|
| `CreateSystem` | `create` | `completions.system.edit` |
| `AssignMembers` | `assign-members` | `completions.system.edit` |
| `RemoveMembers` | `remove-members` | `completions.system.edit` |
| `GenerateItrs` | `generate-itrs` | `completions.system.edit` and `route.traveler.create` |

Reads (`list`, `show`, `export`) need `completions.view`. The sign word of the certificate step is `completions.cert.sign`.

## Refusals
| Text | When |
|---|---|
| `a subsystem needs a system as its parent` | Create |
| `a system has no parent` | Create |
| `no turnover route is in force for this project` | Create a subsystem |
| `more than one package in force has a turnover route` | Create a subsystem |
| `a key has no space at its start or end` | Create |
| `a turnover route has no inspection step` | Create a subsystem |
| `a turnover route needs a step with a sign word` | Create a subsystem |
| `systems belong to a project` | Any command outside a project |
| `only a subsystem takes tags` | Assign, remove, generate |
| `name at least one tag` | Assign, remove |
| `at most 100 tags in one act` | Assign, remove |
| `tag {number} is {state} and cannot join a subsystem` | Assign |
| `{number} is already in subsystem {key}` | Assign |
| `{number} is already in another subsystem` | Assign, by a caller who does not read that subsystem |
| `{number} already has a link to this subsystem; retract it first` | Assign |
| `{number} is not in this subsystem` | Remove |
| `this subsystem has no tags` | Generate |
| `more than one ITR route is in force for class {class_code}` | Generate |
| `no tag of this subsystem is waiting for ITRs` | Generate |
| `this step waits for a linked record to be closed` | Record, confirm or waive a held certificate step |
| `this step is recorded before it can be waived` | Waive a certificate step with no record in its current attempt |
| `a check sheet of this step was returned, voided or sent again; refuse the step and record it again` | Confirm a step whose newest record names such a sheet |
| `the person who did a step may not confirm it` | Confirm by the recorder or the author of the sheet |
| `this step needs a sign-off word you do not hold` | Confirm or refuse the certificate step without the sign word |

## Checks before mechanical completion
`Every tag and item can be checked`, `Tags in the subsystem`, `Tags replaced or deleted`, `ITRs complete`,
`Category A items open`, `Walkdown has no failed answer`. They are read at the lowest class for every reader. The first
row shows only when it is blocked, and then no row has a number or an item.

## The subsystem page
| Table | Columns |
|---|---|
| Tags | Tag, Class, ITR steps, Status |
| Before mechanical completion | Check, State, Count, Items |
| Certificate | Step, Fact, Value |

Status of a tag: `complete`, `in progress`, `ITRs not generated`, `no ITR for this class`, `no class`, `on another route`,
`more than one ITR route`, `replaced or deleted`. A system has no table. MCP returns no table.

## Agent tools
`propose_system` and `propose_members` (up to 100 tag numbers) file a pending proposal; a person with
`completions.system.edit` accepts it in the review queue. Agents read the `systems` register with `list_register` and
`get_register_record`. No tool removes a member, generates ITRs, records, confirms, waives or signs.
