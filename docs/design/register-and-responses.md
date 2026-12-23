# Issue pages: links, updates, attachments, register and responses

Status: section 2 (updates without a server), the record link in section 6 and a first version of sections 4 and 5 (responses) are built. The rest is design. Section 4 starts with what the first version does and leaves out.

**The issue page comes first.** It is made from a model and an issue list, and needs nothing else. Everything here is optional:

| Part | Needs | Without it |
|---|---|---|
| Links, updates, attachments | Only the issue list | The page has none |
| Register | A folder | The page has no release number |
| Responses | A server. It keeps a register, and makes one itself if there is none | The page has **Save file** and **Share**, as today |

## 0. Words and keys used everywhere

The register, the responses and the dispatch planner share these, so they are agreed once.

| | |
|---|---|
| **Issue key** | `source:external id` in lower case, else `guid:<guid>`. The same key in the page, the update file, a response and a planner job. Exists today |
| **Page id** | One for each page that is made. A new page never picks up marks left on the phone by an older page |
| **Release** | A page recorded in the register, `R-0042`. The version of the X-ray software is called `viewer` in files, never release |
| **Series** | The pages that replace each other, such as "Punch, level 2, weekly". It is what makes "a newer page exists" possible to work out |
| **Constrained** | The one word for work that cannot go on. It replaces "Cannot reach" and "Blocked" |
| **Update** | What a person reports about one issue: section 2 |

## 1. When something does not work

One rule: **a register, endpoint or sign-in problem never stops a page from being made, opened or read, and never loses an answer.**

### While making the page

| Problem | What happens |
|---|---|
| No register given | Nothing. This is the normal case |
| Register cannot be reached, or is locked | The page is made without a release number, with a warning. `xray register add page.html` records it later |
| The model is not registered | The same, and the warning names the command to register the model |
| An attachment is missing, too large or not allowed | The page is made. The issue lists it as "not included" and says why |

The export does not test the endpoint. It may be on another network, and being up today says nothing about tomorrow.

The export ends with success and lists the warnings. A pipeline that must have a registered page adds `--strict`, and then a warning stops it.

### While using the page

| Problem | What the person sees |
|---|---|
| No signal, server down, or no reply in 10 seconds | "Kept on this phone. **3 waiting**". It tries again while the page is open |
| Page closed with updates waiting | They stay on the phone. The count shows as soon as the page is opened again, and they go then |
| Token expired or revoked | "This page can no longer send. Save the file and send it to the office". It stops trying |
| An answer is wrong | The question is marked, with the reason. The answers stay |
| The browser cannot keep data (private window, mail app) | "Not kept on this phone: send or save before closing" |

**A page can only send while it is open.** A file on a phone has no way to work in the background. So the waiting count is always in sight, and **Save file** is always there.

Each waiting update carries the release and token of its own page, so a phone with two pages never mixes them.

## 2. Updates

No server. This is the format everything later carries.

| Update | Asks for | Badge on the pin | On the issue |
|---|---|---|---|
| **Done** | | Green tick | Status Done |
| **Not done** | What is left (a note) | Open circle | Stays open |
| **Constrained** | **Why**: one reason from the list | Amber bar | Stays open, and holds the reason |
| **Question** | The question (a note) | ? | Stays open |

**Reasons:** access, material, equipment, labour, earlier work not finished, design or information, permit, safety, weather, other.

The reason is a fixed choice, so the office can count and sort. A note can be added to any update. On the issue it is the property `Constraint.Reason`; a later update that is not constrained clears it. The updates themselves are kept.

Later, and only if asked for: who has to act (a trade or company, not a person), the date it should clear, and a project's own list of reasons.

**One format for every way back.** The updates file is `xray-issue-updates/2`. The older `/1` files are still read: blocked becomes constrained, and "needs info" becomes a question. A shared BCF file carries the same update and reason. A response (section 4) carries the same words, and the planner reads them.

**Which update counts.** The latest, by the time on the phone. A phone clock can be wrong, so with a server the order is the order received, and a clock more than 10 minutes off is flagged. An older update that arrives late is stored and never replaces or clears a newer one. The same issue marked differently by two people is listed for the office.

## 3. The register

### What it holds

