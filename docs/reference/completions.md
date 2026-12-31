# Reference: completions (commands, refusals, checks, agent tools)

Purpose: the exact names and texts of completions, slices 1 and 1b. How to do the work:
[completions runbook](../runbooks/completions.md). Module: [completions](../modules/completions/README.md).

## Commands and words
| Command | `tl completions` | Word |
|---|---|---|
| `CreateSystem` | `create` | `completions.system.edit` |
| `AssignMembers` | `assign-members` | `completions.system.edit` |
| `RemoveMembers` | `remove-members` | `completions.system.edit` |
| `GenerateItrs` | `generate-itrs` | `completions.system.edit` and `route.traveler.create` |
| `RedoItrs` | `redo-itrs` | `completions.system.edit` and `route.traveler.void` |
| `WithdrawCertificate` | `withdraw-certificate` | `completions.cert.sign` |

Reads (`list`, `show`, `export`) need `completions.view`. The sign word of the certificate step is `completions.cert.sign`.

`RedoItrs` voids the ITR travelers of the given tags, finished ones too. It writes no event of its own. It is also refused
when the viewer cannot read the subsystem's turnover traveler in full, since a signature may stand there unseen.
`WithdrawCertificate` writes `System.CertificateWithdrawn` with the step, its attempt, the traveler and the reason. The
signature stays in the history.

## Refusals
Each text is quoted as the module's `errors.py` has it. `{name}` marks a value filled in at run time.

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
| `only a subsystem takes tags` | Assign, remove, generate, redo |
| `name at least one tag` | Assign, remove, redo |
| `at most {most} tags in one act` | Assign and remove (100), redo (30) |
| `tag {number} is {state} and cannot join a subsystem` | Assign |
| `{number} is already in subsystem {key}` | Assign |
| `{number} is already in another subsystem` | Assign, by a caller who does not read that subsystem |
| `{number} already has a link to this subsystem; retract it first` | Assign |
| `{number} is not in this subsystem` | Remove, redo |
| `this subsystem has no tags` | Generate |
| `more than one ITR route is in force for class {class_code}` | Generate |
| `no tag of this subsystem is waiting for ITRs` | Generate |
| `withdraw the certificate before you redo ITRs` | Redo while a signature stands |
| `{number} is covered by the certificate of {key}: withdraw that one first` | Redo a tag that another subsystem's certificate covers |
| `{number} has no ITRs to redo` | Redo a tag with no live ITR traveler |
| `there is no signed certificate to withdraw` | Withdraw |
| `this step waits for a linked record to be closed` | Record, confirm or waive a held certificate step |
| `this step is recorded before it can be waived` | Waive a certificate step with no record in its current attempt |
| `a check sheet of this step was returned, voided or sent again; refuse the step and record it again` | Confirm a step whose newest record names such a sheet |
| `a signature stands on this step or on one after it; withdraw it first` | Add a step or a new attempt that a standing signature rests on (route) |
| `this signature is sent with its sign code; look at the step again` | Confirm or waive a signed step without the sign code (route) |
| `what this signature covers changed; look again` | Confirm or waive a signed step after what it covers changed (route) |
| `what this signature covers could not be worked out; nothing was changed` | Confirm or waive a signed step whose sign code cannot be worked out (route) |
| `recorded before {step} was done again; refuse it and record it again` | Confirm or waive a step that was recorded before an earlier step was done again (route) |
| `the person who did a step may not confirm it` | Confirm by the recorder or the author of the sheet |
| `this step needs a sign-off word you do not hold` | Confirm or refuse the certificate step without the sign word |

## Checks before mechanical completion
`Every tag and item can be checked`, `Tags in the subsystem`, `Tags replaced or deleted`, `ITRs complete`,
`Check sheets still stand`, `Category A items open`, `Walkdown has no failed answer`. They are read at the lowest class
for every reader. The first row shows only when it is blocked, and then no row has a number or an item.

`Check sheets still stand` is blocked when a confirmed ITR step names a check sheet that was returned, voided or sent
again after it was recorded. Its items are tag numbers.

## The subsystem page
| Table | Columns |
|---|---|
| Tags | Tag, Class, ITR steps, Status |
| Before mechanical completion | Check, State, Count, Items |
| Certificate | Step, Fact, Value |

Status of a tag: `complete`, `in progress`, `ITRs not generated`, `no ITR for this class`, `no class`, `on another route`,
`more than one ITR route`, `replaced or deleted`. A system has no table. MCP returns no table.

The certificate table has one block per signed step. Its facts are `Recorded by`, `Signed by` or `Waived by`, `Signed on`,
`Changed since signing`, `Tags covered`, `ITR steps verified`, `ITR steps waived`, `Records covered`, `Open now`, and after
a withdrawal `Withdrawn by`, `Withdrawn on` and `Reason`. `Records covered` says `no change` or `changed since signing`.
`n/a` means something covered cannot be checked. See the [runbook](../runbooks/completions.md#read-the-certificate).

## Report `completions`
`tl report completions --project P200` (CSV, or `--format jsonl`). Needs `completions.view`.

| Column | Value |
|---|---|
| `system` | Key of the parent system |
| `subsystem` | Key of the subsystem |
| `tag` | Tag number |
| `class` | Class code of the tag, empty when it has none |
| `status` | Status of the tag, as on the page |
| `step` | Key of the ITR step; empty for a tag with no ITR traveler |
| `form` | Check sheet form of the step |
| `attempt` | Attempt number of the step |
| `step_state` | State of the step |

No person's name and no record id is a column.

## Agent tools
`propose_system` and `propose_members` (up to 100 tag numbers) file a pending proposal; a person with
`completions.system.edit` accepts it in the review queue. Agents read the `systems` register with `list_register` and
`get_register_record`. No tool removes a member, generates or redoes ITRs, records, confirms, waives, signs or withdraws
a certificate.
