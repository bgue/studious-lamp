# P2-FIELD: what the owner needs to read and decide

This is for the owner, in plain words. P2-FIELD lets a person bind a phone or chat account, get notices, send STOP and HALT, post to a record thread and relay a message. It runs only on test fakes: no real provider, no network, no route that accepts a real text. Everything below has a written default, so nothing blocks. Silence means the default stands. Full report: `docs/reports/P2-FIELD.md`. Parked items: `docs/build-spec/DEFERRED.md`, section "P2-FIELD follow-ups".

## 1. Accept the slice (G0)
Two things ride the orchestrator's acceptance commit, not this packet's:
- Status lines of ADR-0035, ADR-0036, ADR-0037 and ADR-0038 move to accepted.
- The line `integration p2/field` goes into `dev/integration-branches.txt`.

## 2. Defaults that stand (read, change only if wrong)
| Id | What stands |
|---|---|
| D2 | No reply limit per address, and no route: nothing outside the tests can reach the inbound door. Both come with the real provider. |
| D3 | A chat user who leaves a room is not opted out of a direct binding; only the words, the press or a block opt out. |
| D6 | Settings values: countries CA and US; 30 days retention; 72 hour replay window; 6 notices a person a day (20 safety); one notice per record per 60 minutes; quiet hours 19:00 to 06:00; spend cap 100 USD a month, alert at 80 percent; 2000 units a month per project; relay off; 6 digit code, 10 minutes, 3 tries. |
| D12 | Self-service only: nobody binds another person's phone. An admin may end a binding. |
| D13 | Who is told of a HALT: see Q15 below. |
| D17 | One security review after the notifier and inbound pieces and one at the end. Both done. |
| D23 | The notifier piece was allowed to be about 2,600 lines (size cap waived once). |
| D28 | Relay: at most 2 segments plus a link; only to readers who opted in; never to an opted-out reader, a non-reader, or a retracted message. |
| D29 | HALT: the sender needs to hold the stop-work word and the permit view; at most 50 permits per HALT; one `Y` or one press confirms. |

## 3. Questions, each with the answer we built
| Q | Question | Built default | Your options |
|---|---|---|---|
| Q8 | Who holds the key that hides phone numbers, and who may see that an account was bound? | The key is kept in the ledger's secret store and backed up with it (runbook `channel-hash-key`). The "binding created" event names the account (never the number, chat id or code) and any company reader can see it. Accepted for now. | Accept, or hide it like a confidential source (a core change). Name who holds the key. |
| Q9a | The 80 percent spend alert | A line in the feed that every project reader sees. | Send it to admins only (needs a role-addressed notice). |
| Q9b | Project time zone for quiet hours | America/Toronto for every project. | A per-project setting. |
| Q9c | Safety notices after a HALT | One notice per permit per person in 72 hours; a new HALT inside that time sends the sender a short "already told" line. A permit changed since then tells everyone again. | A shorter window needs its own setting. |
| Q10 | Tier B stop-work (needs more than the sender's word) | Not built. Anything beyond tier A refuses (fails closed). | Say whether tier B is wanted, and the cool-off rule. |
| Q14 | May `dev/` code ever call the inbound door directly? | No. The demo uses a testkit door (`tl_testkit.channels.inbox`) and the guard test is unchanged. | Keep, or allow-list a dev file. |
| Q15 | Who is told when someone sends HALT | The permit's issuer plus everyone active who holds the stop-work word, less the sender. In the demo data that is nearly the whole roster, not only the area supervisor. | Name a better source (a supervisor and authority per area). |

Smaller points, each as built:
- A thread post keeps the key the sender typed (for example `PI-311`), exactly as typed.
- START by phone no longer undoes an opt-out made on the web page; only an opt-out made by the word or the press is undone by START.
- Two accounts on one phone: STOP silences both. A person with two accounts can lose both by one text.
- A HALT repeat limit of 5 an hour is counted per binding, not per person: someone with an SMS and a chat binding gets up to 10. The "already told" window reuses the 72 hour replay setting.
- A bound sender whose text names a key they cannot read gets one fixed line, but the daily cap can drop it (hidden and missing still answer alike). Make that line "essential"? Default: no.
- Security F6: a HALT sent while the kill switch is on is returned and vanishes with no reply. One fixed line that is not counted is an option; it is your call before the real route is built.
- A person unbound after they were sent a safety notice still counts as told.
- Valid-time list: the eleven channel event classes were added to the list of events whose "when it happened" is the time it was recorded (reason: a system act). Orchestrator ruling, easy to reverse.
- Fence width: the test that keeps `receive` and the stop-work, relay and opt-out doors to core and one testkit file now lists files one by one. It is a convention fence, not a wall; its known gaps are listed in its docstring.

## 4. Held (nothing starts without you)
| Held | Why |
|---|---|
| SMS provider and region, the real chat platform (ADR-0039) | Your decision (FQ1, FQ2); legal items L1 to L7 and number registration lead time are in `docs/runbooks/field-channel-prelive.md`. |
| The HTTP route, signature verifier and listener; the confidentiality test runs | Pre-live checklist; confidentiality stays designed in, runs wait (your 2026-12-19 decision). |
| Tranche release; baseline refreshes including `just compat-update` | You hold baseline refreshes; the compat check still passes. |
| P2-SCH2 pieces S1 to S3 | Not started here. |
| `trustref` for the approval script | Waits for your reference. |

## 5. CI finding (needs your decision)
CI push runs stopped on 9 December: the branch list in the workflow is stale, so nothing since has been sharded on CI. The nightly run fails every day, and the whole local gate takes about 4 to 5 hours, so a finished increment waits a long time for its check. The plan is `docs/build-spec/ci-sharding-plan.md` on branch `p2/design-ci9`. Its decisions D1 to D8 (each has a default that keeps today's behaviour or the cheapest option): CI run as the DONE gate; push runs on the integration branches; sharded nightly; keep the always-run walks on every ticket gate; no third local lock; accept hosted minutes on the public repository; no required status check for now; looser test spread for three named walk files after three clean runs.

Please reply with changes to any default above, or "use defaults".
