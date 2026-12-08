# Animation script: the fourd extension

Sets and columns of the 4D plan. `late`, `ahead` and `not started` are live sets while a schedule plays; `active`, `completed` and `critical` are too. With `at date` any of them is worked out for a date and can be counted and looped over.

- `late | ahead | not started`: Elements that are behind, ahead of or not yet started in the schedule that plays now. Known only while it plays: use them in `tint`, `select` and the like, not in a count.
- `active | completed | critical | late | ahead | not started at date "YYYY-MM-DD" [of plan "Name"]`: The same, worked out for a date of the plan, so they can be counted and looped over.
- `repeat for each activity in activities [where <filter>]`: Visit each activity of the plan, earliest first. `it` is the elements of the activity; read code, name, percent, plannedStart, plannedFinish, status, critical with `the <field> of it`.
- `gantt expand | collapse | strip | off`: The Gantt of the film while a schedule plays. `expand` opens the compact Gantt panel along the bottom (rows around the current activities, the date line moving), `collapse` folds it to its header, `strip` shows the thin band, `off` hides it. It takes no time and is part of a recorded film. The style option `gantt` (4D tab, Style) sets how the film starts; a recording made from the viewer starts as the Gantt panel of the 4D tab was (open or collapsed).
- `inactive desaturate N percent | inactive off`: How grey the inactive work is drawn while a schedule plays: the built work (and, in a ghost view, the work not yet started) loses N percent of its colour while other work is active. The active work keeps its colour and its glow. It takes no time and is part of a recorded film. The style option `desaturateInactive` (4D tab, Style) sets how the film starts; `inactive off` is 0 percent.
- `temporary works off | on | see-through [N percent]`: The scaffolding, falsework and formwork of the film: `off` leaves them out, `on` draws them as designed, `see-through 40 percent` draws them at 40 percent opacity (0 is invisible, 100 solid; without a number, the opacity of the style, 40 percent unless set). It takes no time and is part of a recorded film. The style options `temporaryWorks` and `temporaryWorksOpacity` (4D tab, Style) set how the film starts.
- `use fourd plan "Name" [date "YYYY-MM-DD"]`: Choose the plan (needed when several are loaded) and the date the columns fourd.percent, fourd.state and the others are read at (default: the data date).
- `fourd.percent | fourd.state | fourd.activity | fourd.late | fourd.critical | ...`: Columns of every element for criteria and `tint ... by`: activity, percent, plannedStart, plannedFinish, actualStart, actualFinish, state, late, ahead, notStarted, critical, siteProgress, float.

```ebnf
GanttStmt     ::= "gantt" ( "expand" | "collapse" | "strip" | "off" )
InactiveStmt  ::= "inactive" ( "desaturate" Number "percent"? | "off" )
TempWorksStmt ::= "temporary" "works" ( "off" | "on" | "see-through" ( Number "percent"? )? )
StateSet      ::= StateWord ( "at" "date" String )? ( "of" "plan" String )?
StateWord     ::= "active" | "completed" | "critical" | "late" | "ahead" | "not" "started"
FourdOption   ::= "plan" String | "date" String
FourdLoop     ::= "repeat" "for" "each" "activity" "in" "activities" ( "where" Criteria )? ( "in" "order" "of" ( "plannedStart" | "code" | "name" | "percent" | "status" ) ( "descending" )? )?
FourdColumn   ::= "fourd.activity" | "fourd.percent" | "fourd.plannedStart" | "fourd.plannedFinish" | "fourd.actualStart" | "fourd.actualFinish" | "fourd.state" | "fourd.late" | "fourd.ahead" | "fourd.notStarted" | "fourd.critical" | "fourd.siteProgress" | "fourd.float"
```

See `animation-script-grammar.md`, section 13, for the index of the extension pages.