| Record | Identity | Main fields |
|---|---|---|
| Project | code (`PLANT`) | name, its lists of statuses and purposes, numbering pattern |
| Model | document number (`PLANT-PR-M3-0001`) | title, discipline |
| Model revision | number + revision (`P03`) | SHA-256 and size of the IFC, file name, IFC schema, element count, **status**, **purpose**, what it supersedes |
| Release | `R-0042` | page id, **series**, the model revisions it came from, purpose, SHA-256 of the file, issue keys on it, SHA-256 of the issue list and of each attachment, producer version, destination, state. For a dispatch: the problem, plan and slot |
| Destination | name (`punch-responses`) | kind, form id and version |

One release can come from several models (a federated set), so it lists each revision.

### Status and purpose

Status is where the revision is in its life. Purpose is what people may use it for. They are separate because the same revision can move from one purpose to another.

- Status: `wip`, `shared`, `published`, `superseded`, `withdrawn`
- Purpose: `information`, `coordination`, `review`, `construction`, `fabrication`, `as-built`

These are defaults. A project can replace both lists, for example with its ISO 19650 suitability codes.

### Rules

1. The file's SHA-256 is what identifies a model. A renamed copy is the same revision. **Exporting the same model again gives different bytes**, because the IFC file holds its export time, so register the file that was issued and not a fresh export.
2. A revision code never points at different bytes: `P03` with new content is refused, make `P04`.
3. Publishing a revision marks the previously published one superseded.
4. A release records the status and purpose **at the time of issue**. A later change does not rewrite it.
5. When a model revision is superseded or withdrawn, its releases are listed as **out of date**. They are not deleted.
6. A new release in a series supersedes the one before it.
7. Every change of status records **who and when**. This is the name of the operator in the office, given by them. It stays in the register and never goes into a page.
8. Nothing is edited or removed. A correction is a new entry.

A project can also set a rule such as "a page for construction needs a published model". It warns; only `--strict` stops the export.

### Release states

`reserved` -> `issued` -> `superseded` or `recalled`

The number is reserved first because the page carries its own number, and its hash can only be taken once it is written. A crash in between leaves a `reserved` entry, never a missing number.

### On the page

One line in the title block: `PLANT-PR-M3-0001 rev P03 · Published for construction · Issued 2026-12-23 · R-0042`, and the same facts in the page's data block. It prints too. Paper cannot be recalled, so the date and status have to be on it.

### Storage

A folder with one append-only file, `register.jsonl`. Current state is always computed from the lines.

- Each line carries the hash of the line before it, so `verify` finds an edit or a lost line in the middle. **It cannot see lines missing from the end** unless the last hash was noted somewhere else; `verify --head <hash>` compares with one that was.
- **One computer writes to it.** A lock file is not reliable on a network share or in a synced folder. Several people who register things use the server.
- Code uses it through an interface (`append`, `read`, `verify`), so a database can replace the file later.

### Commands (proposed)

```
xray register init ./register --project PLANT
xray register model plant.ifc --register ./register --as PLANT-PR-M3-0001 --rev P03 --status shared --purpose coordination
xray register set PLANT-PR-M3-0001 P03 --register ./register --status published --purpose construction
xray run issues.exportField --register ./register --series punch-l2 ... plant.ifc
xray register list | show R-0042 | recall R-0042 | verify
```

`show` answers both directions: which model made this page, and which pages came from this model.

## 4. Responses

**Built, off by default.** `xray responses add | list | apply | revoke | clean | verify` and `xray serve` (manual 15.4d). Code: `web/src/respond/`, `web/tools/xray/responses.mjs`. Tests: `tests/respond.test.ts`, `bench/smoke-respond.mjs`.

Different from the text below:

- A page gets its address **after** it was made. No export has an option for it, so no export can turn it on by accident.
- The register holds releases, revocations, responses and what was applied. It holds no projects, models or series, so a page cannot say that a newer one exists.
- No forms: a send is updates and the sign-off. No forwarding to another destination.
- The file from Save file does not carry the initials.
- The real-phone test below was a condition for building it. It was built first, on request. **The test is still open, and comes before a crew uses it.**

### Flow

1. The export names a destination and a form. The register creates the release and a random token for it.
2. The page is written with the address, the token and the form.
3. The person makes updates and presses **Send**.
4. The endpoint checks the token and the answers, stores the response, then replies.
5. The page shows "Received 14:02". If the register has a newer release in the same series, the page shows "A newer page exists: R-0051".

Step 5 is why the two parts belong together: a file on a phone cannot know that it is out of date until it talks to the register.

**Nothing is sent by opening the page.** A send starts with a press, and the page says where it goes before the first one. The security policy allows that one exact address and nothing else. Each response has its own id, so a repeat is stored once.

