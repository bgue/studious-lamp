# P2-QUAL Q3 outline: issue acts, VoidIssue, the CAR blocker (full spec after Q1 and Q2 merge)   kind: piece   review: full
Needs Q1, Q2; G1 first if files allow. Quality module only. Same "not touched" list as Q1 and Q2.
1. Commands in `kit.yaml`, custom, `excluded:reserved`, calling the route handlers: `RecordIssueStep`, `SignIssueStep`, `RefuseIssueStep`,
   `ReopenIssueStep` (AddStep), `WaiveIssueStep`, `VoidIssue` (internal void, ADR-0051 d10). Input: the issue and a step key; the server
   reads traveler, attempt and seen facts. The route word (`route.step.record`, `.confirm`, `.waive`) is checked in the handler
   (precedent P2-REGISTER D40); the doer rule stays in `check_step`. Command words: `quality.issue.edit`; `VoidIssue`: new `quality.issue.void` (controller).
2. `issue_actions` by `issue_status` and `stage` (F6); an offered command is never refused for state or word; Verify and Sign withheld from the doer.
3. Evidence picker of `RecordIssueStep`: only submissions of the step's form and version whose subject is this issue, readable by the actor
   and by the evidence audience. Test: a hidden or other-issue submission is in no option and answers as missing.
4. Blocker: `ISSUE_SUBJECT.blockers` answers `close` for each issue that is the `about_id` of an Open `car` or `ncr` (one query for all ids, no viewer).
   A closed or voided one releases. Test under a restricted root: text and counts equal for every reader who may see the issue, missing for the rest.
5. `VoidIssue` leaves child CARs open and says so; gate inspections stay (O5). Closed is final (F12): the texts say it.
6. `propose_issue` (moved here so the security review covers it): `propose_tool` in `kit.yaml`, the mark of `RaiseIssue` to `eligible`,
   MCP allow line (owner). Test: a proposal pending when its root turns restricted is missing for the agent and the lowest reader, and accepting it fails as missing.
7. An issue raised against another issue: state in the texts that severity changes add no step (F12).
8. Security review after Q3 covers U1a to Q3 (Q4 demo follows).
From the U1a review: the blocker query needs an index on `cur_quality_issue.about_id` (projection only). The internal void drops the stage; U1a tests it.
From the Q1 review: the blocker query must not depend on the issue row being there (a missing row looks like "waits for nothing"); generic `/records` with `record_type=route.Traveler` and `Step.*` feed cards still list issue travelers (class-filtered); the web traveler page still shows an offer link whose post is refused.
