# Issue pages: links, attachments, register and responses

Status: design, nothing built except where it says so.

**The issue page comes first.** It is made from a model and an issue list, and needs nothing else. Everything here is optional, and each part works without the others:

| Part | Needs | Without it |
|---|---|---|
| Links and attachments | Only the issue list | The page has none |
| Register | A folder or a server | The page has no release number |
| Responses | A server | The page has **Save file** and **Send** (share) as today |

## 0. When something does not work

One rule: **a register, endpoint or sign-in problem never stops a page from being made, opened or read, and never loses an answer.**

### While making the page

| Problem | What happens |
|---|---|
| No register given | Nothing. This is the normal case |
| Register cannot be reached, or is locked | The page is made without a release number, with a warning. `xray register add page.html` records it later |
| The model is not registered | The same: the page is made, with a warning that names the command to register the model |
| Endpoint cannot be reached, or has no such destination | The page is made. Its form saves to a file instead of sending |
| An attachment is missing, too large or not allowed | The page is made. The issue lists it as "not included" and says why |

The export ends with success and lists the warnings. A pipeline that must have a registered page adds `--strict`, and then a warning stops it.

### While using the page

| Problem | What the person sees |
|---|---|
| No signal, server down, or no reply in 10 seconds | "Saved on this phone, will send later". It tries again at growing intervals |
| Token expired or revoked, or sign-in refused | "This page can no longer send. Save the file and send it to the office". The answers stay; it does not keep trying |
| The server refuses an answer | The question that is wrong is marked, and the answers stay |
| The browser cannot keep data (private window, mail app) | "Not kept on this phone: send or save before closing" |

The plan, list, 3D, links and attachments never wait for the network. Problems show as one line at the Send button, never as a pop-up.

## 1. The register

### What it holds

| Record | Identity | Main fields |
|---|---|---|
| Project | code (`PLANT`) | name, its lists of statuses and purposes, numbering pattern |
| Model | document number (`PLANT-PR-M3-0001`) | title, discipline |
| Model revision | number + revision (`P03`) | SHA-256 and size of the IFC, file name, IFC schema, element count, **status**, **purpose**, what it supersedes |
| Release | `R-0042` | the model revision(s) it came from, purpose, SHA-256 of the file, issue keys on it, SHA-256 of the issue list and of each attachment, producer version, destination, state |
| Destination | name (`punch-responses`) | kind (CSV, table, sheet...), form id and version |

One release can come from several models (a federated set), so it lists each revision.

### Status and purpose

Status is where the revision is in its life. Purpose is what people may use it for. They are separate because the same revision can move from one purpose to another.

- Status: `wip`, `shared`, `published`, `superseded`, `withdrawn`
- Purpose: `information`, `coordination`, `review`, `construction`, `fabrication`, `as-built`

These are defaults. A project can replace both lists, for example with its ISO 19650 suitability codes.

### Rules

1. The file's SHA-256 is what identifies a model. A renamed copy is the same revision.
2. A revision code never points at different bytes: `P03` with new content is refused, make `P04`.
3. Publishing a revision marks the previously published one superseded.
4. A release points at a registered revision. If the model is not registered, the page is still made, without a release number (section 0).
5. A release records the status and purpose **at the time of issue**. A later change does not rewrite it.
6. When a model revision is superseded or withdrawn, its releases are listed as **out of date**. They are not deleted.
7. Nothing is edited or removed. A correction is a new entry.

A project can also set a rule such as "a page for construction needs a published model". It warns; only `--strict` stops the export.

### Release states

`reserved` -> `issued` -> `superseded` or `recalled`

The number is reserved first because the page carries its own number, and its hash can only be taken once it is written. A crash in between leaves a `reserved` entry, never a missing number.

### On the page

One line in the title block: `PLANT-PR-M3-0001 rev P03 · Construction · R-0042`, and the same facts in the page's data block.

### Storage

