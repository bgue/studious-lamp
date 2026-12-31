# P2-RT2A: security review of slices 1 and 2 with S6a

Range d750a2743..affb3a434, a fresh reviewer of the stronger tier, 23 probes on SQLite. Verdict: changes requested, 2 MD and 3 LO.

| Id | Finding | Fix |
|---|---|---|
| F1 MD | Work a crew member did while the offer was open cites no assignment, so its day did not count: someone in the crew that day and gone before the acceptance could confirm it | `crew_set._work`: an uncited fact on a step of the assignment, recorded by one of the crew, adds who was in the crew that day; also for a withdrawn offer, whatever `WITHDRAWN_OFFER_BARS` says |
| F2 MD | The traveler page offered "Record under" only while today was inside the window, so late and early work was recorded uncited and could not be marked done | `views.working_steps`: the reader's working assignments of the traveler, without the window |
| F3 LO | Cancel, answer and missed were shown to an offerer who lost `assign.offer` | `acts_of` asks for the word |
| F4 LO | Cancel acted on a state the page had not shown | the form posts the state it showed; another one answers 409 `the work has moved on` |
| F5 LO | T9's report named no command output | below |

No finding: the cancel form, reconfigure under each assignment state, void, waive and disband under an assignment, one person as two
parties, all ten assignment forms (hidden equals missing, CSRF, agents, echo), offer and My work pages, events and exports.

The switch may be turned after F1: a withdrawn offer then frees everybody except those of a day on which one of them did the work.
The ADR-0070 amendment of decision 2 names all the days now (owner review PENDING).

Re-check of 3ac1d1612: pass; no way round `_work` found and no leak in `working_steps`.

Limit, unchanged: the day the work was done is the recorder's own statement (up to 72 hours back without a photo, up to seven days
with one of their own). The web asks "Done on" only on steps that take photos, so another step recorded the next morning says that
morning, and the crew of that day is asked. DEFERRED: "Done on" on every step.

T9 (0b9b0d2f9): `just check` 0; `just pins` 254 passed; both databases, `test_web_assignment_acts.py` and the walk: 105 passed, `gate: PASS`.