A page has one way to report. With an endpoint, **Send** joins **Share** and **Save file** in the same place.

**Tested in Chromium:** a page opened from a file can post this way, and a second address on the same server is blocked. **Not tested: iPhone, and pages opened from Files, Mail or a chat app.** This is a gate: it has to work on a real iPhone and a real Android phone, opened in each of those ways, before a crew uses it.

### Photos

Evidence photos and the selfie go with the update as small copies:

| Picture | Longest side | About (to be measured) | Most |
|---|---|---|---|
| Evidence | 1024 px | 150 KB | 6 for each update |
| Selfie | 480 px | 40 KB | 1 for each send |

- **The words go first, then the pictures one by one**, each tried again by itself. The page shows "Sent, 1 of 3 photos", and the inbox marks the update incomplete until they are in.
- A photo is asked for, not demanded. A form can make it required.
- The small copy carries no camera data and no position. The time it was taken goes in the update.

When the office applies an update, its evidence photos are added to the issue. The selfie is not.

### Forms

First version: **one button** ("Seen"), or **one flat list of questions** of these types: text, comment, yes/no, one choice, several choices, number, date.

It is written in the SurveyJS JSON format, and anything outside this list is refused at export with the name of the question. So a form can be designed in a SurveyJS editor and moved to the full library later. The library is not embedded: it adds about 3 MB to every page (0.6 MB compressed).

Several pages and "show if" rules come when a real form needs them.

### What is sent

One send covers everything waiting on that page, with one sign-off.

```json
{
  "format": "xray-response/1",
  "id": "5b0c…",
  "release": "R-0042",
  "form": { "id": "punch-close", "version": 2 },
  "sent": "2026-12-23T14:02:11Z",
  "updates": [
    { "key": "punch:pp-048", "n": 9, "status": "constrained", "reason": "material",
      "note": "Posts delivered 950 high, 1100 needed", "at": "2026-12-23T13:59:02Z",
      "photos": [{ "id": "a41f…", "taken": "2026-12-23T13:58:40Z", "sha256": "…", "bytes": 148211 }] },
    { "key": "punch:pp-051", "n": 12, "status": "done", "at": "2026-12-23T14:01:30Z" }
  ],
  "answers": {},
  "signoff": { "initials": "JM", "statement": "I certify these updates are correct",
               "selfie": { "id": "c07e…", "sha256": "…", "bytes": 38120 } },
  "token": "…"
}
```

`updates` has the same entries as the updates file, plus photos. Each picture follows in its own message with the same token, and the server takes only pictures that were listed.

The server adds the time received, the project, the model revisions, whether the release was out of date, and `trust` (section 5). The token is removed before anything is stored. No name and no position are added.

### The endpoint

`xray serve --register ./register`: one public route, `POST /r/<release>`. If there is no register yet, it makes one, and pages are added to it as they are issued. It is a plain request-to-response function, so the same code can run on a server or as a cloud function.

- It checks answers against the form **in the register**, not the one in the page.
- **A wrong or expired token always gets the same short refusal**, so it cannot be used to guess. A sender with a good token gets a clear message about what is wrong with an answer.
- It stores first, then passes on to the destination. If the destination is down, it retries and nothing is lost.
- Limits: 64 KB for the words of one send, 400 KB for each picture and only real JPEG content, and a rate limit.
- **Too many responses for one release are set aside, not refused.** Otherwise anybody with the file could use up the limit and shut out the crew. The office sees them apart from the rest.
- A page opened from a file has no web origin. So the endpoint answers any origin and takes plain text, which needs no pre-check by the browser. This is safe because the token, not the origin, is what is checked, and no cookies are used.
- Sender addresses are not stored.

**What is kept where.** The chained file holds the id, the times and the **hashes** of each response. The words, initials and pictures are separate files beside it, each with its own time to keep. So personal data can be deleted on time without breaking the chain.

### Destination

First version: a table file, JSONL and CSV. One row for each update. Evidence photos are in a folder beside it and the row names them; a selfie is not named in the table. Text that a spreadsheet would run as a formula is neutralised.

Later, when somebody needs one: forward to a web address, SQLite, Google Sheets, SharePoint. Their credentials stay on the server.

**A response never changes an issue by itself.** It waits in an inbox. `xray responses apply` turns accepted ones into issue updates through the existing import, which already reports conflicts.

## 5. Who is sending

**First version: a random token in the page.** It shows that the sender has the file, and nothing more. Anyone who is forwarded the file can use it. So it can only add a response to one release: it cannot read, change or delete anything. It expires (90 days by default) and can be revoked. The register keeps only its hash. It travels in the message, never in a web address.