A folder with one append-only file, `register.jsonl`. Each line carries the hash of the line before it, like the activity ledger, so `verify` finds an edit or a lost line. Current state is always computed from the lines. It can sit in git, on a share or on the server, and a backup is a copy.

- One writer at a time, held by a lock file.
- Code uses it through an interface (`append`, `read`, `verify`), so a database can replace the file later.
- When there is a server, **the server owns the register**. Then the command line talks to it, and there is only one truth.

### Commands (proposed)

```
xray register init ./register --project PLANT
xray register model plant.ifc --register ./register --as PLANT-PR-M3-0001 --rev P03 --status shared --purpose coordination
xray register set PLANT-PR-M3-0001 P03 --register ./register --status published --purpose construction
xray run issues.exportField --register ./register ... plant.ifc
xray register list | show R-0042 | recall R-0042 | verify
```

`show` answers both directions: which model made this page, and which pages came from this model.

## 2. Responses

### Flow

1. The export names a destination and a form. The register creates the release and a random token for it.
2. The page is written with the address, the token and the form.
3. The person presses the button or fills in the form, then **Send**.
4. The endpoint checks the token and the answers, stores the response, then replies.
5. The page shows "Received 14:02". If the release is out of date, the reply says so and the page shows "A newer page exists: R-0051".

Step 5 is why the two parts belong together: a file on a phone cannot know that it is out of date until it talks to the register.

### On the page

**Nothing is sent by opening the page.** A send starts with a press. The page says where answers go before the first one.

- The security policy allows that one exact address and nothing else. Pages without a destination keep `connect-src 'none'`.
- No signal: the response waits on the phone ("1 waiting to send") and goes when there is a connection. Each has its own id, so a repeat is stored once.
- **Save file** is always there, and `xray responses import` reads the same format.
- A page has one way to report. With a form, the form takes the place of **Your update**.

Tested in Chromium: a page opened from a file can post this way, and a second address on the same server is blocked. Safari on iPhone, and pages opened inside mail apps, still need a test on a real phone.

### What an update can say

An update reports where the work stands. "Done" is only one answer.

| Update | Asks for | Badge on the pin | What `apply` does |
|---|---|---|---|
| **Done** | Photo of the finished work | Green tick | Proposes closing the issue |
| **Not finished** | What is left | Half circle | Issue stays open, note added |
| **Constrained** | **Why**, what would clear it, photo of what is in the way | Amber bar | Issue stays open, the constraint is recorded on it |
| **Question** | The question | ? | Issue stays open, note added |

**Reasons for Constrained:** access, material, equipment, labour, earlier work not finished, design or information, permit, safety, weather, other. A project can replace the list. Two more optional answers: who has to act (a trade or company, not a person) and the date it is expected to clear.

The reason is a fixed choice, not only text, so the office can count constraints and sort them by reason. On the issue it becomes three properties: `Constraint.Reason`, `Constraint.Needs` and `Constraint.Expected`. A later update that is not constrained clears them; the history stays in the responses.

Today's page has Done, Not done, Cannot reach and Question. **Cannot reach becomes Constrained with the reason access.** The same choices go into the **Save file** and share routes, so they do not depend on an endpoint.

### Photos with the update

Evidence photos and the selfie go **with the update**, as small copies:

| Picture | Longest side | About (to be measured) | Most |
|---|---|---|---|
| Evidence | 1024 px | 150 KB | 6 for each update |
| Selfie | 480 px | 40 KB | 1 |

- **The words go first, then the pictures one by one.** On a weak signal the office has the update at once, and the page shows "Sent, 1 of 3 photos". Each picture is tried again by itself.
- The inbox shows an update as incomplete until its pictures are in. Accepting it does not have to wait.
- The page keeps its larger copy (1600 px today) for **Save file**. If the browser cannot keep pictures, the page says so.
- A photo is asked for, not demanded: without one the update still sends, marked "no photo". A form can make it required.
- The small copy carries no camera data and no position. The time it was taken goes in the update.

