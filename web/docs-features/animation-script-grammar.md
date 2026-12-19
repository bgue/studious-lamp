# Animation script: formal grammar

This page is the formal grammar of the animation script language (`web/src/anim/script/`) and of the criteria query it
embeds (`web/src/query/`). It describes what the parser **accepts**. Where the compiler adds checks on top of the syntax
(unknown names, out-of-range numbers), they are listed in the limits and timing tables. The plain-language reference is
[animation-script.md](animation-script.md); a step-by-step guide with recipes is [animation-script-guide.md](animation-script-guide.md).

Notation: **W3C EBNF** (the notation of XML 1.0, section 6). `::=` defines a rule, `|` separates alternatives, `?` means
optional, `*` zero or more, `+` one or more, `( )` groups, `[a-z]` is a character class, `[^...]` is a negated class,
`#xC0` is a code point, `/* */` is a comment. A quoted lower-case term such as `"fly"` is a **keyword**: it matches a word
ignoring case. `EOL` is a line break (`\r\n`, `\r` or `\n`). `WS` is a space or a tab. Rules are written in the order of the
source: lexical rules, lines, statements, elements, values and expressions, blocks, criteria.

## 1. Lexical rules

```ebnf
(* The lexer reads one line at a time. A line is split at EOL. Tokens never span lines. *)
Script        ::= ( Statement? Comment? EOL )* Statement? Comment?   /* blank and comment-only lines may stand anywhere; a comment may end a statement line */
EOL           ::= #xD #xA | #xD | #xA
Token         ::= String | Number | Word | Colour | Punct           /* a statement is a sequence of tokens; WS and Comment may stand between them */

(* Strings. A double quote, or a curly quote, opens; a double quote, or a closing curly quote, closes.
   Two double quotes inside a string stand for one double quote. *)
String        ::= OpenQuote StringChar* CloseQuote
StringChar    ::= '""' | [^"“”]
OpenQuote     ::= '"' | '“' | '”' | '„'
CloseQuote    ::= '"' | '“' | '”'

(* Numbers. A number may be followed directly by a time unit such as s, sec or min (any case). No other letter may follow it; that includes an
   exponent: "1e3" is an error ("Unexpected `e3` right after the number 1"). The query grammar of section 8 has exponents. *)
Number        ::= ( Digits ( "." Digits? )? | "." Digits ) ( GluedUnit | GluedLength | GluedQuantity )?
Digits        ::= [0-9]+
GluedUnit     ::= "s" | "sec" | "secs" | "second" | "seconds"      /* glued to the number: "2s", "2sec", "2seconds" (any case) */
                | "min" | "mins" | "minute" | "minutes"            /* glued: "2min", "0.5minutes"; a minute is 60 seconds */
GluedLength   ::= "mm" | "cm" | "m"                                /* glued: "2m", "20mm" (any case); checked after GluedUnit, so "2s" stays seconds */
GluedQuantity ::= "m2" | "m²" | "m3" | "m³" | "kg"                  /* glued: "12m2", "0.5m3", "30kg"; read only in a full expression (section 4.1), an error anywhere else */

(* Words. Letters, digits and underscores; segments joined by single dots (xray names, Pset_X.Prop). *)
Word          ::= WordStart WordChar* ( "." WordChar+ )*
WordStart     ::= [A-Za-z_] | ( [#xC0-#xFFFF] - Space )         /* "≠", "×", "é" and "日" are word characters */
WordChar      ::= [A-Za-z0-9_] | ( [#xC0-#xFFFF] - Space )
Space         ::= " " | #x9 | #xA0 | #x2007 | #x202F            /* the two no-break spaces #x2007 and #x202F lie in the range above and still separate tokens */

(* Colours (for tint). A hash and exactly six hex digits, not followed by a letter, digit or underscore. Any other hash starts a comment. *)
Colour        ::= "#" Hex Hex Hex Hex Hex Hex
Hex           ::= [0-9a-fA-F]

(* Punctuation. Two-character operators are read before one-character ones. *)
Punct         ::= "==" | "!=" | "<>" | "<=" | ">=" | "=" | "<" | ">"                /* "≠", "≤" and "≥" are Words that the parser accepts as comparisons, see the notes */
                | "(" | ")" | "[" | "]" | "{" | "}" | ":" | "," | "+" | "-" | "*" | "/" | "&" | "&&" | "^"

(* A comment runs from its first mark to the end of the line. Outside strings only. *)
Comment       ::= ( "--" | "#" ) [^#xA#xD]*
```

Lexical notes:

- A character that is not in any rule is an error (for example `!` alone, `'`, `?`, `;`). A single quote is reported as "use double quotes".
- A line with a lexical error is dropped as a whole. The other lines still parse.
- The lexer has a limit on the whole source and on the number of lines (section 10).
- Keywords are ordinary words to the lexer. The parser decides what they mean at their place in a statement.
- Space, tab and the no-break spaces U+00A0, U+2007 and U+202F separate tokens. U+2007 and U+202F are inside the word range
  (#xC0-#xFFFF) but are taken out of it, so a pasted text with them still splits into words.
- `--` starts a comment wherever it stands outside a string, even glued to a number: `5--3` is the number 5 and a comment. Write
  `5 - -3` or `5 - (-3)`. A lone `#` that is not a colour starts a comment too.
- **No line continuation.** A statement ends at the end of its line; a backslash is an error, and a line that goes on is read
  as a new statement.
- **Durations are in seconds or minutes.** The units are `s`, `sec`, `secs`, `second` and `seconds`, and `min`, `mins`, `minute` and
  `minutes` (`wait 2 minutes` is `wait 120 seconds`); `2ms` and `2x` are lexical errors. A time written with no unit (`for 3`) still
  counts as seconds but gives the warning `value.time-unit-missing`; write `for 3 seconds`.
- The comparison signs `≠`, `≤` and `≥` are ordinary words to the lexer, so they need a space on each side: `a ≠ b`. Glued to a
  number (`3≠4`) the lexer reports "Unexpected `≠` right after the number 3"; glued between two words (`x≠y`) they make one word
  `x≠y`, which is a name that does not exist.
- A number may not be followed by a letter other than a time unit: `2x` and `1e3` are errors. The criteria of
  `where` are read with the same lexer, so they cannot hold an exponent either (section 8).

## 2. Statements and lines

```ebnf
Statement     ::= Simple | Together | Repeat | ForEach | ForEachIssue | ForEachIn | ForEachValue | ForEachChunk | While | RepeatWith | If | Try | Throw | Check | CheckWhere | CheckExpect | Def      /* Def only at the top level, section 2.1 */
                | Param | Use | UseExt                                                                         /* only at the top level, section 2.2 */

(* Block statements. The header is one line; the body is the statements up to the closing line. *)
Together      ::= "together" EOL Script "end" "together"
Repeat        ::= "repeat" Expr ( "times" | "time" ) EOL Script "end" "repeat"
ForEach       ::= "repeat" "for" "each" ( "element" | "elements" ) "in" Elements EOL Script "end" "repeat"
                | "repeat" "for" "each" ( "set" | "sets" ) "in" "sets" EOL Script "end" "repeat"      /* "sets" is accepted after "each" like "elements" */
ForEachIssue ::= "repeat" "for" "each" ( "issue" | "issues" ) ( "in" "issues" )? ( "where" ( Str | Query ) | "in" "order" "of" IssueOrder )* EOL Script "end" "repeat"   /* each of where and in order of at most once; `it` is the issue */
IssueOrder    ::= "nearest" | "priority" | "number" | "route"
(* where: a single quoted text that is the Issues filter ("Type = 'Inspection'", the old form), or the criteria of section 8 over the fields
   of an issue: title, status, number, priority, level, type (where status = "open" and priority = High). A quoted text alone, or followed
   by in order of, is the filter; a quoted name followed by an operator starts the criteria. *)

(* The generic loop: one loop over any collection of an extension or of the core (elements, sets, storeys, issues). *)
ForEachIn     ::= "repeat" "for" "each" ItemWord LoopName? "in" LoopSource LoopTail* EOL Script "end" "repeat"
ItemWord      ::= QName                                            /* the singular of a collection: element, set, storey, issue, clash, change, activity, system */
LoopName      ::= Word - "in"                                      /* optional: holds the row, like `it` */
LoopSource    ::= Elements                                         /* when the item is element */
                | QName                                            /* the plural of the collection: sets, storeys, issues, clashes, changes, activities, systems */
LoopTail      ::= "where" ( Criteria | Str )                       /* Str (quoted) for issues: the text of the Issues filter; Criteria over the fields of the collection otherwise */
                | "in" "order" "of" QName ( "descending" | "ascending" )?   /* each tail at most once */
QName         ::= Word                                             /* a name, or namespace "." name: clashes, clash.clashes */

(* One-line statements. *)
Simple        ::= Fly | FlyView | Orbit | SetStmt | ModeStmt | ApplyStmt
                | Visibility | Overlays | SelectStmt | Caption | Label | Hover | Wait | Put | FadeNew | CallStmt | Return
                | ExitRepeat | NextRepeat | ExitHandler | Seed                      /* section 2.2 */
                | Schedule | At | Tint | Explode | Collapse | Focus | Section          /* the 4D statements, section 3.1 */
                | Run | Export                                                         /* an operator of the registry, section 3.2 */
                | WalkTo | FlyIssue | Examine | IssueStatus | Complete | Speed | CutLevels /* issue rounds, section 3.3 */
                | AddStmt | SubtractStmt | Log                                           /* numbers and the console, section 3.3 */
                | Ghost | Desaturate | Highlight | ClearLook | Legend                     /* look, section 3.4 */
                | Global | PutKey | Append | Prepend | Insert | Delete                                                     /* names and key-value text, section 3.5 */
                | Ask | Answer | Confirm | StopTask | OnError                          /* task statements, only in a script that starts with `script task`, section 3.5 */
                | ExtStmt                                                               /* a statement an extension declares, section 13 */
ExtStmt       ::= Word Token*                                      /* read by the extension that owns the first word; the page of the extension gives its rules */

(* The extension line. `use` + String stays the library form (rule Use). *)
UseExt        ::= "use" ExtName UseOption*
ExtName       ::= "clash" | "film" | "fourd" | "issues" | "plant" | "revision" | "scan" | "zones"
UseOption     ::= Word Expr?                                       /* each option belongs to its extension; see the extension pages listed in section 13 */

(* A closing line holds nothing after its block word. Any other "end" line is an error. *)
```

Each statement occupies one line. The header of a block statement is the whole line: nothing may follow `together`, and
nothing may follow the `in` elements of a `repeat for each` line. A line that starts with `end` must be `end together`,
`end repeat`, `end if`, `end try` or `end <name>` (for a handler or function) and must close the block that is open. Nesting is at most
8 blocks deep (section 10).

### 2.1 Decisions, loops and your own commands

A script is compiled to a fixed timeline before it plays, so all flow control is decided **when it compiles**, over what is
known then: numbers, text, names, the model (element counts, through the criteria query engine) and the 4D plan. There is no
branching at run time.

```ebnf
If            ::= "if" Cond "then" Simple                          /* one-line form: one plain statement, no block word */
                | "if" Cond "then" EOL Script
                  ( "else" "if" Cond "then" EOL Script )*
                  ( "else" EOL Script )?
                  "end" "if"
Try           ::= "try" EOL Script "catch" Word? EOL Script "end" "try"   /* the catch part runs on a run-time error of the try part (below) */
Throw         ::= "throw" Full?                                    /* with text: raises script.thrown; alone, only inside a catch: raises the caught error again */
Check         ::= "check" String "for" "each" Word "in" ( Elements | NodeList ) ( "as" ( "warning" | "error" ) )? EOL Script "end" "check"   /* a task only, at the top level; each element goes through the lines (section 3.5.2) */
CheckWhere    ::= "where" Cond                                     /* inside a check: an element for which it is false is not applicable and is not counted */
CheckExpect   ::= "expect" Cond ( "else" Str )?                    /* inside a check: the first that is false gives the result; the reason is the text, else the condition as written */
While         ::= "repeat" ( "while" | "until" ) Cond EOL Script "end" "repeat"
RepeatWith    ::= "repeat" "with" Word "from" Expr ( "to" | "down" "to" ) Expr ( "by" Expr )? EOL Script "end" "repeat"

(* Your own commands. A handler (on) is called as a statement and puts its statements on the timeline where it is called.
   A function is called in an expression and gives back a value; it computes only, so it holds put, if, repeat and return. *)
Def           ::= Handler | Function
Handler       ::= "on" Word ( Word ( "," Word )* )? EOL Script "end" Word          /* the closing word is the handler's name */
Function      ::= "function" Word ( Word ( "," Word )* )? EOL Script "end" Word
CallStmt      ::= Word ( Full ( "," Full )* )?                     /* a handler's name, as the first word of a line */
Return        ::= "return" Full?                                   /* with a value in a function; without one in a handler (stops it early) */
```

- `else if` and `else` stand alone on their line (`else if <Cond> then` ends the line); the statements of the branch follow
  below. `else` comes last and only once. A one-line `if` holds one plain statement: not `together`, `repeat`, `if`, `on`,
  `function`, `else`, `end`, and not `param` or `use` (which are top-level only; the parser rejects them after `then`).
  `return` is plain, so `if n <= 1 then return 1` works.
- `repeat while` runs while the condition is true, `repeat until` runs until it is true. A loop runs at most 500 passes
  (`LIMITS.maxIterations`); then the compiler stops it with an error that names the line (section 10). The statements of all
  passes count against the step limit.
- `try` / `catch [name]` / `end try`: `catch` stands alone on its line (with an optional name), once, inside the `try`; a `try` without a `catch` is
  `block.try-no-catch`, a stray `catch` `block.catch-misplaced`, and a `try` that is never closed `block.unclosed-plain`. The `catch` part runs
  when a statement of the `try` part has a run-time error, and the name and `the error` hold the record `message`, `code`, `line` (and `op`
  when an operator was refused, with the code `op.refused`, whatever `on error` says). A bare `throw` is allowed only in a `catch`
  (`syntax.throw-bare`); `throw "text"` raises `script.thrown` anywhere. Not caught: syntax errors, the check before a run (names, operators),
  the limits of section 10, Stop and `stop task`; control flow (`return`, `exit repeat`, `next repeat`) passes through. In a film the
  compiler decides while it unrolls (the first error of the `try` part sends it to the `catch` part); in a task it happens at run time. The
  editor's check reads the `catch` part too, with an empty record, and lets a run-time error in the `try` part pass.
- `repeat with i from a to b` counts up by 1, or by the `by` step (more than 0); `from a down to b` counts down by 1 or by the
  step. The bounds and the step are worked out once. A loop that cannot run (`from 5 to 1`) gives a warning. The name is the
  loop's own: it has its previous value (or none) again after the loop, like `index`.
- A handler or function **may stand anywhere at the top level**, before or after the lines that call it (they are read first).
  A definition inside another block is an error. The names of handlers and functions are case-insensitive, are not words of the
  language (section 6) and are unique; a clash is an error. A handler nobody calls gives a warning (its lines are checked
  only where they run).
- **Names.** A call has its own names: its parameters and the names it `put`s. It reads, in order, its own and then the script's
  (global) names. `put` inside a handler or function always makes or changes its own name; it never changes a global. `it` (the
  element or set of the loop the call was made in) is passed through. `index` and a `repeat with` name belong to the frame that
  runs the loop.
- A call gives one value for each parameter (a wrong count is an error that shows the right form). The values are worked out
  where the call is written. Handlers and functions may call each other and themselves (recursion) up to 16 calls deep; the 17th
  is an error. A handler's statements start where it is called and take time like inline statements; the line of a cue is the
  line inside the handler, and an error inside it says where it was called from.
- A `function` cannot hold statements for the timeline (`fly`, `wait`, `show`, `caption`, a handler call, ...); that is an error.
  `return` outside a function or a handler is an error.
- In `where` clauses and the `class` shorthand a bare word in a value position that is the name of a variable stands for its
  value (`where storey = name`); put text in double quotes to keep it as text.

Example: a handler called in a counting loop, a function in a condition, a guard that looks at the model.

```xrayanim
function isTop n
  return n = 3
end isTop

on showFloor name
  if there are (where class = IfcWall and storey = name) then
    fly to where storey = name over 2 seconds
    caption name for 2 seconds
  end if
end showFloor

repeat with i from 1 to 3
  showFloor "Level " & i
  if isTop(i) then caption "Top floor" for 1 seconds
end repeat
show issues
```

### 2.2 Loop exits, text loops, parameters and libraries

```ebnf
ExitRepeat    ::= "exit" "repeat"                                  /* leave the innermost loop; an error outside a loop */
NextRepeat    ::= "next" "repeat"                                  /* skip to the next pass of the innermost loop */
ExitHandler   ::= "exit" Word                                      /* Word is the name of the handler it stands in; an error elsewhere */
ForEachChunk  ::= "repeat" "for" "each" ChunkUnitAny Word "in" Full EOL Script "end" "repeat"
ForEachValue  ::= "repeat" "for" "each" ( Word "," )? Word "in" Full EOL Script "end" "repeat"   /* over a list: the items; over a record: key, value (one name: the value); at most 10 000 passes in a task, 500 in a film */
Seed          ::= "set" "the" "random" "seed" "to" Expr
Param         ::= "param" Word "default" ( String | "-"? Number | BoolWord )
Use           ::= "use" String                                     /* the name of a saved script */
```

- `exit repeat` and `next repeat` work in every loop (`repeat N times`, `while`, `until`, `with`, `for each`), also from inside an
  `if` or a `together` of the loop. The time the loop body had reached is kept. `exit <handler>` is like `return` in a handler;
  in a function write `return <value>`. Outside a loop, or outside a handler of that name, they are errors with the line.
- `repeat for each item v in x` runs once for each piece of the text `x` (also `word`, `line`, `char`, `character`, and the
  plurals `items`, `words`, `lines`, `chars`, `characters`: `ChunkUnitAny`); `v` holds the piece and is the loop's own name. Up
  to 500 pieces. `repeat for each sets in sets` and `repeat for each elements in ...` are accepted like the singular.
- `param floor default "Level 1"` declares a **parameter**: a name that has the default unless a value is given from outside
  (the Parameters form of the Script tab, `xray-4d render --param floor="Level 2"`, `xray-pack --script-param`, or the `params`
  option of `window.__xrayScript.compile`). The value is read as the type of the default (text, number or yes/no); a value of
  the wrong kind is an error on the `param` line. A value for a name the script does not declare is a warning. Parameters
  stand at the top level, are not words of the language (section 6) and have unique names.
- `use "Floor helpers"` pulls in the handlers and functions (only those) of the saved script of that name (the Script tab; on the
  command line the file `Floor helpers.xrayanim` in the `--use-dir` folder, or next to the script for the skill checker). The
  statements, parameters and `use` lines of the library are not run, except that its own `use` lines are followed. A missing
  library is an error that names it; libraries that use each other in a circle are an error; a handler of the script itself
  wins over a library handler of the same name (a warning). A line that starts with an unknown word in a script that has a `use`
  line is read as a call of a library handler, and checked when the script compiles. An error inside a library handler is
  reported on the line of the script that called it, with the library line in the message.

## 3. Simple statements

```ebnf
(* Options. Each keyword may appear at most once in one statement, in any order. *)
OverOpt       ::= "over" Quantity
EaseOpt       ::= "ease" Ease
MarginOpt     ::= "margin" Expr
ForOpt        ::= "for" Quantity
FadingOpt     ::= "fading" "over"? Quantity

Quantity      ::= Expr Unit?                                       /* seconds or minutes, or degrees where the statement says so; no unit: seconds, with a warning */
Unit          ::= "s" | "sec" | "secs" | "second" | "seconds"      /* a separate word; glued units are read by the lexer */
                | "min" | "mins" | "minute" | "minutes"            /* times only: a minute is 60 seconds */

Ease          ::= "linear" | "inout" | "inoutsine" | "in" "out"? | "out"

Fly           ::= "fly" "to" Elements ( OverOpt | EaseOpt | MarginOpt )*
FlyView       ::= "fly" "to" ( "view" | "shot" ) String ( OverOpt | EaseOpt )*
Orbit         ::= "orbit" Expr ( "degree" | "degrees" | "deg" )? ( "about" Elements )? ( OverOpt | EaseOpt )*

SetStmt       ::= "set" Word "to" SetValue ( OverOpt | EaseOpt )*
SetValue      ::= String
                | ( BoolWord | Word )                              /* only when it is alone: the line ends or an option keyword follows */
                | Expr ( "," Expr )*                               /* a number, a name, or a list of numbers */
BoolWord      ::= "true" | "on" | "yes" | "false" | "off" | "no"

ModeStmt      ::= "mode" ModeWord
ModeWord      ::= "ghost" | "solid" | "radiograph" | "glow" | "cutaway" | "seethrough"

ApplyStmt     ::= "apply" "preset" String

Visibility    ::= ( "show" | "hide" | "isolate" ) Elements FadingOpt?

(* Playback. Issues and drawings are hidden while a script plays (the player does that); a script shows them only when it says so.
   They come back as they were when playback ends. Instant. *)
Overlays      ::= ( "show" | "hide" ) Overlay ( ( "," | "and" ) Overlay )*
Overlay       ::= "issues" | "drawings"
(* The default fade for elements that appear or disappear from here on; "instantly" is 0. *)
FadeNew       ::= "fade" "new" "elements" ( "over" Quantity | "instantly" | "instant" )

SelectStmt    ::= "select" ( "nothing" | "none" | Elements | SelectIssues )
(* The issues extension: select issues in the Issues list (the multi-selection). Runs the operator issues.select. *)
SelectIssues  ::= "all" "issues"
                | ( "issues" | "issue" ) ( Expr ( "," Expr )*                                  /* issue numbers */
                                         | "within" Length "of" "issue"? Expr SameLevel?      /* within N m of issue N */
                                         | "where" Str )                                       /* an Issues query */
SameLevel     ::= "on" "the"? "same" "level"

Caption       ::= "caption" Str Str? ForOpt?                       /* a bare word after the title is read as text, see Str */

Label         ::= "label" Elements "with" Field ( "," Field )* ForOpt?
Field         ::= Word | String                                    /* name, class, storey, material, globalid, type, activity, percent, finish, or "Pset_X.Prop" */

Hover         ::= "hover" Elements ForOpt?

Wait          ::= "wait" Quantity

Put           ::= "put" Full "into" ( Word | Place )               /* a value (section 4); a name must not be a reserved word (section 6); a Place changes one part of a list or record */
Append        ::= "append" Full "to" Place                         /* the end of a list; a new list is stored, the old one is not changed */
Prepend       ::= "prepend" Full "to" Place
Insert        ::= "insert" Full "into" Place "at" Expr             /* in front of that place (1 to the length + 1) */
Delete        ::= "delete" Place                                   /* delete item 2 of L, delete field "k" of R */
Place         ::= PlaceStep* Word                                  /* the name of a list or record, with the parts to reach in front, outermost last: item 2 of the rows of R */
PlaceStep     ::= "item" Expr "of" | "field" ( String | Word ) "of" | "the" Word "of"
```

Notes on the simple statements:

- `set` takes a Word as the path. The path is checked against the settings of the model by the compiler (section 10 and
  [animation-script.md](animation-script.md#settings-paths)); the grammar accepts any word.
- A `Caption` text after the title is taken when the next token is a string or a word other than `for`.
- `Field` in `label` may be a word or a string. The compiler knows the names `name`, `class`, `storey`, `material`,
  `globalid`, `type`, `activity`, `percent` and `finish` (any case; the last three are for 4D, see section 12), and any
  `"Set.Prop"` with a dot.

## 3.1 The 4D statements

The 4D statements play a 4D plan (`FourDPlan`, `web/src/schedule/types.ts`) and direct the film on top of it. A plan is found by
name when the script is compiled (the `plans` option of `compileScript`; the viewer gives the plans it has loaded).

```ebnf
(* schedule starts the plan; the cue is a schedule4d cue over the given time. View, from and to are recorded in the cue
   for the host to rebuild the plan with. Without over: the plan's own film length. *)
Schedule      ::= "schedule" String ( ViewOpt | FromOpt | ToOpt | OverOpt | FadeOpt )*
FadeOpt       ::= "fade" Quantity                                  /* how long a new element fades in: schedule4d.fadeIn, seconds */
ViewOpt       ::= "view" ( "planned" | "actual" | "variance" )
FromOpt       ::= "from" String                                    /* "YYYY-MM-DD" */
ToOpt         ::= "to" String

(* at puts the statements after it at that moment of the running schedule. The date is "YYYY-MM-DD", or with a time
   "YYYY-MM-DDTHH:MM" or "YYYY-MM-DDTHH:MM:SS"; the milestone is a name of the plan (any case). *)
At            ::= "at" ( "date" | "milestone" ) String

Tint          ::= "tint" Elements ( TintColour | TintBy ) FadingOpt?
TintColour    ::= Colour | ColourName | String | TintOff | Word   /* any other Word parses too; the compiler checks it and says "I do not know the colour" */
TintOff       ::= "off" | "none" | "clear"
ColourName    ::= "red" | "orange" | "yellow" | "green" | "teal" | "cyan" | "blue" | "indigo" | "purple" | "magenta"
                | "pink" | "brown" | "grey" | "gray" | "white" | "black"

Explode       ::= "explode" ( "storeys" | "radial" ) ( ByOpt | OverOpt )*
ByOpt         ::= "by" Expr                                        /* the factor, 0 to 10 */
Collapse      ::= "collapse" OverOpt?
Focus         ::= "focus" ( "nothing" | "none" | Elements )
Section       ::= "section" "box" ( "off" OverOpt?
                                  | "around" ( "storey" String | Elements ) OverOpt? )
```

### 3.2 Operators

`run` calls an operator of the registry (the command palette lists them; the MCP tool `op_list` too) at this moment of the score. Only
**read and view** operators may be run (an export operator only with `export`, below): a score can be scrubbed and is restored after a demonstration, and a change of stored data
cannot be scrubbed back. The id is one dotted word (`model.info`, `select.where`). The compiler checks the id, that the operator is
offered to scripts, and the parameters (after working out the expressions) against the operator's schema; a fault is an error on the
line. A parameter given twice is an error. The statement lasts nothing, counts as one step of the limit, and runs once (scrubbing
back does not run it again). A refusal while playing (no model, nothing selected) shows as a message and the score goes on.

```ebnf
Run           ::= "run" Word ( "(" ( RunArg ( "," RunArg )* )? ")" )? ( "into" Word )?   /* `into` only in a task, section 3.5 */
Export        ::= "export" ( Word "(" ( RunArg ( "," RunArg )* )? ")" | FieldExport )
(* The issues extension: an interactive page and/or PDF sheets for people on site, from the selection unless `for` says otherwise. Runs the
   operator issues.exportField (an export operator; the browser downloads the file, one zip when there are several). With a `with` clause, what it
   does not name is off. *)
FieldExport   ::= "field" Str ( "as" ( "html" | "pdf" | "both" ) | "for" FieldWhich | "with" FieldItem ( "," "and"? FieldItem )* )*
FieldWhich    ::= "the"? ( "selection" | ( "shown" | "filtered" | "open" | "all" ) "issues"? | ( "issues" | "issue" ) "within" Length "of" "issue"? Expr SameLevel? )
FieldItem     ::= "gps" | "compass" | "heading" "up" | "nearby" | "photos" | "progress" | "site" "plan" | "summary" | "per" "level" | "one" "file" "per" "level"
                | ( "captions" | "caption" ) Str?                  /* the caption words: number, id, tags, title, a property; default "number, title" */
RunArg        ::= Word "=" Full                                    /* the parameter name, then its value */
```

```xrayanim
run model.info
run select.where(criteria = "class = IfcWall")
```

`export` is the same statement for an operator that **hands out a file**: it only reads the model and the issues and changes nothing that is stored,
so a script may use it, but only written this way, so that a download never happens by accident. `run` refuses such an operator and says to write
`export`; `export` refuses an operator that does not export. The browser downloads one file, or one zip when the operator writes several. The one
export operator of a script is `issues.overhead`: the overhead plan of the issues as SVG or HTML, for a subset (`where`, `near` with `radius`,
`region` such as `level:Deck` or `bbox:0,0,40,25`) or one file per value (`splitBy`). An HTML page has a collapsible properties panel on the
right; `panes` (`both`, `plan`, `3d`) and `panel` (`open`, `closed`, `none`) set the layout the page starts with (default both and closed).

```xrayanim
export issues.overhead(format = "html", where = "Priority = 'High'")
export issues.overhead(format = "html", look = "glow", splitBy = "level", where = "Status = 'Open'")
export issues.overhead(format = "svg", near = "#12", radius = 15, sameLevel = true, title = "Around #12")
export issues.overhead(format = "html", panes = "plan", panel = "open")
export issues.overhead(format = "html", gps = true, nearby = 40)
export issues.overhead(format = "html", gps = true, nearPin = 12)
```

The pins of the field issues have view operators of their own. Their queries are in the language of the issue table (the columns
of the Issues filter: `Type`, `Status`, `Level`, `unit`, `Set.Prop` such as `Field.Specialty`); see the manual, chapter Issues.

```xrayanim
run issues.pinsColour(by = "Type")
run issues.pinsHide(where = "Type = 'RFI'")
run issues.pinsOnly(where = "Field.Specialty = 'Electrical' AND unit = '20'")
run issues.pinsShow(where = "Type = 'RFI'")
run issues.filter(where = "status = 'Open'")
run issues.pinsReset
```

Notes on the 4D statements:

- `schedule` does not wait: the statements after it start together with it, and the script lasts at least as long as the schedule.
  The last `schedule` before an `at` is the running one. `at` before any `schedule` is an error.
- `at date` and `at milestone` do not wait for the statements before them either: they put the next statements at that
  moment of the schedule, so the blocks of a directed film may overlap. The moment is computed through the plan's time map
  (plan time to video seconds), scaled to the `over` time of the schedule. A date outside the plan counts as its nearest end and
  gives a warning. An unknown plan, an unknown milestone and a text that is not a date are errors with line and column.
- A time inside a hold of the time map (the pause at a milestone) cannot be named by a date; `at milestone "name"` is the first
  second of the hold, and a `wait` after it reaches the rest of it.
- In `tint where class = IfcWall red` the last word is the colour (the rule is in the Criteria rule, section 5). Put a value
  that looks like a colour in double quotes. The parser takes any word as the colour; the compiler accepts `Colour`, a
  `ColourName` or a string that is one of them, and reports anything else with a "did you mean".
- Example (the plan "Tower A" of the tests has the milestone "Frame complete"):

```xrayanim
schedule "Tower A" view planned over 120 seconds
at date "2027-03-01"
  explode storeys by 1.5 over 2 seconds
at milestone "Frame complete"
  caption "Frame complete" for 2 seconds
at date "2027-09-01"
  collapse over 2 seconds
```

- `focus active` sets the x-ray focus to the active elements (the schedule runner already does this while a schedule runs, so the
  statement is for moments where the focus was changed); `focus nothing` gives it back to the selection.

### 3.3 Issue rounds

A script can walk an inspector round the issues of the open model: to the pin of each, look at it, and close it in the simulation. The
statements need the issues of the open model (the Issues tab); `repeat for each issue` takes the issues that have a pin, and `it` is the
issue. The filter after `where` is the text of the Issues filter, in quotes (a text with `&` is joined first). `in order of nearest` is a
nearest-neighbour route that begins at the camera; `priority` goes from the most urgent; `number` (the default) is the order of the pin numbers; `route` is an
efficient walk: the issues are grouped by level (the level of the selected issue first, else the lowest, then the nearest level in height), each level is
a nearest-neighbour path improved by 2-opt, and between levels the walker passes the nearest stair, ramp or ladder of the model (else straight). The console line
`route:` gives the levels, the metres and the minutes at 1.4 metres per second. Every issue statement writes one line to the console (`[script]`, the simulated clock,
what happened) and a round ends with a summary line.
An issue is `it`, the number on a pin (`issue 12`) or a guid in text.

```ebnf
WalkTo        ::= "walk" "to" IssueRef ( "at" Expr ( "metres" | "meters" | "metre" | "meter" | "m" ) ( "per" ( "second" | "sec" | "s" ) | "/" "s" ) | OverOpt )*   /* at and over are alternatives */
FlyIssue      ::= "fly" "to" IssueRef OverOpt?
Examine       ::= "examine" IssueRef ForOpt?
IssueStatus   ::= "set" "status" "of" IssueRef "to" Str
Complete      ::= "complete" IssueRef                                /* the same as: set status of IssueRef to "Closed" */
Speed         ::= "speed" "up" Expr ( "times" | "time" | "x" )?     /* the whole film plays N times faster; the simulated clock stays real */
AddStmt       ::= "add" Expr "to" Word                              /* the name holds a number (put) */
SubtractStmt  ::= "subtract" Expr "from" Word
CutLevels     ::= "cut" "levels" ( "on" | "off" | "auto" )         /* a round also cuts the 3D view with the section box at the level walked (auto: buildings only) */
Log           ::= "log" Str                                         /* console.info: [script], the simulated clock, the text */
SimValue      ::= "the" "elapsed" "time" | "the" "walked" "distance"   /* seconds of the simulated clock; metres walked so far */
IssueRef      ::= "issue" Operand                                    /* it, a pin number or a guid as text */
```

`walk to issue` moves a person marker in a straight line on the plan at 1.4 metres per second, with a fading trail; the 3D camera follows
at eye height. A walk that would take longer than 12 seconds at that pace is sped up to 12; `at` and `over` are exact. `fly to issue` flies
to the issue's own viewpoint, else frames its pin. `examine issue` rings and pulses the pin in the plan and in 3D and shows a caption with the
number, type and title. `set status` and `complete` are **simulated**: the pin changes colour and a counter reads `Closed 12 / 58`, and when the
script ends or is stopped every issue is as it was. Nothing is written to the issues, the ledger or any file. A script with these statements
shows the issue pins by itself, as if it began with `show issues`.

```xrayanim
repeat for each issue in issues where "Type = 'Inspection'" in order of nearest
  walk to issue it at 1.4 metres per second
  examine issue it for 3 seconds
  if the status of it = "In progress" then
    complete issue it
  end if
end repeat
```

```xrayanim
repeat for each issue in issues in order of priority
  walk to issue it over 4 seconds
  fly to issue it over 1.5 seconds
  caption "#" & the number of it && the title of it for 2 seconds
  set status of issue it to "In progress"
end repeat
walk to issue 1
```

## 3.4 Look

The look statements are read by the kernel and compiled by the look extension (`use look` is not needed; the words are soft).

```ebnf
Ghost         ::= "ghost" Elements ( TintOff | ByPercent )? FadingOpt?
Desaturate    ::= "desaturate" Elements ( TintOff | ByPercent )? FadingOpt?
Highlight     ::= "highlight" Elements ( TintColour )? ( FadingOpt | ForOpt )*
ClearLook     ::= "clear" "look" ( "of" Elements )? FadingOpt?
ByPercent     ::= "by" Expr "percent"?                             /* 0 to 100 */
TintBy        ::= "by" FieldName TintByOpt*
FieldName     ::= QName | String                                   /* a column: storey, class, fourd.percent, "Pset_WallCommon.FireRating" */
TintByOpt     ::= "ramp" RampName "reversed"?
                | ( "colours" | "colors" ) TintColour ( "," TintColour )*
                | "from" Expr "to" Expr
                | "steps" Expr                                     /* 2 to 9 */
                | "as" ( "categories" | "numbers" )                /* each option at most once; ramp and colours exclude each other */
RampName      ::= "viridis" | "heat" | "blues" | "traffic" | "diverging" | "safe" | "bright"
Legend        ::= "legend" ( "off" | LegendTitle? ( "with" LegendEntry ( "," LegendEntry )* )? ForOpt? )
LegendTitle   ::= String ( "&" StrPart )*                           /* starts with a quoted text */
LegendEntry   ::= TintColour Str
```

In `tint` and `highlight` a trailing tint colour ends the criteria; in `ghost` and `desaturate` a trailing `off`, `none` or `clear` does; the value-due test is the same as for `tint`.

## 3.5 Tasks

A script whose first non-comment line is `script task` is a **task**. It has the same lexer, parser and syntax tree as a film, but it is not
compiled to a timeline: it **runs one statement after another on the open viewer** (or, from the command line, on the model files), and it may
change stored data. Branches, loops, handlers, functions, `exit`, `next`, `put`, `add`, `subtract`, parameters and `use` libraries all work at run
time, so a condition can depend on what an operator returned. A film stays compile-time and scrubbable; a task cannot be scrubbed or recorded.
Before it runs, the whole task is checked like a film (names, operators, parameter names), so a typo is found before the first operator runs.

```ebnf
TaskScript    ::= "script" "task" EOL Script                       /* the first non-comment line; "script" anywhere else is an error */
ResultValue   ::= "the" "result" | "the" "error" | "the" FieldWord "of" "the" "result"   /* the result of the last run (a real list or record, section 4), or the message of its refusal; a record's fields by name */
OnError       ::= "on" "error" "continue"                          /* a refused operator no longer stops the task: the result is empty, the error holds the message */
                | "stop" "on" "error"                              /* back to the default: a refusal stops the task */
StopTask      ::= "stop" "task" Str?                               /* ends the run here; not a failure */
Ask           ::= "ask" Str ( "default" Str )?                     /* it holds the text typed */
Answer        ::= "answer" Str ( "with" Str ( "," Str )* )?        /* buttons; it holds the one chosen (OK when none are named) */
Confirm       ::= "confirm" Str                                    /* it holds yes or no */
Global        ::= "global" Word ( "," Word )*                      /* inside a handler or function: these names are the script's own, not new local ones */
PutKey        ::= "put" Full "into" "value" Full "of" Word         /* set one key of a key-value text */
KeyValue      ::= "value" Full "of" Operand | "the" ( "keys" | "values" ) "of" Operand   /* read one key; the keys, one per line (usable in repeat for each line) */
```

`global` lives in `Global` and `PutKey`, `KeyValue` also work in films, since they only compute text. `the result` of an operator is the real value
the operator returned (a record, a list, text, a number): `the status of the result`, `item 1 of the result` and `repeat for each row in the result` read
it directly. Used as text (`log the result`, `& the result`) it is written exactly as the older text form was, one `key: value` line per field.
An operator parameter takes a list or a record as it is: `run issue.bulkUpdate(ids = [12, 14], fields = {status: "Closed"})`; the older text forms
still work. A film's `run` and `export` take them too. The rest of this section is for tasks.

```xraytask
script task
-- Close the issues the person names, then say how many are left.
ask "Which status do you want?" default "Closed"
put it into newStatus
run issue.bulkUpdate(where = "priority = 'Low'", fields = "status: " & newStatus)
run issues.summary
log "left open: " & value "Open" of (the byStatus of the result)
```

**The result.** After `run`, `the result` holds what the operator returned as text: a number or a yes/no stays itself, a list is lines, a
record is `key: value` lines (a nested value is compact JSON), and `the <field> of the result` reads one field. `run ... into name` keeps it
under a name for later. When the operator refuses (no model, a bad parameter, nothing selected), `the result` is empty and `the error` holds the
message, and `the code of the error` its code. A parameter the operator wants as a list takes text: one item per line, or items separated by commas.

**Key-value text.** `value "k" of x` reads the line `k: ...` of a text (a JSON object text works too), `put "v" into value "k" of x` sets or adds it,
and `the keys of x` is the keys, one per line.

**What a task may run.** Any operator that has a script, palette or MCP surface, except those that replace a whole store (`config.reset`,
`config.load`, `config.restore`). The effect decides:

| Effect of the operator | `run` in a task | In a film (`script`) |
| --- | --- | --- |
| read, view | runs | runs |
| write (changes stored data: issues, sets, views, settings) | runs; the call is written to the activity ledger as `task` | refused |
| export (hands out a file) | only with `export <operator>(...)`; `run` refuses it | only with `export`, and only the operators with a script surface |
| destructive | asks first: a dialog in the viewer, `--yes` on the command line, the agent chip over MCP | refused |

**Film statements in a task.** `fly to`, `camera`, `orbit`, `wait`, `show`, `hide`, `isolate`, `select`, `mode`, `caption`, `set`, `tint`, `explode`,
`collapse`, `section` and `log` run live, each as a one-statement film that ends before the next statement starts. `together`, `at date`, `at milestone`,
`schedule`, `speed` and `cut levels` belong to a film's timeline and are refused in a task with a message that points to films.

**People.** `ask`, `answer` and `confirm` open a dialog in the viewer. Without a person (the command line, an agent) the answers come from `--answer`
(or the `answers` of `script_run`) in order, then from the `default` of an `ask`; an `answer` or `confirm` with no answer, and an `ask` with neither, stop the task with that message.

**Undo and the ledger.** The whole run is one undo step. It puts back the camera, the selection, the settings, the issues and the saved views, and every
operator that returns its own inverse. A write operator of a store that none of these cover is listed when the run ends as not undoable.

**Limits of a task.**

| Limit | Value | Result when exceeded |
| --- | --- | --- |
| Statements in all | `scripts.task.maxSteps`, 100 000 unless changed (1 000 to 10 000 000; loops count every pass) | The task stops with the line. |
| Passes of one loop | the same number as the statements | The task stops with the line. The check before the run uses this limit too, not the film limit of 500 passes. |
| Call depth | 64 | The task stops with the line. |
| Time | `scripts.task.maxSeconds`, 600 seconds unless changed | The task stops between two statements. |
| Stop button | the Stop button of the Script tab | The task stops between two statements; what it did stays, and Undo takes it back. |

Entry points: the **Run task** button of the Script tab (progress shows the line and the operator; the log and the problems sit under the editor), the command
palette entry **Run task…** (a saved script), `xray run-task task.xrayanim [--param k=v] [--answer text] [--yes] [model.ifc]` (an operator that needs the viewer stops the task with
that reason), and the MCP tool `script_run`, which accepts a task and answers with a run id (poll `script_status` for the end and the log). Worked examples are in
[script-tasks.md](script-tasks.md).

### 3.5.2 Check blocks

```xraytask
script task
check "Doors in fire walls are rated" for each door in class IfcDoor
  where property "Pset_WallCommon.FireRating" of the host of it is not empty
  expect property "Pset_DoorCommon.FireRating" of it is not empty else "The door has no fire rating"
  expect property "Pset_DoorCommon.FireRating" of it >= property "Pset_WallCommon.FireRating" of the host of it else "Rated lower than its wall"
end check
select failures of check "Doors in fire walls are rated"
```

A `check` block is a rule. It belongs to a task, at the top level of the script (not inside another block or a handler); a film refuses it. Each element goes through the
lines of the body one at a time; `it` and the word after `for each` both are the element. The rule name is a text in double quotes and is the name of the rule for
`the results of check`, so a second `check` with the same name (ignoring case) is an error.

- `where <condition>`: an element for which it is false is **not applicable**: it is left out of the results and the counts.
- `expect <condition> [else "<reason>"]`: in order; the first that is false ends the element with the result **fail** (**warning** after `as warning`) and its reason. Without `else` the
  reason is the condition as it was written. An element that passes every `expect` is **pass**. A rule with no `expect` line gives a warning: every element passes.
- A value the viewer cannot know (`is unknown`, section 4) read by a `where` or an `expect` makes the element **not checked**, unless the condition itself asks `is unknown`.
- A run-time error of a line (a comparison of text with a number, a refused operator) is the result **error** of that element, with the message; the other elements go on.
- Other statements may stand between the lines (`put the host of it into wall`); a name they set stays after the block. Every line that runs counts toward `scripts.task.maxSteps`.

`the results of check "Rule"` is a list of records `{rule, globalid, name, class, result, reason, line}`; `the checks` is a list of records `{rule, severity, pass, fail, warning, notChecked, error, total}`;
`failures of check "Rule"` is the elements with the result fail or warning, for `select`, `tint`, `isolate`, `hide`, `show`, `label`, `section box around` and `the count of`. All three
exist once the block has ended; before that the task stops with `check.not-run`. `report.write` and `xray check` give the results to a file; see [script-checks.md](script-checks.md).

### 3.5.1 Functions for text, maths and dates

Available in films and tasks; a function of the script with the same name wins. Dates are text `YYYY-MM-DD`.

| Function | Gives |
| --- | --- |
| `length(t)`, `upper(t)`, `lower(t)`, `trim(t)` | the number of characters; the text in capitals; in lower case; without spaces at both ends |
| `replace(t, find, with)`, `offset(find, t)` | the text with every `find` replaced; the place of `find` in `t` (0 when absent) |
| `pad(n, width)`, `format(n, decimals)` | the number with leading zeros to a width; with that many decimals |
| `sin(x)`, `cos(x)`, `tan(x)`, `atan2(y, x)`, `deg(x)`, `rad(x)` | trigonometry in radians; `deg` and `rad` convert |
| `addDays(d, n)`, `daysBetween(a, b)`, `weekday(d)` | a date n days later; the days from a to b; the day name |
| `today()` | today's date (a task only; an error in a film, which must give the same film every time) |

## 4. Expressions and text

```ebnf
(* Numbers. Precedence from the lowest: + and - (left to right), * and / (left to right), unary - and +, then the primary. *)
Expr          ::= Term ( ( "+" | "-" ) Term )*
Term          ::= Unary ( ( "*" | "/" | "mod" | "div" ) Unary )*     /* mod and div round down: -7 div 2 is -4, -7 mod 3 is 2 */
Unary         ::= "-" Unary | "+" Unary | Power
Power         ::= Primary ( "^" Unary )?                           /* right to left, tighter than a minus in front: -2 ^ 2 is -4 */
Primary       ::= UnitNumber | Number | Word | CallExpr | Count | Value | SimValue | "(" Expr ")" | FPrimary | ListLit | RecordLit | ObjectValue | NodeList | CheckData   /* a Word is a name set by put, index inside a loop, or pi, empty, space, tab, comma, quote, newline */
UnitNumber    ::= Number ( UnitWord )?                             /* full expressions only: "900 mm", "2.1m", "12 m2", "30 kg" are the SI number (section 4.1) */
UnitWord      ::= "m" | "metre" | "metres" | "meter" | "meters" | "cm" | "mm" | "m2" | "m²" | "m3" | "m³" | "kg" | "kilogram" | "kilograms"   /* any case */
MinutesOf     ::= "the" "minutes" "of" Operand                      /* the minutes of a fire rating ("EI 60", "1 h"), or empty text when the value is none (section 4.1) */
Value         ::= Fact | Property | MinutesOf | EList | Chunk | NumberOf | Sort | KeyValue | ResultValue | FieldOf | Edge    /* the text, list and element values; also usable where a number goes */
Fact          ::= "the" FieldWord "of" Operand                      /* name, class, storey, type, globalid, material of an element; title, status, number, priority, level of `it` in repeat for each issue */
FieldWord     ::= QName - ( "count" | "number" | "names" | "globalids" | "classes" | "storeys" | "types" | "elapsed" | "walked" | "selection" | "first" | "last" | "keys" | "values" )   /* any field name; the compiler checks it against what the operand is (name, class, storey, type, globalid, material, title, status, priority, level, or a field of a collection row) */
Property      ::= "property" ( String | Word ) "of" Operand        /* a property key such as "Pset_WallCommon.FireRating"; empty text when missing. A Word is a variable that holds the key: put "Pset_WallCommon.FireRating" into key, then property key of it */
EList         ::= "the" ( "names" | "globalids" | "classes" | "storeys" | "types" ) "of" ElementsArg   /* comma-separated text, at most 500 values */
Chunk         ::= ChunkUnit Expr ( "to" Expr )? "of" Operand        /* item 2 of x, item -1 of x, items 2 to 4 of x, char 1 to 3 of x; on a list the items are its values, on text the pieces */
ChunkUnit     ::= "item" | "word" | "line" | "char" | "character"
ChunkUnitAny  ::= ChunkUnit | "items" | "words" | "lines" | "chars" | "characters"   /* where a plural is allowed too: the number of ... in, repeat for each */
NumberOf      ::= "the" "number" "of" ChunkUnitAny "in" Operand
Sort          ::= "sort" ( ( "items" | "words" | "lines" ) "of" )? Operand ( "descending" | "ascending" | "numeric" | "numerically" | "by" ListKey )*   /* a later direction word wins; "by" only on a list of records */
ListLit       ::= "[" ( Full ( "," Full )* )? "]"                  /* a list: [1, "two", it], []; stays on one line, at most 10 000 items */
RecordLit     ::= "{" ( RecField ( "," RecField )* )? "}"           /* a record: {status: "Closed"}, {}; at most 1 000 keys */
RecField      ::= ListKey ":" Full                               /* each key once */
ListKey       ::= Word | String                                    /* a word, or quoted text for a key with spaces */
FieldOf       ::= "field" ( String | Word ) "of" Operand           /* one field of a record; a missing one is empty text (a warning where it can be seen) */
Edge          ::= "the" ( "first" | "last" ) "of" Operand          /* the first or last item of a list; empty text with a warning when it is empty */
Operand       ::= Primary                                          /* an element is `it` or a GlobalId as text; a text is any primary: a name, a string, a call */
CallExpr      ::= Word "(" ( Full ( "," Full )* )? ")"               /* a function; the "(" touches the name */
ObjectValue   ::= ObjectWord ( String | Number | "(" Expr ")" ) | "node" "key" ( String | "(" Expr ")" ) | "the" "model"   /* an object you can name and ask (section 4.2): element "GlobalId", storey "Level 2", set "Fire doors", system "Heating", view "Entrance", file "arch.ifc", issue 12, node "Clinic.rvt/Level 1", node key "367888", the model */
ObjectWord    ::= "element" | "storey" | "set" | "system" | "view" | "issue" | "file" | "node"
NodeList      ::= "the" "nodes" ( "where" Cond )?                    /* every node of the source trees, as a list (a source tree is loaded from its .tree.json); in a check line the where reads kind, name, id, key and path as names */
CheckData     ::= "the" "results" "of" "check" Operand | "the" "checks" | "failures" "of" "check" Operand   /* what the check blocks that have ended found (section 3.5.2): a list of records per rule, a list of records one per rule, the elements that failed or have a warning */
Count         ::= "the" "count" "of" ( ElementsArg | CollectionPlural | Word )   /* the elements that match, in the model at compile time; or the number of rows of a collection */
CollectionPlural ::= QName                                          /* sets, storeys, issues, clashes, changes, activities, systems: the rows the loop over it would visit, before where and the cap. With "where" or a relation after it, the word is the set of elements (clashes, changes) again */

(* Text. Pieces are joined with &. A bare word is a name (a variable, index, or it) and must be one at compile time. *)
Str           ::= StrPart ( "&" StrPart )*
StrPart       ::= String | Word | Expr
```

A `Word` in an expression is looked up as a name when the script is compiled. Names are case-insensitive. An unknown name is
an error, and so is `it` outside `repeat for each`. A name holds a number, text, a yes/no, a list or a record.

### 4.1 Full expressions and conditions

`put`, `return`, the arguments of calls and the conditions of `if`, `repeat while` and `repeat until` read a **full
expression**; the places that want a number (`over`, `for`, `by`, `wait`, ...) read `Expr` only (which may hold a function call
and `the count of`).

```ebnf
Full          ::= Cond
Cond          ::= CAnd ( "or" CAnd )*                              /* lowest precedence */
CAnd          ::= CNot ( "and" CNot )*
CNot          ::= "not" CNot | Cmp
Cmp           ::= Cat ( CmpOp Cat | TextOp Cat | HasField | IsOp | MatchOp )?   /* at most one comparison: join two with and */
Conv          ::= Expr ( "in" UnitWord )*                         /* "x in mm": the SI number x as a number of that unit; only when a unit word follows the "in"; tighter than "&" */
IsOp          ::= "is" "not"? ( "empty" | "unknown" | "a" "number" | "one" "of" Cat ( "," Cat )* | Cat )   /* "is" Cat is "="; "is not" Cat is "<>"; "unknown": a property the viewer cannot know */
MatchOp       ::= "matches" "exactly"? Cat                         /* the whole text against a pattern (below); not inside a where, which has the query language's like */
HasField      ::= "has" "field" ListKey                           /* a yes/no: does the record have that key */
TextOp        ::= "contains" | "begins" "with" | "ends" "with" | "is" "in" | "is" "not" "in"   /* without regard to case; "a is in b": b contains a */
CmpOp         ::= "=" | "==" | "<>" | "!=" | "<" | ">" | "<=" | ">=" | "≠" | "≤" | "≥"
Cat           ::= Conv ( ( "&" | "&&" ) Conv )*                    /* text: each side as text, joined; && puts one space between */
(* In a full expression (and only there) the primary also reads FPrimary; where a number is wanted a string, a yes/no word,
   there are and a parenthesised condition are errors. *)
FPrimary      ::= String | BoolWord | There | "(" Cond ")"
There         ::= "there" ( "is" | "are" ) "no"? ElementsArg      /* true when the count is more than 0 (with "no": 0) */
ElementsArg   ::= Elements | "(" Elements ")"                      /* the short forms need no "where": the count of class IfcDoor; parentheses when more follows a "where" */
```

- `is` and `is not` followed by a value are `=` and `<>`. `is empty` is true for `""` and for an empty list or record whatever the type
  of the value otherwise (no type error); `is a number` is true for a number or text that reads as one; `is one of a, b, c` is true when
  the value `=` one of them (one list on the right stands for its items). `is in` and `is not in` stay the text tests above.
- `matches "<pattern>"` tests the whole text (a number counts as its text) against a simple pattern, ignoring case; `matches exactly` takes case
  into account. In the pattern `#` is one digit, `@` one letter, `?` one character, `*` any run of characters (also none), `[A-C]` and `[XYZ]` one
  character of a set (a range, or the characters listed, a `-` first or last is itself) and `\#`, `\*`, `\?`, `\[`, `\\` the character itself.
  No regular expression is built from the text: the matcher is a loop over the text and the pattern, at most (text length x pattern length) steps,
  and a pattern is at most 200 characters. A pattern that is not valid (a `[` never closed, `[]`, a backwards range `[C-A]`, a lone `\` at
  the end) is `pattern.bad`: while the script is checked when the pattern is written as text in the script, at run time when it comes from a name or an
  expression. `matches` reads in conditions everywhere (`if`, `repeat while`, `put`), not in a `where` (use `like` there).
- Units: in a full expression a number may carry a unit, glued (`2m`, `900mm`, `12m2`, `30kg`) or after a space (`2.1 m`, `900 mm`, `12 m2`, `12 m²`,
  `0.5 m3`, `30 kg`, `2 metres`, `2 meters`, `30 kilograms`), and is then the number in SI: metres, square metres, cubic metres, kilograms (900 mm is 0.9),
  which is also the unit of the property values. A unit follows a number written in the script; for a sum write each part with its unit
  (`2 m + 50 cm`). Kinds are length (`m`, `cm`, `mm`), area (`m2`), volume (`m3`) and mass (`kg`). `x in mm` (also `cm`, `m`, `m2`, `m3`, `kg`) turns the
  SI number `x` (of any expression) into a number of that unit: `2.1 m in mm` is 2100, `0.9 in cm` is 90; it binds tighter than a comparison
  and looser than `&`. Where the kinds of both sides are written in the script (`2 m > 3 m2`, `1 m + 1 kg`, `2 m in kg`) the check refuses them with
  `unit.kind-mismatch`; where a side comes from a name, a property or a calculation (`*` and `/` too) the kind is not known and no check is made.
  Time (`2s`, `2 seconds`, `1min`) is not changed, and a glued or spaced unit anywhere but a full expression (`wait 2kg`) is `unit.not-here` (and `wait 2 kg` is a syntax error);
  `2m` after `within` and the like stays a distance.
- Fire ratings: when both sides of `<`, `<=`, `>`, `>=`, `=`, `<>`, `is`, `is not` (and `is one of`) are text or numbers that read as fire ratings, they compare by
  minutes. A rating is: a class of one to four of the letters R E I W S M C F and a number of minutes, with or without a space or a hyphen (`EI 60`, `REI90`,
  `E 30`, `F60`, `F 60`, also with `min` after it; a performance digit after the class written apart, `EI2 30`; and an EN 13501-2 suffix after the minutes, C, C0 to C5, S, Sa, Sm, S200, M and a direction such as `(i->o)`, which is read and ignored when ratings compare), a number and a duration word (`60 min`, `90 minutes`, `1 h`, `1 hr`, `2 HR`, `1.5 hours`, hours are 60
  minutes), or a plain number (`60`, a number or text). A plain number is a rating only next to a rating with letters or a duration word: `60` against
  `60`, or `"60"` against `"9"`, stays a number compare (text of numbers compares as before). For `>` and `>=` the left side must also have every
  letter of the right side's class (`REI 60 >= EI 60` is true, `E 60 >= EI 60` is false); for `<` and `<=` the right side must have every letter of the left
  side's class; a duration without letters has no class, so `1 h >= EI 60` is false while `EI 60 >= 1 h` is true. `=` needs the same minutes and the same letters
  (`EI 60 = REI 60` is false, `EI 60 = 60` is true). Write a rating as text in quotes: `property "Pset_WallCommon.FireRating" of it >= "EI 60"`. A value
  that does not read as a rating compares as before. `the minutes of <value>` is the number of minutes of a rating, a plain number included, and empty text when
  the value is none.
- Comparison: two numbers compare as numbers. Two texts compare ignoring case (`<` and `>` use natural order, so "Level 2"
  comes before "Level 10"). A number and a text that reads as a number compare as numbers; anything else is an error. Yes/no
  values compare with `=` and `<>` only.
- `and` and `or` stop at the first answer, so `n > 0 and 10 / n > 1` is safe. `and` binds tighter than `or`; `not` tighter than
  `and`. A condition must be a yes/no; a number or text there is an error.
- Element facts and properties (`the name of it`, `property "..." of it`) read the model through the compiler's `elementField` option
  (in the viewer: the query engine's columns); with no model loaded they are errors, a missing value is empty text. `contains`
  and the other text tests compare as text, so a number is read as its digits. `&&` joins like `&` with one space between.
- **Values.** A name holds a number, text, a yes/no, a **list** or a **record**. A list is an ordered row of values (`[1, "two", it]`); a
  record is a set of named values (`{status: "Closed", priority: "High"}`). Both nest, up to 16 levels. They are values, not references:
  `put L into M`, then a change of `L`, leaves `M` as it was (every change builds a new value). Limits: 10 000 items in a list, 16
  levels of nesting, 1 000 keys in a record; going over gives an error that names the line (`list.too-long`, `list.too-deep`,
  `list.too-many-keys`).
- **Reading.** `item 2 of L` counts from 1, `item -1 of L` from the end, `items 2 to 4 of L` is a list, `the first of L` and
  `the last of L` are the ends, `the number of items in L` the length. `the status of R` and `field "status" of R` read a field (use
  the quoted form for a key with a space or a word that is also a language word); `the keys of R` and `the values of R` are lists. A
  missing item or field is empty text, with a warning where the compiler can see it (`list.item-missing`, `list.field-missing`);
  an index that is not a whole number is an error (`list.index-type`), and so is an index of 0 or past either end of a `put`
  (`list.index-range`).
- **Changing.** `put v into item 3 of L`, `put v into the status of R` (or `into field "k" of R`), `append v to L`, `prepend v to L`,
  `insert v into L at 2`, `delete item 2 of L`, `delete field "k" of R`. A place can reach deeper: `put 5 into item 2 of the ids of R`.
  A change of the wrong kind (an item of a record, a field of a list) is `list.change-type`; `put` into a field that does not
  exist makes it, `delete` of one that does not exist is a warning.
- **Tests.** `L contains v` and `v is in L` compare each item without regard to case (as text does); `R has field "k"`.
- **Functions.** `list(a, b, ...)`, `reverse(L)`, `unique(L)`, `join(L, sep)`, `split(text, sep)`, `sum(L)`, `count(L)`, `min(L)`,
  `max(L)` (over one list), `keys(R)`, `values(R)`, `json(v)` and `fromJson(text)`. `sort L` (or `sort items of L`) sorts without
  regard to case in natural order; `numeric` sorts as numbers; `descending` reverses; `by status` sorts a list of records by one field
  (`list.field-unknown` when a record lacks it, `list.sort-number` when `numeric` meets a value that is not a number).
- **As text.** Where text is wanted (`&`, `log`, a caption) a list is written `[a, b]` and a record `{k: v}`, texts without quotes. Where a number
  is wanted (`1 + L`, `wait L`) a list or record is an error (`list.as-number`). The comma text of earlier scripts still works:
  `item 2 of "a,b,c"`, `sort items of "b,a"`, `repeat for each item v in "a,b"` and the other text pieces read text. A list or record of
  an operator keeps the older text form too, so `the keys of the result` and `value "k" of the result` read as before.
- **Loops.** `repeat for each v in L` runs once per item (`index` counts from 1); `repeat for each k, v in R` once per field, in the
  order the record was written. In a film the loop stops at 500 passes (an error), in a task at 100 000 statements overall.
- Maths functions (a function of the script with the same name wins): `round(x)`, `round(x, digits)` (0 to 10 digits, halves away
  from zero), `trunc`, `floor`, `ceil`, `abs`, `min(a, b, ...)`, `max(a, b, ...)`, `sqrt` (a negative is an error), `number(text)`.
  `mod`, `div` with 0 on the right and `^` that is not a real number are errors, like a division by 0.
- `random(n)` is a whole number from 1 to n and `random()` a number from 0 up to 1, from a seeded generator (mulberry32). The seed
  is a hash of the script text unless `set the random seed to N` sets it, so the same script always compiles to the same film.
- `the count of elements where <query>`, `the number of elements where <query>` and `the number of elements in class IfcDoor` are `the count of`
  with the word `elements` (and `in`) written out; `ElementsArg` accepts `elements` in front of a `where`, `class`, `set` or `in`.
- `the count of` and `there are` ask the model (the compiler's `resolve` option, as `repeat for each element` does); with no
  model loaded they are errors. They cannot count `active`, `completed` or `critical` (known only while a schedule plays).
  A `where` runs to the end of the line, or to `then` or `into`: write `the count of (where class = IfcDoor) > 3` and
  `there are (where ...) and ...` with parentheses when more follows.

A `Word` in an expression is looked up as a name when the script is compiled. Names are case-insensitive. An unknown name is
an error, and so is `it` outside `repeat for each`.

### 4.2 Objects and relations

An object is a value that stands for one thing of the model: an element, a storey, a type, a set, a system, a view, an issue, a file, a node of the source tree or the model.
It is made by `ObjectValue` (above), by `the storey of it`, `the type of it`, `the file of it`, `the systems of it`, or by a relation (`the host of it`, `the fillers of it`, `the parts of it`).
A name that is not in the model is an error when the script is checked, with the names that are (did you mean).

- **Text form.** `log it`, `caption`, `&` and `json()` show an element by its name (its GlobalId when it has none), an issue by its title, the others by their name.
- **Equality.** `=` and `is` between an object and text compare the text, ignoring case, so older scripts keep working. Between two objects they compare which thing it is.
- **Operator parameters.** An element gives its GlobalId, an issue its guid, every other object its name.
- **Facts** (`the <fact> of <object>`): an element has name, class, globalid, material, storey, type, file, height (size up), width (the larger horizontal size), depth (the smaller), volume and `property "X"`; a storey has name, elevation, elements; a type has name, class, property and elements; a set, system, view, file have name and elements; an issue has title, status, number, priority, level and elements. `the height of it in mm` converts as any length does.
- **Relations of an element:** host, fillers, openings (a number), parent, parts, connected, systems. One-valued ones give empty text when there is none; many-valued ones give a list.
- **In an element position** (select, tint, isolate, show, hide, label, section box, fly to, `the count of`): an object or a list of objects. In parentheses a value is told from criteria by its start: `the <fact> of`, an object word followed by a name, or one bare word that is not an elements word. Everything else in parentheses stays criteria.

## 5. Elements

```ebnf
(* Where a statement says elements. *)
Elements      ::= ElemBase Relation* | Relation+                   /* the base narrowed by each relation in turn; no base: everything */
ElemBase      ::= "where" Criteria
                | ( "class" | "classes" ) ClassName ( "," ClassName )*   /* each class with its IFC subtypes that the model has */
                | "set" String
                | "the" "selection"
                | "selection"
                | "everything" ( "except" ElemBase )?
                | "it"
                | "elements" String ( "," String )*
                | "active" | "completed" | "critical"                /* 4D: states of the running schedule */
                | ExtSet
                | "(" Elements ")"
                | ObjectValue                                      /* a value in an element position: element "gid", storey "Level 2", system "Heating", ... (all but set "x", which stays the set above) */
                | "the" FieldWord "of" Operand                      /* a value in an element position: the host of it, the fillers of it, the elements of storey "Level 2" */
                | "(" Word ")"                                     /* one bare name that holds an object or a list of them */
                | "failures" "of" "check" Operand                  /* the elements that failed or have a warning in a check block that has ended (a task, section 3.5.2) */
ExtSet        ::= Word String?                                     /* a set an extension declares (clashing, added, deleted, ...); the pages of the extensions give them */
Relation      ::= Within | ExtRelation
Within        ::= "within" Length "of" ElemBase
                | "near" ElemBase "within" Length                  /* the same, the other way round */
ExtRelation   ::= Word ElemBase                                    /* a relation an extension declares (connected to, inside zone, ...) */
Length        ::= Expr LengthUnit                                  /* the unit is required; a glued unit ("2m") counts */
LengthUnit    ::= "m" | "metre" | "metres" | "meter" | "meters" | "cm" | "mm"
ClassName     ::= Word | String

(* A criteria is the tokens after where, up to the end of the line or the first token that ends it at parenthesis depth 0.
   Four things end it, in this order of checking:
     1. In a tint only: a tint colour (a Colour, a ColourName, or off, none, clear) that is the last token of the line or is
        followed by "fading", unless a value is due (the token before is a comparison sign, "(", ",", or one of like, contains,
        between, and, or, not, in, is). So "tint where class = IfcWall red" has the criteria "class = IfcWall" and the colour
        red, and "tint where name = red" keeps red as a value. A colour in double quotes never ends the criteria.
     2. A StopWord at depth 0 (inside parentheses a stop word is an ordinary word).
     3. A RelationStop word at depth 0, only when no value is due and only with its partner next: within + a number,
        near + the start of an ElemBase, connected + to, upstream | downstream + of, inside + zone, clashing + with.
     4. The end of the line.
   The tokens + * / & are errors inside a criteria. The tokens that are left must parse as a query (section 8). *)
Criteria      ::= CriteriaToken+
CriteriaToken ::= ( Word - StopWord ) | String | Number | "(" | ")" | "," | "-" | CmpOpToken
CmpOpToken    ::= "=" | "==" | "!=" | "<>" | "<" | "<=" | ">" | ">="
StopWord      ::= "over" | "ease" | "margin" | "fading" | "for" | "with" | "about" | "by" | "then" | "into"
RelationStop  ::= "within" | "near" | "connected" | "upstream" | "downstream" | "inside" | "clashing"
```

`class A, B` is the same as `where class IN ('A', 'B')`. `set "Name"` names a stored selection set. `elements "id"` lists
GlobalIds. The keyword `set` in an element position always takes a string.

## 6. Loop names and reserved names

```ebnf
(* Loop names: inside repeat for each, it is the element (GlobalId) or the set name; index counts passes from 1. *)
LoopVar       ::= "it" | "index"

(* Words that may not be used as names: with put, as a handler, function, parameter or loop name (the compiler's exported RESERVED
   set, `compiler.ts`; tests/animscript-grammar-structure.test.ts compares this list with it). The statement words except fade are in it. *)
ReservedName  ::= "fly" | "orbit" | "set" | "mode" | "apply" | "show" | "hide" | "isolate" | "select"
                | "caption" | "label" | "hover" | "wait" | "together" | "repeat" | "put" | "end"
                | "schedule" | "at" | "tint" | "explode" | "collapse" | "focus" | "section" | "run" | "export"
                | "if" | "else" | "on" | "function" | "return" | "param" | "use" | "exit" | "next"
                | "then" | "and" | "or" | "not" | "there" | "it" | "index"
                | "over" | "ease" | "margin" | "fading" | "for" | "with" | "about"
                | "to" | "into" | "times" | "where" | "class" | "everything" | "selection"
                | "true" | "false" | "off" | "yes" | "no"
                | "active" | "completed" | "critical" | "date" | "milestone" | "box" | "storey" | "storeys"
                | "radial" | "by" | "from" | "around" | "walk" | "examine" | "complete" | "add" | "subtract" | "log" | "speed" | "cut"
                | "global" | "ask" | "answer" | "confirm" | "stop"
                | "append" | "prepend" | "insert" | "delete" | "try" | "catch" | "throw"
```

`fade` starts a statement (`fade new elements ...`) but is not reserved as a name, so `put 1.5 into fade` still works. A
handler or function cannot take the name of a statement word, so it cannot be called `fade`, `show` or `if`. The words
`while`, `until`, `down`, `new`, `issues`, `drawings`, `count`, `of`, `is` and `are` mean something only at their place in a
statement or expression, and may still be names. So may `default`, `contains`, `begins` and `ends`: they are not reserved
(`default` only follows a `param` name, and the text tests are read where an operator is due). A name that is one of them still
reads as the operator where an operator is due, so avoid them.

## 7. Blocks in the script

The block rules of section 2 nest. The body of each block is the statements of the lines between its header and its
closing line. A `together` starts all its statements at one moment. A `repeat` runs its body again and again. A `repeat for
each` runs its body once for each element or set. The timing is in section 11.

## 8. Criteria: the query language

The text after `where` is rewritten into query text, then parsed by the query grammar of `web/src/query/parser.ts`. The same
grammar is read by the Sets tab (criteria sets) and the search bar; there the text is the query itself, with no rewrite.

```ebnf
(* The rewrite (buildQuery). A word or a string in a value position becomes a text value. Value positions are: after a
   comparison operator, after LIKE, after CONTAINS, after BETWEEN and its AND, and inside the parentheses of IN.
   A word that is one of the query keywords (AND OR NOT LIKE IN BETWEEN IS NULL TRUE FALSE) becomes that keyword in capitals.
   The word contains, written after a column, stays as it was written and opens a value position; a contains that does not
   follow a column is a column name (or, in a value position, a value).
   A string outside a value position is a quoted column name. A word outside a value position is a column name. *)

(* The query grammar (after the rewrite). Precedence from the lowest: OR, AND, NOT, comparison. *)
Query         ::= QOr
QOr           ::= QAnd ( "OR" QAnd )*
QAnd          ::= QNot ( "AND" QNot )*
QNot          ::= "NOT" QNot | QPrimary
QPrimary      ::= "(" QOr ")"
                | QOperand
                  ( QCmpOp QOperand
                  | "IS" "NOT"? "NULL"
                  | "NOT"? "LIKE" QOperand
                  | "NOT"? "IN" "(" QOperand ( "," QOperand )* ")"
                  | "NOT"? "BETWEEN" QOperand "AND" QOperand
                  | "CONTAINS" QText )?                              /* no tail: the operand is tested for TRUE */
QCmpOp        ::= "=" | "==" | "!=" | "<>" | "<" | "<=" | ">" | ">="
QOperand      ::= QColumn | QText | QNumber | "-" QNumber | "TRUE" | "FALSE" | "NULL"
QColumn       ::= Word | QuotedName                                /* a dotted word, or "double quoted" */
QText         ::= "'" ( "''" | [^'] )* "'"                          /* made by the rewrite from a bare word or a "string" */
QuotedName    ::= '"' ( '""' | [^"] )+ '"'
QNumber       ::= ( Digits ( "." Digits? )? | "." Digits ) Exponent?
Exponent      ::= [eE] [+-]? Digits                                /* the query lexer reads it; the script lexer does not (below) */
```

`col CONTAINS 'x'` is `col LIKE '%x%'`: a text that has the given text in it, ignoring case (`%` and `_` in the text are
wildcards, as in LIKE). It is not a keyword of the query lexer: it is a word that the parser reads in the place of an operator,
so a column called `contains` still works when it is not directly after an operand, and `"contains"` (in double quotes) is always
a column. The text after it must be a quoted text in the query, and a word or a string in a script (the rewrite quotes it); a
number or a column there is the error "CONTAINS needs a text in quotes". `NOT` goes in front of the column, as for any
condition: `not name contains "xd"`; `name not contains "xd"` is an error.

**Two readings of `contains`.** Inside the criteria of a `where`, `contains` is this query operator. Everywhere else in a script
it is the text test of expressions (`TextOp`, section 4.1): `if the name of it contains "xd" then`. The two give the same answer
for text. Both can stand in one line: `if there are (where name contains "xd") and the name of it contains "P-" then`.

Examples of criteria accepted by the script:

```xrayanim
-- criteria forms
select where class = IfcPump and storey = "Level 2"
select where name like "P-1%" or not class IN (IfcSlab, IfcWall)
select where name contains "xd" and not class = IfcSlab
select where "Pset_WallCommon.IsExternal"
select where area between 2 and 10
select where material is not null
hide where class = IfcSlab fading over 2 seconds
```

Criteria rules:

- The words of `StopWord` (`over`, `ease`, `margin`, `fading`, `for`, `with`, `about`, `by`, `then`, `into`) end the criteria at
  depth 0. A text value with one of these words must be in double quotes, and then it is accepted: `where name = "over"`. A bare
  `over` as a value is an error. In a `tint`, a trailing colour ends the criteria too (section 5).
- A value with a space must be in double quotes. `where storey = Level 2` is an error (`Level` is a value, then `2` is not
  allowed).
- Single quotes are not accepted in a script. Text is in double quotes.
- Numbers with an exponent (`1e3`) are not accepted by the script lexer, although the query grammar has them: `where area > 1e3`
  fails with "Unexpected `e3` right after the number 1". Write `1000`.
- Column names are not checked when the script is parsed. They are checked when the elements are resolved against the model.
- A column name is resolved like this (the same in the Sets tab and the search bar; the full table is in
  [sets-query.md](sets-query.md#columns)): the core columns and their aliases in any case (`type` and `ifcclass` for `class`,
  `guid` for `globalId`, `elevation`, `minX`...); then a property key exactly, then ignoring case; then the facet shortcuts
  (`trade`, `phase`, `placement`, `orientation`, `classrepair` and the concrete facets stand for `XR_<Facet>.Code`, when the
  model has that property; `material` stays the IFC material); then a bare property name without its set (`firerating` for
  `Pset_WallCommon.FireRating`) when only one set has it. A name that fits nothing reads as NULL.

### 8.1 Summaries

A **summary** is a second language over the same criteria: a text that starts with `count`, `sum`, `avg`, `min` or `max` gives
numbers instead of elements. It is read by `web/src/query/aggregate.ts` (`parseAggregate`) and runs from the **search bar** (and
`window.__xraySearch.summarize`). It is **not available in scripts**: `count`, `sum`, `avg`, `min` and `max` are not statement
words, so such a line is an error there. Inside a script, use `the count of <elements>` (section 4) to count, and the model facts of section 4 to read
a value of one element.

```ebnf
Summary       ::= "?"? Agg ( ( "," | "and" ) Agg )* SummaryTail
SummaryTail   ::= ( SumWhere | SumBy )*                            /* each at most once, in either order: "where" ... "by" ... or "by" ... "where" ... */
Agg           ::= "count"                                          /* no quantity: the number of elements */
                | ( "sum" | "avg" | "min" | "max" ) "of"? Qty
Qty           ::= "(" QtyWords ")" | QtyWords                       /* "sum length", "sum of length", "sum(length)" */
QtyWords      ::= QColumn+                                          /* one or more words or "quoted names", joined by spaces: net side area; stops at where, by, a comma or AND */
SumWhere      ::= "where" Query                                    /* the criteria of this section, up to the first "by" at depth 0 */
SumBy         ::= "by" ( GroupAlias | QColumn )
GroupAlias    ::= "level" | "floor" | "classes" | "ifcclass" | "type"   /* level and floor mean storey; classes, ifcclass and type mean class */
```

- A leading `?` is allowed and ignored (`? sum length`; the character offsets of errors stay the same). `count`, `sum` and the
  others ignore case.
- `where` and `by` may come in either order: `sum length by storey where class = IfcBeam` is `sum length where class = IfcBeam by
  storey`. Each may appear once; a second one is an error. Without `where` the summary covers the elements that are not
  hidden; with it, every matching element, hidden or not. In a `where` the single-quoted text of the query grammar is used (the
  rewrite of a script does not apply).
- `by` makes one subtotal per value of the column and a total. The words `level`, `floor` (storey) and `classes`, `ifcclass`,
  `type` (class) are aliases of `GroupAlias`; any other name is a column or a property by the resolution rules of section 8. An
  element whose column is NULL or empty falls in the group `(none)`.
- A quantity is looked up per element (`length` reads the Length of whatever quantity set the element has). See
  [sets-query.md](sets-query.md#summaries) for the quantity names, estimates and the answer.
- A text such as `sum banana` (nothing in the model is called that, and there is no `where`, `by` or comma) stays a plain text
  search; with `where`, `by` or a comma it is a summary and an unknown quantity is an error.

## 9. Keywords

The keywords the language knows. Each one appears in the grammar above as a quoted term.

| Group | Words |
| --- | --- |
| Statements | `fly`, `orbit`, `set`, `mode`, `apply`, `show`, `hide`, `isolate`, `select`, `caption`, `label`, `hover`, `wait`, `together`, `repeat`, `put`, `append`, `prepend`, `insert`, `delete`, `schedule`, `at`, `tint`, `explode`, `collapse`, `focus`, `section`, `if`, `else`, `on`, `function`, `return`, `fade`, `param`, `use`, `exit`, `next`, `try`, `catch`, `throw`, `check`, `where`, `expect`, `end` |
| 4D words | `date`, `milestone`, `around`, `box`, `storey`, `storeys`, `radial`, `by`, `from`, `planned`, `actual`, `variance`, `active`, `completed`, `critical` |
| Modes | `ghost`, `solid`, `radiograph`, `glow`, `cutaway`, `seethrough` (also `see-through` and `see through`) |
| Options and connectors | `to`, `view`, `preset`, `over`, `ease`, `margin`, `fading`, `for`, `with`, `about`, `into`, `times`, `time`, `in`, `each` |
| Flow | `then`, `while`, `until`, `down`, `and`, `or`, `not`, `the`, `count`, `of`, `there`, `is`, `are`, `no` |
| Playback | `new`, `elements`, `instantly`, `instant`, `issues`, `drawings` |
| Ease | `linear`, `in`, `out`, `inout`, `inoutsine` |
| Units | `s`, `sec`, `secs`, `second`, `seconds`, `degree`, `degrees`, `deg` |
| Elements | `where`, `class`, `classes`, `set`, `sets`, `the`, `selection`, `everything`, `it`, `elements`, `element`, `nothing`, `none` |
| Loop names | `index`, `it` |
| Text, list and maths | `property`, `names`, `globalids`, `classes`, `storeys`, `types`, `number`, `sort`, `item`, `items`, `word`, `words`, `line`, `lines`, `char`, `chars`, `character`, `characters`, `descending`, `ascending`, `numeric`, `numerically`, `first`, `last`, `keys`, `values`, `field`, `has`, `contains`, `begins`, `ends`, `mod`, `div`, `default`, `random`, `seed` |
| Constants | `pi`, `empty`, `space`, `tab`, `comma`, `quote`, `newline` |
| Booleans | `true`, `false`, `on`, `off`, `yes`, `no` |
| Criteria | `and`, `or`, `not`, `like`, `in`, `between`, `is`, `null`, `contains` |
| Summaries (search bar only) | `count`, `sum`, `avg`, `min`, `max`, `of`, `where`, `by`, `level`, `floor`, `classes`, `ifcclass`, `type` |
| Tint | `off`, `none`, `clear` and the colour names of section 3.1 |

The words each extension declares (`ext.grammar.keywords`, written by `tests/animscript-keyword-table.test.ts`):

| Extension | Words |
| --- | --- |
<!-- extension-keywords:begin -->
| Extension clash | `clash`, `clashes`, `clashing`, `penetration`, `clearance`, `check` |
| Extension core | `within`, `near`, `of`, `except` |
| Extension film | `subtitle`, `chapter`, `picture` |
| Extension fourd | `schedule`, `at`, `gantt`, `expand`, `collapse`, `strip`, `active`, `completed`, `critical`, `late`, `ahead`, `not`, `started`, `activity`, `activities`, `plan`, `date`, `inactive`, `desaturate`, `percent`, `temporary`, `works`, `on`, `off`, `see-through`, `see`, `through` |
| Extension issues | `issue`, `issues`, `walk`, `examine`, `complete`, `speed`, `cut`, `field`, `within`, `level`, `same` |
| Extension look | `ghost`, `desaturate`, `highlight`, `legend`, `look`, `ramp`, `reversed`, `colours`, `colors`, `steps`, `categories`, `numbers`, `percent` |
| Extension plant | `plant`, `flow`, `tolerance`, `connected`, `upstream`, `downstream`, `system`, `systems` |
| Extension revision | `revision`, `new`, `changed`, `deleted`, `changes`, `change` |
| Extension scan | `scan`, `deviation`, `tolerance` |
| Extension shots | `camera`, `azimuth`, `elevation`, `distance`, `roll`, `lens`, `fov`, `fit`, `top`, `bottom`, `front`, `back`, `left`, `right`, `iso`, `ne`, `nw`, `se`, `sw`, `mm` |
| Extension zones | `zone`, `route`, `remove`, `zones`, `radius`, `swing`, `inner`, `height`, `width`, `through`, `point`, `inside` |
<!-- extension-keywords:end -->

## 10. Limits

Values from the code. A limit that is exceeded gives an error (or, for a loop count, a message) and the script does not play.

| Limit | Value | Source | Result when exceeded |
| --- | --- | --- | --- |
| Source size | 200 000 characters | `lexer.ts` `MAX_SOURCE_CHARS` | Error: the script is too long. Nothing is parsed. |
| Source lines | 5 000 lines | `lexer.ts` `MAX_SOURCE_LINES` | Error: too many lines. Nothing is parsed. |
| Block nesting | 8 blocks deep | `parser.ts` `MAX_NESTING` | Error on the 9th opening block. |
| Repeat count | a whole number from 0 to 500 | `compiler.ts` `LIMITS.maxIterations` | Error for a fraction, a negative count or more than 500. |
| Loop items | up to 500 elements | `compiler.ts` `maxIterations` | Error: narrow the elements with `where`. Set loops have no separate count; `maxSteps` and `maxCues` still apply. |
| Statements in all | 20 000 | `LIMITS.maxSteps` | Error. Loops count every pass. |
| Cues | 5 000 | `LIMITS.maxCues` | Error: use fewer or smaller loops. |
| Script duration | 3 600 seconds (1 hour) | `LIMITS.maxDuration` | Error when a cue would end after this time. |
| One duration | 0 to 3 600 seconds | `compiler.ts` `secs()` | Error for a negative value or one over the limit. |
| Fly margin | 1 to 6 | `compiler.ts` `flyTo` | Error outside this range. |
| Orbit angle | up to 36 000 degrees in either direction | `compiler.ts` `orbit` | Error (100 turns). |
| Division | the divisor must not be 0; results must be finite | `compiler.ts` `num()` | Error. |
| Passes of `repeat while`, `until`, `with` | 500 each | `LIMITS.maxIterations` | Error that names the loop's line: a `while` that is still going after 500 passes is stopped; a `with` range of more than 500 is refused before it runs. |
| List | 10 000 items | `values.ts` `LIST_LIMITS` | Error `list.too-long`. |
| List nesting | 16 levels | `values.ts` `LIST_LIMITS` | Error `list.too-deep`. |
| Record keys | 1 000 | `values.ts` `LIST_LIMITS` | Error `list.too-many-keys`. |
| Text list | at most 500 values in `the names of ...`; at most 500 pieces in `repeat for each item` | `compiler.ts` `maxIterations` | The list is cut with a warning; the loop is an error. |
| Random | `random(n)`: n a whole number from 1 | `compiler.ts` | Error otherwise. |
| Call depth | 16 calls inside one another | `LIMITS.maxCallDepth` | Error at the 17th (a recursion without end). |
| `try` | not a limit: the statement, loop, call-depth and time limits above and Stop are **not caught** by a `catch` | `compiler.ts` `catchable` | The error ends the script as it would without the `try`. |
| A task | `scripts.task.maxSteps` statements (100 000 unless changed), 64 calls deep, `scripts.task.maxSeconds` | `task.ts` `TASK_LIMITS` | See section 3.5. |
| Loop index | `index` counts from 1 | `compiler.ts` `repeat` | Not a limit. Restored after the loop. |

## 11. Timing

Statements run in order. **Each statement starts when the one before it has ended.** (`schedule` and the `at` statements are the
exceptions: section 3.1.) A `together` block starts all its
statements at its own start time and lasts as long as its longest statement. A `repeat` runs its body again, one pass after
another. The start of the script is time 0.

| Statement | Lasts | Default | Notes |
| --- | --- | --- | --- |
| `fly to <elements>` | `over N` seconds | 2 seconds, ease `inout` | `margin` changes the framing, not the time. |
| `fly to view "name"` | `over N` seconds | 2 seconds, ease `inout` | |
| `orbit N degrees` | `over N` seconds | 3 seconds, ease `inout` | `about` defaults to the whole model. |
| `set path to value` | `over N` seconds | 0 (instant) | Numbers blend with the ease. Other values switch at the end. The default ease is `inout` for numbers over time, else none. |
| `mode`, `apply preset`, `select` | nothing | 0 | Instant. |
| `show`, `hide`, `isolate` | `fading over N` seconds | 0 (instant) | With a time, the elements fade. |
| `caption` | `for N` seconds | 3 seconds | The next statement waits for it. |
| `label` | `for N` seconds | 3 seconds | The next statement waits for it. |
| `hover` | `for N` seconds | 2 seconds | The next statement waits for it. |
| `wait N` | N seconds | 0 | |
| `put` | nothing | 0 | |
| `together` | the longest statement in it | | |
| `repeat` | the body, once per pass | | |
| `repeat for each` | the body, once per element or set | | An empty list lasts 0 seconds and gives a warning. |
| `repeat while`, `until`, `with` | the body, once per pass | | A pass that does not run lasts 0 seconds. |
| `if` | the statements of the branch taken | | 0 seconds when no branch is taken. |
| a handler call | the statements of the handler | | They start where the call stands and follow one another. |
| `show` / `hide` `issues` or `drawings`, `fade new elements` | nothing | 0 | Instant (the `overlays` and `fadeDefault` cues). |
| `schedule "plan"` | nothing (it does not wait) | the plan's film length | The schedule4d cue lasts `over N`; the next statement starts with it. |
| `at date`, `at milestone` | nothing | | Sets the start of the statements after it to that moment of the schedule, even when that is before the end of earlier ones. |
| `tint` | `fading over N` seconds | 0 (instant) | |
| `explode`, `collapse` | `over N` seconds | 2 seconds | Eased `inout`. |
| `section box` | `over N` seconds | 1.5 seconds | Eased `inout`. |
| `focus` | nothing | 0 | Instant. |
| `run` | nothing | 0 | Instant; runs once. |
| `repeat for each issue` | the body, once per issue | | An empty list lasts 0 seconds and gives a warning. |
| `walk to issue` | its distance at 1.4 metres per second, at most 12 seconds | | `at N metres per second` or `over N seconds` give the exact time. Linear. |
| `fly to issue` | `over N` seconds | 2 seconds, ease `inout` | |
| `examine issue` | `for N` seconds | 3 seconds | Also a caption of the same length. |
| `add`, `subtract`, `log`, `speed up`, `cut levels` | nothing | 0 | Instant. `speed up N times` scales the whole timeline. |
| `set status of issue`, `complete issue` | nothing | 0 | Instant; simulated while the script plays. |

Example of timing. `together` runs the fly and the caption from the same moment, and the wait after it starts at 3 seconds:

```xrayanim
fly to class IfcPump over 3 seconds
together
  orbit 90 degrees about class IfcPump over 3 seconds
  caption "The pumps" "Seen from the side" for 3 seconds
end together
wait 1 second
mode solid
```

## 12. Notes and differences

These are facts about the language as it stands, found while writing this page. Where the grammar and the code disagreed, the
choice is stated here:

- **Widened (the code is right, the grammar was short):** `numerically`, the `character` units and the plural `ChunkUnitAny`
  forms, `repeat for each sets in`, `property <Word> of`, any word as a tint colour, the exponent of the query number, `CONTAINS`
  in the query, the summary language (8.1), the label fields `activity`, `percent` and `finish`.
- **Tightened (the code was too loose):** `param` and `use` after `then` on one line are now errors, as section 2.1 says a
  one-line `if` holds only plain statements. `contains` after a column in the criteria of a script now works (it was an error).
- **Corrected in the grammar:** the reserved names are exactly the compiler's `RESERVED` set (`param`, `use`, `exit` and `next`
  are reserved; `default`, `contains`, `begins` and `ends` are not); the stop words of the criteria include `then` and `into`.

- A time unit may be glued to the number in any spelling (`2s`, `2sec`, `2secs`, `2second`, `2seconds`, `2min`, `2minutes`) or written after a space.
- `repeat N time` (the singular) is accepted, and so are `repeat for each elements in ...` and `repeat for each sets in sets`.
- A boolean word (`on`, `off`, `yes`, `no`, `true`, `false`) is a boolean only when it is alone. In a list such as `set a to on, 2` it is a name.
- The compiler accepts the `label` fields `name`, `class`, `storey`, `material`, `globalid`, `type`, `activity`, `percent` and `finish` without a model property (`LABEL_FIELDS`).
- `set` paths and preset names are only checked when the model is loaded. Without a model the compiler gives a warning and accepts them.
- A no-break space (U+00A0, U+2007, U+202F), as pasted from a document, counts as a space; the grammar takes U+2007 and U+202F out of the word range explicitly.
- There is no line continuation, durations are in seconds only, and `5--3` is a comment after the 5 (section 1).
- `sort ... numerically` is accepted like `numeric`; `character` and `characters` are chunk units like `char` and `chars`; `property key of it` reads the key from a variable.
- `tint` takes any word as the colour at parse time; the compiler rejects an unknown one (section 3.1).
- `caption` lasts `for N`; `over`, `ease` or `fading` after a caption is an error that says so.
- A loop over selection sets has the same cap as a loop over elements (500).
- Issues and drawings are hidden while a script plays. `show issues` and `show drawings` (the `overlays` cue) bring them in; `hide` takes them away; the viewer puts them back as they were when playback ends.
- `fade new elements over N seconds` (the `fadeDefault` cue) sets the default fade of elements that appear or disappear after it; `schedule ... fade N seconds` sets the fade-in of that schedule (`fadeIn` of the cue). Without either, the plan's own style decides.
- Where a number is wanted, text is an error ("This is text, not a number"); join text with `&`, which also formats numbers (`"Level " & 2`).
- The label fields `activity`, `percent` and `finish` are for 4D: the HUD fills them from the activity of the element in the running schedule.
- `explode`, `collapse` and `section box` need the viewer's 4D cue runners (`src/anim/fourd/viewerTargets.ts`); a player without them skips the cues.

## 13. Extensions

Extensions add statements, sets, relations and collections. Each has its own page, `animation-script-ext-<ns>.md`, whose rules are compared by a test with the grammar the extension declares. A page with no rules yet is a stub. The rules of the pages read as one grammar with this page.

| Extension | Page | Words |
| --- | --- | --- |
| look | `animation-script-ext-look.md` | `ghost`, `desaturate`, `highlight`, `clear look`, `legend`, `tint ... by` |
| fourd | `animation-script-ext-fourd.md` | `schedule`, `at`, `gantt`, `inactive desaturate`, `temporary works`, `explode`, `collapse`, `focus`, `section` and the states `active`, `completed`, `critical` |
| issues | `animation-script-ext-issues.md` | `walk to issue`, `fly to issue`, `examine`, `complete`, `repeat for each issue` |
| clash | `animation-script-ext-clash.md` | `clashing with`, `repeat for each clash` |
| revision | `animation-script-ext-revision.md` | `added`, `deleted`, `changed`, `repeat for each change` |
| scan | `animation-script-ext-scan.md` | point-cloud sets |
| plant | `animation-script-ext-plant.md` | `connected to`, `upstream of`, `downstream of`, `repeat for each system` |
| zones | `animation-script-ext-zones.md` | `zone`, `route`, `remove zone`, `inside zone` |
| film | `animation-script-ext-film.md` | `subtitle`, `chapter` |
| shots | `animation-script-ext-shots.md` | `camera azimuth ... elevation ...`, `camera top\|iso ne ...` |

The statements of the fourd extension that change the look of a playing film, in the same notation as the rules above (the full rules are on the fourd page):

```text
InactiveStmt  ::= "inactive" ( "desaturate" Number "percent"? | "off" )
TempWorksStmt ::= "temporary" "works" ( "off" | "on" | "see-through" ( Number "percent"? )? )
```