The next step up is a token for each copy that is handed out, so that one copy can be revoked.

This is an exception to our rule that pages carry no tokens. It covers this one kind only, and it stays out of the page's data block, links, logs and the ledger.

Every response is stored with `trust`, how it was checked, so other ways can be added without a new format:

- `open`: no check. Roadmap.
- `challenge`: a shared code that changes, entered when sending. Roadmap.
- `saml`: company sign-in. It cannot run inside a file, so the button opens the same form on the server. Roadmap.

### Sign-off

Access is one thing; a person standing behind the update is another. Each form sets one:

| Sign-off | The person | Used for |
|---|---|---|
| `none` | Just presses the button | "Seen" |
| `initials` | Types or draws initials under "I certify these updates are correct" | Projects that do not want selfies |
| `initials+selfie` (**default**) | Also takes a selfie | Every kind of update |

- **Once for each send**, for everything in it. It is asked for every time and never filled in from last time, because phones are shared.
- Stored with it: the sentence they agreed to, the time, and a hash of the updates and the sign-off together, so a later change shows.
- **It is a statement, not proof of identity.** Anyone can type someone else's initials, and a selfie is not checked against anything.

A selfie is personal data, so it has its own rules:

- The page says before the camera opens who receives it and how long it is kept.
- **It can be skipped.** The updates still send, marked "no selfie".
- It goes to the endpoint only. **It is never in the file from Save file or Share**, because such a file travels by mail and chat and cannot be deleted later. The initials are.
- It is stored as a separate file, never in the table, the issue, the register or the ledger, and deleted after 30 days by default. The response keeps only its hash. There is no face recognition.

Before this is used on a real site, whoever is responsible for privacy there has to agree to it.

## 6. Links and attachments

### Back to the system of record

An issue can carry links, and `source.recordUrl` makes a link to each issue's own record (`https://system/items/{externalId}`).

The record link is on the front of the issue card as **Open in <system>**, with the name of the source. Other links stay in **Details**. It is a plain link: the system asks for its own sign-in, and nothing on the page depends on it. Links with a token or password in them are refused.

### Attachments

New in the issue list, as a field of `xray-issue-import/2`:

```json
"attachments": [
  { "file": "details/PP-048-railing.pdf", "label": "Railing detail" },
  { "file": "details/PP-048-bolts.xlsx" },
  { "url": "https://docs.example.com/A-201.pdf", "label": "Drawing A-201" }
]
```

- **`file`** is packed into the page, so it opens with no signal. The path is relative to the list, and may not leave its folder. PDF and XLSX only, and the content must match the type. Files with macros are refused.
- **`url`** is only a link, so it adds nothing to the size but needs a connection. **HTML is by link only**: a saved HTML file runs its script on the phone, and people trust a file that came with the work.

On the card: **Railing detail · PDF · 240 KB**. A tap saves it, or opens the share sheet on a phone. Tested in Chromium under the page's current security policy; iPhone goes in the same phone test as sending.

**Size:** 5 MB for each file and 10 MB for each page by default. A packed file takes about a third more space than the original, and pages go by mail. The same file on several issues is packed once.

**Privacy:** our filters for private properties and names cannot look inside a file. So attachments are off until the export asks for them, and the dialog shows how many files and how large.

## 7. Build order, with the dispatch planner

| | Step | Why here |
|---|---|---|
| 1 | **Open in <system>**, and updates with Constrained and its reason in one format | No server, useful at once. **Can stop here** |
| 2 | Register on the command line, series, title line. In parallel: the test of sending and saving on real phones | The test decides whether step 6 happens |
| 3 | Planner: problem, check, built-in split, one page for each dispatch | **Can stop here** |
| 4 | An outside solver and the visualizer | Any time after 3, by anyone: the format is fixed |
| 5 | Updates feed the next plan: done, constrained and already given out are taken into account | Closes the loop |
| 6 | Sending from the phone, small photos, sign-off, inbox | Only if the phone test passed. **Can stop here** |
| 7 | Attachments, then these settings in the viewer | |

Each step has tests for its rows in section 1.

## 8. To decide

1. **Codes** (before step 2). The plain lists above, or your project's ISO 19650 codes and numbering. Recommendation: start plain; each project can replace them.
2. **Where the endpoint runs** (before step 6). Phones on site need a public `https` address. Recommendation: your own server first, since the register is then in one place.