On `apply`, evidence photos are added to the issue. The selfie is not; it stays with the response.

### Forms

A form belongs to the whole page or to each issue.

**The smallest form is one button** with no questions, such as "Seen" or "Done".

**Larger forms use the SurveyJS JSON format, a named subset of it**, drawn by our own small code:

- Questions: text, comment, yes/no, single choice, multiple choice, number, date, rating
- Required questions, several pages, and simple "show if" rules
- Anything outside the subset is refused at export with the name of the question

So a form can be designed in a SurveyJS editor and moved to the full library later. The full library is not embedded because it adds about 3 MB (0.6 MB compressed) to every page; the house sample is 0.6 MB in total.

The update types above, photos and sign-off are parts every form can use. Later: signature on a drawing.

### What is sent

```json
{
  "format": "xray-response/1",
  "id": "5b0c…",
  "release": "R-0042",
  "form": { "id": "punch-close", "version": 2 },
  "issue": { "key": "punch:pp-048", "n": 9 },
  "at": "2026-12-23T14:02:11Z",
  "update": "constrained",
  "constraint": { "reason": "material", "needs": "Railing contractor", "expected": "2027-01-08" },
  "answers": { "note": "Posts delivered 950 high, 1100 needed" },
  "photos": [
    { "id": "a41f…", "kind": "evidence", "taken": "2026-12-23T13:58:40Z", "sha256": "…", "bytes": 148211 },
    { "id": "c07e…", "kind": "selfie", "sha256": "…", "bytes": 38120 }
  ],
  "signoff": { "initials": "JM", "statement": "I certify this update is correct" },
  "token": "…"
}
```

The update lists its pictures with their hashes. Each picture then follows in its own message with the same token, and the server accepts only pictures the update listed.

The server adds the time received, the project, the model revisions, whether the release was out of date, and `trust` (section 3). The token is removed before anything is stored.

No name and no position are added. Initials are there because the person enters them (section 3). A form can also ask for a full name.

### The endpoint

`xray serve --register ./register`: one public route, `POST /r/<release>`. It is written as a plain request-to-response function, so the same code can run on a server or as a cloud function.

- It checks answers against the form **in the register**, not the one in the page.
- It writes the response to its own append-only file first, then passes it to the destination. If a sheet is down, it retries and nothing is lost.
- Limits: 64 KB for each update, 400 KB for each picture and only real JPEG content, a rate limit and a maximum for each release.
- Every refusal gives the same answer, so it cannot be used to guess tokens. Addresses are not stored.

### Destinations

| First | Next | Later |
|---|---|---|
| Table file (JSONL and CSV) | SQLite, forward to a web address | Google Sheets, SharePoint list |

One row for each response, one column for each question. Evidence photos are saved in a folder beside the table and the row names them; a selfie is not named in the table. Text that a spreadsheet would run as a formula is neutralised. Credentials for a destination stay on the server and never enter a page or the register.

**A response never changes an issue by itself.** It waits in an inbox. `xray responses apply` turns accepted ones into issue updates through the existing import, which already reports conflicts.

## 3. Who is sending

Every response is stored with how it was checked, so methods can be added without changing the format.

| `trust` | How | Proves | When |
|---|---|---|---|
| `token` | Random token in the page | The sender has the file | **First** |
| `open` | No check | Nothing | Roadmap |
| `challenge` | Shared code that changes, for example daily; the page answers a one-time question from the server with it | The sender has the file and today's code | Roadmap |
| `saml` | Company sign-in | Who the person is | Roadmap |

**The token is weak on purpose.** Anyone who is forwarded the file can use it. So it can only add a response to one release: it cannot read, change or delete anything. It expires (90 days by default) and can be revoked. The register keeps only its hash. It travels in the message, never in a web address.

This is an exception to our rule that pages carry no tokens. It covers this one kind only, and it stays out of the page's data block, links, logs and the ledger.

### Sign-off

The table above is about access. Sign-off is about a person standing behind the update. Each form sets one:

| Sign-off | The person | Used for |
|---|---|---|
| `none` | Just presses the button | "Seen" |
| `initials` | Types or draws initials under "I certify this update is correct" | Projects that do not want selfies |
| `initials+selfie` (**default**) | Also takes a selfie | Every update: done, constrained or not finished |

- One sign-off covers everything in one send. It is asked for every time and never filled in from last time, because phones are shared.
- Stored with it: the sentence they agreed to, the time, and a hash of the answers and the sign-off together, so a later change shows.
- It also goes into the file from **Save file**, so an offline update is certified too.
- **It is a statement, not proof of identity.** Anyone can type someone else's initials, and a selfie is not checked against anything. Only company sign-in (`saml`) shows who it was.

A selfie is personal data, so it has its own rules:

- The page says before the camera opens who receives the picture and how long it is kept.
- It is sent with the update as a small copy, with no location. There is no face recognition.
- It is stored as a separate file, never in the table, the issue, the register or the ledger. It is deleted after a set time (30 days by default); the response keeps only its hash.
- No camera, or the person says no: the update still sends with initials and is marked "no selfie".

Two facts for later:

- **Challenge** needs a connection to get the question, so waiting responses ask for the code when they are sent. The code itself is never sent.
- **SAML** cannot run inside a file on a phone, because sign-in must return to a web address. The button will open the same form on the server, where the person signs in.

## 4. Links and attachments

### Back to the system of record

**Exists today:** an issue can carry links, and `source.recordUrl` makes a link to each issue's own record (`https://system/items/{externalId}`). On the page they sit inside **Details**, so they are easy to miss.

**Change:** the record link moves to the front of the issue card as **Open in <system>**, using the name of the source system. Other links stay in Details. It is a plain link: the system asks for its own sign-in, and nothing on the page depends on it. Links with a token or password in them are still refused.

### Attachments

New in the issue list, as a field of `xray-issue-import/2`:

```json
"attachments": [
  { "file": "details/PP-048-railing.pdf", "label": "Railing detail" },
  { "file": "details/PP-048-bolts.xlsx" },
  { "url": "https://docs.example.com/A-201.pdf", "label": "Drawing A-201" }
]
```

- **`file`** is packed into the page, so it opens with no signal. The path is relative to the list, and may not leave its folder.
- **`url`** is only a link, so it adds nothing to the size but needs a connection.

Types: PDF, HTML and XLSX. The content must match the type. Files with macros (`.xlsm`) are refused.

On the card: **Railing detail · PDF · 240 KB**. A tap saves it, or opens the share sheet on a phone. Tested in Chromium: PDF and HTML files packed in a page save correctly under the page's current security policy. iPhone needs a test on a real phone.

An HTML attachment is only saved, never opened inside the page, because its script could then read what the page keeps.

**Size:** 5 MB for each file and 25 MB for each page by default. A packed file takes about a third more space than the original. The same file on several issues is packed once.

**Privacy:** our filters for private properties and names cannot look inside a file. So attachments are off until the export asks for them, like photos, and the dialog shows how many files and how large.

## 5. Build order

1. **Links and attachments.** No server, useful at once.
2. **Register** on the command line: projects, models, releases, the title line on pages.
3. **Update types**: Constrained with its reasons, on the page and in the return file. No server.
4. **Sending**: token, sign-off, small photos and selfie, waiting list, table file, "newer page exists".
5. **Forms**, the inbox and `apply`.
6. **In the viewer**: status of the open model, Register and Release in the export dialog.
7. Roadmap: Sheets and SharePoint, open access, challenge, SAML.

Each step includes tests for its row in section 0: the page is made and usable with the register missing, the endpoint down and the token refused.

## 6. To decide

1. **Codes** (before step 2). The plain lists above, or your project's ISO 19650 codes and numbering. Recommendation: start plain; each project can replace them.
2. **Where the endpoint runs** (before step 4). Phones on site need a public `https` address. Recommendation: your own server first, since the register is then in one place.
