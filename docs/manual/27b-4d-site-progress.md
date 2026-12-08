# 27B. Site progress

The P6 schedule says where the job should be. Where it really is, only people on site know, and the next P6 export may be a week away.
Site progress lets you record what is built, on site or in the office, and see the film, the variance view and the S-curve against it at once.

## 27B.1 The idea

A **site progress record** says: this activity (or this element) is **Started**, **Installed** or **N %** complete, on this date. It may carry a
note. You make records in the 4D tab, or on a phone in an exported issue page, and keep them in a small `.progress.json` file.

The viewer lays the records over the schedule before it builds the plan. It does not change the schedule you opened. It makes a copy where
the records set the actual start, the actual finish and the percent complete of the activities they name. The film, the variance view
(chapter 27) and the S-curve are then drawn from that copy. When the next P6 export arrives with a newer data date, the records that
the schedule already covers drop out of the picture, and only newer ones still count.

Three words, used one way throughout:

- **Record**: one mark of one target on one date.
- **Target**: an activity, by its code, or an element, by its GlobalId.
- **Overlay**: the copy of the schedule with the records laid over it.

## 27B.2 Try it in the viewer

1. Choose **FZK-Haus 4D** in Sample Projects, open the **Film** step and press **Play** once, so the plan exists.
2. Open the **Site progress** section. In **Mark**, pick an activity that starts after the data date, for example one of the roof activities.
3. Leave **Date** on today, or pick a day just after the data date. Press **Started**, then type `40` in **Percent** and press **Set percent**.
4. The status line says "1 activity updated from site progress". Switch **View** to **Actual** (Style) and play: the activity starts on your date.
5. Select a few walls in 3D. The first entry of **Mark** now says "Elements selected in 3D (4)". Press **Installed**. Each wall gets its own record.
   The activity that builds them shows the share of its elements that are installed.
6. Clear **Apply site progress**. The film returns to the P6 schedule alone. The records stay in the list.
7. Press **Save .progress.json**. Reload, open the file again with **Open .progress.json** (or drop it on the section) and the records come back.

Each record has a **Remove** button. **Undo last** takes back the last marking (all elements marked together go together).

## 27B.3 How it works

**The newest record per target wins.** Records are never edited. If you mark A310 "40 %" on Monday and "60 %" on Tuesday, the
Tuesday record counts, and the Monday one stays in the list as history. The earliest Started, percent or Installed date of a target is its actual start.

**Elements count into their activity.** An element record counts through the accepted links of chapter 26. The activity's percent is
the mean over its linked elements: Installed counts 100, N % counts N, an element with no record counts 0. When every element is
Installed the activity is complete, with the last date as its finish. A record on the activity itself beats the roll-up of its elements.

**Only newer records apply.** A record dated before the day of the schedule's data date is already in the schedule, so the overlay skips it. A record on or after that day
applies. The overlay moves the data date to the end of the newest applied day (17:00), so the actual and variance views read the
schedule as of then.

**Conflicts are listed, not dropped.** Four cases do not fit, and each is listed in the section, in the link report and on the command line:

| Conflict | What it means | What happens |
| --- | --- | --- |
| Older than the schedule | The site says Installed (or Started) on a day before the data date, but P6 has the activity not started or not complete | The record is not applied. Ask the planner which is right |
| Schedule complete | A newer record says less than P6, which has the activity complete | The schedule stays |
| Unknown activity | The code is not in this schedule (the file is from another schedule) | Left out of the overlay |
| Unlinked element | The element has no accepted link to an activity | Its record cannot count |

**Where the records live.** In the browser, in IndexedDB, one set for each model and schedule file (chapter G). Without IndexedDB they live
for the session only: save the file. The **Recorded by** box is empty by default; a name goes into the file only when you type one.

## 27B.4 Marking on site: the field page

The exported issue pages of chapter 15 can carry a **Site progress** block, with the **Field progress for 4D** box of the gear's Export group (parameter `progress`, command line `--progress`).
It needs the plan of the 4D tab, or a plan file (`--progress-plan build.4d.json`).

On the phone:

1. Tap a pin. The block lists the six activities whose elements stand nearest to that pin, and a search lists all the others.
2. Tap an activity, then **Started**, **Installed**, or type a percent and tap **Set %**. The date starts at today. Add a note if you like.
3. The marks show in a list with **Remove**. They are kept in the page (the browser's local storage for that file), so they survive a closed tab, and the page works with no signal.
4. Tap **Save progress file**. The phone saves a `.progress.json`. Send it to the office by mail or chat. Nothing is sent by the page.

In the viewer, open the file in the **Site progress** section. Records from several phones merge; the same record twice counts once.

The page works at **activity level**, not element level. A pin is an issue, not an element, so the page offers the activities near the pin rather than
the elements. Element records come from the 3D selection in the viewer. The distances that pick the near activities are worked out when you export,
from the model; the page never reads the position of the phone for this.

## 27B.5 Script, report and command line

- **Script.** The columns `fourd.percent`, `fourd.state`, `fourd.actualStart` and the others read the overlaid plan. `fourd.siteProgress` is true where
  site records changed the activity, and `siteProgress` is a field of `activities` (chapter 23). In the viewer, operators `fourd.progressList` and `fourd.progressMark` read and write records.
- **Report.** The link report (chapter 26) gets a **Site progress** section: the activities changed, from what to what, and the conflicts.
- **Command line.** `xray-4d plan`, `link` and `all` take `--progress file.progress.json`, repeatable; the files are merged (chapter 32).

## 27B.6 Limits and gotchas

- The roll-up counts elements, not quantity. A column and a bolt weigh the same.
- Records are not a baseline. They do not change the planned dates; the planned view stays the planned view. Use **Actual** or **Variance** to see them.
- A record never un-completes an activity P6 has complete.
- The records belong to one schedule file. A schedule from another export has another hash, and its records start empty (a file made for another schedule still opens, and lists what does not fit).
- The field page keeps its marks in the browser. Clearing site data, or a private window, loses them. Save the file at the end of the round.
- A `.progress.json` carries notes you typed. Read them before you forward the file.

## See also

- Chapter 27: playing the film and the variance view. Chapter 26: the links the roll-up uses.
- Chapter 28: the other 4D files. Chapter 32: `--progress`. Chapter 15: the exported issue pages.
- Appendix G: what the progress file holds and what it never holds.
