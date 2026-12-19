// The syntax tree of the animation script language. Every node carries the line and columns it came from, so the compiler can
// point at the exact place of a semantic error (an unknown name, a number out of range).

export interface Span {
  line: number;
  col: number;
  end: number;
}

import type { UnitName } from './units';
import type { ObjKind } from './values';

export type Ease = 'linear' | 'in' | 'out' | 'inOut';

/** An expression. Statements that want a number (`over`, `for`, `wait`, ...) read the arithmetic part: numbers, names of
 *  variables, + - * / and parentheses, function calls and `the count of`. `put`, `if`, `repeat while|until`, `return` and the
 *  arguments of calls read all of it: text, `&`, comparisons, `and` `or` `not`, `there are`. It is evaluated when the script compiles. */
export type Num = Span &
  (
    /** `bare`: written where a time stands, with no unit (`for 3`): the compiler warns `value.time-unit-missing`. */
    | { k: 'num'; v: number; bare?: true }
    | { k: 'var'; name: string }
    | { k: 'neg'; a: Num }
    | { k: 'bin'; op: '+' | '-' | '*' | '/' | '^' | 'mod' | 'div'; a: Num; b: Num }
    | { k: 'str'; v: string }
    | { k: 'bool'; v: boolean }
    /** `a & b`: the two as text, joined; `a && b` (space: true) joins them with one space. */
    | { k: 'cat'; a: Num; b: Num; space?: boolean }
    /** `a contains b`, `a is in b`, `a is not in b`, `a begins with b`, `a ends with b`: text tests, without regard to case. */
    | { k: 'textTest'; op: 'contains' | 'in' | 'notin' | 'begins' | 'ends'; a: Num; b: Num }
    /** `the name of it`, `the class of x`, `property "Pset.Prop" of it`: a fact of the element whose GlobalId `of` gives. */
    | { k: 'prop'; field: string; fieldNode?: Num; fieldSpan?: Span; of: Num; /** Written `property "X" of`: the name is a property key, never one of the facts and relations (`the height of it`). */ via?: 'property' }
    /** `element "<GlobalId>"`, `storey "Level 2"`, `set "Fire doors"`, `system "Heating"`, `view "Entrance"`, `issue 12`, `file "a.ifc"`, `the model`: an object of the model, found by name (`of`: the name or number; none for the model). */
    | { k: 'obj'; kind: ObjKind; of?: Num; /** `node key "367888"`: `of` is the key, not the path. */ by?: 'key' }
    /** `the nodes`: every node of the linked source trees, as a list. */
    | { k: 'nodes' }
    /** `the names of <elements>` (also globalids, classes, storeys, types): comma-separated text. */
    | { k: 'elist'; field: 'name' | 'globalid' | 'class' | 'storey' | 'type'; target: Elements }
    /** `item 2 of x`, `char 1 to 3 of x`: a chunk of text (`to`: a range); `item 2 of L`, `item -1 of L`, `items 2 to 4 of L`: the items of a list. */
    | { k: 'chunk'; unit: ChunkUnit; index: Num; to?: Num; of: Num }
    /** `the number of items in x` (also words, lines, chars). */
    | { k: 'number'; unit: ChunkUnit; of: Num }
    /** `sort items of x [descending] [numeric]`: the sorted text; `sort L [descending] [numerically] [by field]`: the sorted list (`by`: the field of a list of records). */
    | { k: 'sort'; unit: 'item' | 'word' | 'line'; of: Num; descending: boolean; numeric: boolean; by?: Num }
    | { k: 'cmp'; op: '=' | '<>' | '<' | '>' | '<=' | '>='; a: Num; b: Num }
    | { k: 'and' | 'or'; a: Num; b: Num }
    | { k: 'not'; a: Num }
    /** `name(arg, arg)`: a call of a `function`. */
    | { k: 'call'; name: string; args: Num[] }
    /** `value "k" of x`: the value of the line `k: v` of x (or the key of a JSON object text, or a field of a record). `keys`: `the keys of x`, `values`: `the values of x` (a record: a list; text: one per line). Films and tasks. */
    | { k: 'kv'; op: 'get' | 'keys' | 'values'; key?: Num; of: Num }
    /** `[a, b, c]`: a list. */
    | { k: 'list'; items: Num[] }
    /** `{name: "Wall", height: 3}`: a record; each key is a word or quoted text. */
    | { k: 'record'; fields: Array<{ key: string; keySpan: Span; value: Num }> }
    /** `field "name" of R` (`key` is a name that holds the field name when written as a word). */
    | { k: 'field'; key: Num; of: Num }
    /** `the first of L`, `the last of L`. */
    | { k: 'edge'; which: 'first' | 'last'; of: Num }
    /** `R has field "k"`. */
    | { k: 'hasField'; of: Num; key: Num }
    /** `the count of <elements>`: how many elements match, in the model as it is when the script compiles. */
    | { k: 'count'; target: Elements }
    /** `the count of clashes` (also changes, activities, systems, issues, sets, storeys): how many rows the collection has. `collection` is `<ns>.<plural>`. */
    | { k: 'countRows'; collection: string }
    /** `a is empty`, `a is a number`, `a is unknown`, `a is one of x, y` (and the `is not` forms): `empty` is true for "" and an empty list (never for an unknown value); `unknown` is true for a property the viewer cannot know; `options` only for `oneOf`. */
    | { k: 'isTest'; test: 'empty' | 'number' | 'unknown' | 'oneOf'; not: boolean; a: Num; options?: Num[] }
    /** `2.1 m`, `900 mm`, `12 m2`, `30 kg`: a number with a unit; it is the SI number (m, m2, m3, kg). `a` is the number as written. */
    | { k: 'qty'; a: Num; unit: UnitName }
    /** `x in mm`: the SI number `a` as a number of that unit. */
    | { k: 'inUnit'; a: Num; unit: UnitName }
    /** `a matches "D-###"`, `a matches exactly "D-###"`: a whole-text test against a simple pattern (`exact`: case counts). */
    | { k: 'matches'; a: Num; pattern: Num; exact: boolean }
    /** `the results of check "rule"` (a list of records), `the checks` (a list of records, one per rule), `failures of check "rule"` (the elements that failed or have a warning): what the check blocks that ran so far found. */
    | { k: 'checkData'; what: 'results' | 'checks' | 'failures'; rule?: Num }
    /** `the minutes of x`: the minutes of a fire rating ("EI 60", "1 h"), or empty when x does not read as one. */
    | { k: 'minutes'; of: Num }
    /** `there are <elements>` / `there are no <elements>`. */
    | { k: 'there'; target: Elements; none: boolean }
  );
export type Expr = Num;
export type ChunkUnit = 'item' | 'word' | 'line' | 'char';

/** What a change statement acts on: a name, then steps into it, from the name outward (`item 2 of the ids of R` is the steps `ids`, `item 2`). */
export type Place = Span & { name: string; nameSpan: Span; steps: PlaceStep[] };
export type PlaceStep = Span & ({ k: 'item'; index: Num } | { k: 'field'; key: Num });

export type StrPart = { k: 'text'; v: string } | { k: 'name'; name: string; span: Span } | { k: 'num'; n: Num };

/** Text: quoted pieces, `it` and variables joined with `&`. */
export interface Str extends Span {
  parts: StrPart[];
}

/** A bare word in a query that may be a variable: where it sits in `query` (the quoted word) and its name. */
/** A column named in a criteria (a word or quoted name in column position) and where it was written, for the span of "no such field". */
export interface QueryCol extends Span {
  name: string;
}

export interface QuerySub {
  at: number;
  len: number;
  name: string;
  /** `the name of it` in value position of a criteria: the fact of the loop row; `name` is its text. */
  fact?: { field: string };
}

/** A distance with its unit: `2 m`, `20mm`. The unit is required (script-extensions.md A.6). */
export type Length = Span & { v: Num; unit: 'm' | 'cm' | 'mm' };

/** Which elements a statement acts on. */
export type Elements = Span &
  (
    /** `subs`: bare words of the query in value position (`storey = name`): a variable of that name gives its value when the script compiles. */
    | { k: 'query'; query: string; subs?: QuerySub[]; cols?: QueryCol[]; /** `class X`: the names take their IFC subtypes when the query is made. */ subtypes?: true }
    | { k: 'set'; name: string }
    | { k: 'selection' }
    | { k: 'everything' }
    | { k: 'it' }
    /** A value that holds elements: `(the fillers of it)`, `(the host of it)`, `(doors)`: an element, a list of them, or any other object (its elements; a list: all of theirs). */
    | { k: 'value'; value: Num }
    | { k: 'gids'; ids: string[] }
    /** 4D: the elements in this state of the running schedule (`active`, `completed`, `critical`). */
    | { k: 'schedule'; set: 'active' | 'completed' | 'critical' }
    /** A set word of an extension (`late`, `new`, `clashes`): resolved by the extension. */
    | { k: 'ext'; ext: string; set: string; node: unknown }
    /** `everything except <elements>`. */
    | { k: 'except'; of: Elements }
    /** A base narrowed by relations, left to right (intersection); no base: everything. `ext` is `core` for `within`. */
    | { k: 'narrow'; base: Elements | null; relations: Array<{ ext: string; rel: string; node: unknown } & Span> }
  );

/** A text of the 4D statements with where it stands (a plan name, a date, a milestone, a storey, a colour). */
export type Text = Span & { v: string };

export type Value =
  | (Span & { k: 'bool'; v: boolean })
  | (Span & { k: 'str'; v: string })
  /** A bare word: a variable when one has this name, else text (`set imaging.style to radiograph`). */
  | (Span & { k: 'word'; text: string })
  | (Span & { k: 'list'; items: Num[] });

/** Every statement spans its first token to its last. */
type Base = Span;

export type Stmt =
  | (Base & { kind: 'flyTo'; target: Elements; over?: Num; ease?: Ease; margin?: Num })
  | (Base & { kind: 'flyView'; name: string; /** Written `fly to shot`: the same move. */ shot?: true; over?: Num; ease?: Ease })
  | (Base & { kind: 'orbit'; degrees: Num; about?: Elements; over?: Num; ease?: Ease })
  | (Base & { kind: 'set'; path: string; pathSpan: Span; value: Value; over?: Num; ease?: Ease })
  | (Base & { kind: 'mode'; mode: string; modeSpan: Span })
  | (Base & { kind: 'preset'; name: string; nameSpan: Span })
  | (Base & { kind: 'visibility'; op: 'show' | 'hide' | 'isolate'; target: Elements; fading?: Num })
  | (Base & { kind: 'select'; target: Elements | null })
  | (Base & { kind: 'caption'; title: Str; text?: Str; for?: Num })
  | (Base & { kind: 'label'; target: Elements; fields: string[]; for?: Num })
  | (Base & { kind: 'hover'; target: Elements; for?: Num })
  | (Base & { kind: 'wait'; seconds: Num })
  | (Base & { kind: 'together'; body: Stmt[] })
  | (Base & { kind: 'repeat'; times: Num; body: Stmt[] })
  | (Base & { kind: 'forEach'; each: 'element' | 'set'; target?: Elements; body: Stmt[] })
  | (Base & { kind: 'put'; value: Num; name: string; nameSpan: Span })
  /** `put <value> into value "k" of <name>`: sets (or adds) the line `k: v` of the text in the name. */
  | (Base & { kind: 'putKey'; value: Num; key: Num; name: string; nameSpan: Span })
  /** Changes of a list or record in a name: `put v into item 3 of L`, `put v into the status of R`, `append v to L`, `prepend v to L`, `insert v into L at 2`, `delete item 2 of L`, `delete field "k" of R`. */
  | (Base & { kind: 'change'; op: 'put' | 'append' | 'prepend' | 'insert' | 'delete'; value?: Num; at?: Num; target: Place })
  /** `repeat for each v in L` / `repeat for each k, v in R`: the items of a list (or the fields of a record) one at a time; `index` counts from 1. */
  | (Base & { kind: 'forEachVal'; key?: { name: string; span: Span }; name: string; nameSpan: Span; list: Num; body: Stmt[] })
  /** `global a, b` inside a handler or function: these names are the script-level variables. */
  | (Base & { kind: 'global'; names: Array<{ name: string; span: Span }> })
  // ---- tasks (script task): run against the live viewer, statement by statement
  /** `ask "Question" [default "x"]`: the answer is in `it`. */
  | (Base & { kind: 'ask'; question: Str; default?: Str })
  /** `answer "Text" [with "A", "B"]`: the button chosen is in `it`. */
  | (Base & { kind: 'answer'; text: Str; buttons: Str[] })
  /** `confirm "Text"`: yes or no in `it`. */
  | (Base & { kind: 'confirm'; text: Str })
  /** `stop task ["message"]`. */
  | (Base & { kind: 'stopTask'; message?: Str })
  /** `stop on error` / `on error continue`. */
  | (Base & { kind: 'onError'; stop: boolean })
  // ---- decisions, loops and your own commands
  /** `if c then` ... `else if c then` ... `else` ... `end if`, or the one-line `if c then <statement>`. */
  | (Base & { kind: 'if'; branches: Array<{ cond: Num; body: Stmt[] } & Span>; otherwise?: Stmt[] })
  /** `repeat while c` / `repeat until c` (until: true). */
  | (Base & { kind: 'while'; until: boolean; cond: Num; body: Stmt[] })
  /** `repeat with i from a to|down to b [by s]`. */
  | (Base & { kind: 'repeatWith'; name: string; nameSpan: Span; from: Num; to: Num; down: boolean; by?: Num; body: Stmt[] })
  /** `on name params` ... `end name` (a handler) or `function name params` ... `end name`. */
  | (Base & { kind: 'def'; form: 'on' | 'function'; name: string; nameSpan: Span; params: Array<{ name: string; span: Span }>; body: Stmt[] })
  /** A call of a handler as a statement: `name arg, arg`. */
  | (Base & { kind: 'call'; name: string; nameSpan: Span; args: Num[] })
  | (Base & { kind: 'return'; value?: Num })
  /** `repeat for each item|word|line|char v in x`: the pieces of a text, one at a time in the name `v`. */
  | (Base & { kind: 'forEachChunk'; unit: ChunkUnit; name: string; nameSpan: Span; list: Num; body: Stmt[] })
  /** `exit repeat` / `next repeat` / `exit <handler>`. */
  | (Base & { kind: 'exitRepeat' })
  | (Base & { kind: 'nextRepeat' })
  | (Base & { kind: 'exitHandler'; name: string })
  /** `set the random seed to N`. */
  | (Base & { kind: 'seed'; value: Num })
  // ---- reusable scripts
  /** `param name default <value>`: a value the person can change from outside (the Script tab, the command line, a packed page). */
  | (Base & { kind: 'param'; name: string; nameSpan: Span; default: { k: 'str'; v: string } | { k: 'num'; v: number } | { k: 'bool'; v: boolean } })
  /** `use "Name"`: the handlers and functions of another saved script. */
  | (Base & { kind: 'use'; library: Text })
  // ---- playback
  /** `show|hide issues`, `show|hide drawings`. */
  | (Base & { kind: 'overlays'; issues?: boolean; drawings?: boolean })
  /** `fade new elements over N seconds` / `instantly` (no seconds). */
  | (Base & { kind: 'fadeDefault'; seconds?: Num })
  // ---- 4D
  /** `schedule "plan" [view V] [from "date"] [to "date"] [over N]`: plays the plan; the statements after it start together with it. */
  | (Base & { kind: 'schedule'; plan: Text; view?: 'planned' | 'actual' | 'variance'; from?: Text; to?: Text; over?: Num; fade?: Num })
  /** `at date "YYYY-MM-DD"` / `at milestone "name"`: the statements after it start at that moment of the running schedule. */
  | (Base & { kind: 'at'; what: 'date' | 'milestone'; value: Text })
  /** `tint <elements> <colour> [fading over N]`; colour null = `off`. */
  | (Base & { kind: 'tint'; target: Elements; colour: Text | null; fading?: Num; by?: TintBy })
  | (Base & { kind: 'explode'; mode: 'storeys' | 'radial'; by?: Num; over?: Num })
  | (Base & { kind: 'collapse'; over?: Num })
  | (Base & { kind: 'focus'; target: Elements | null })
  /** `section box around <elements>|storey "name" [over N]`, or `section box off [over N]` (around null). */
  | (Base & { kind: 'section'; around: Elements | { storey: Text } | null; over?: Num })
  // ---- issue rounds
  /** `repeat for each issue [in issues] [where "<filter>"] [in order of nearest|priority|number]`: `it` is the issue. */
  | (Base & { kind: 'forEachIssue'; where?: Str; criteria?: Elements; order?: 'nearest' | 'priority' | 'number' | 'route'; body: Stmt[] })
  /** `walk to issue it [at N metres per second | over N seconds]`. `issue` is `it`, a pin number or a guid. */
  | (Base & { kind: 'issueWalk'; issue: Num; speed?: Num; over?: Num })
  /** `fly to issue it [over N seconds]`. */
  | (Base & { kind: 'issueFly'; issue: Num; over?: Num })
  /** `examine issue it [for N seconds]`. */
  | (Base & { kind: 'issueExamine'; issue: Num; for?: Num })
  /** `set status of issue it to "Closed"`; `complete issue it` is the same with "Closed" (complete: true). Simulated during playback only. */
  | (Base & { kind: 'issueStatus'; issue: Num; status?: Str; complete?: boolean })
  /** `add N to name` (sign 1) / `subtract N from name` (sign -1): change a number you `put`. */
  | (Base & { kind: 'add'; value: Num; name: string; nameSpan: Span; sign: 1 | -1 })
  /** `log "text"`: a line in the console while the script plays. */
  | (Base & { kind: 'log'; text: Str })
  /** `speed up N times`: the whole film plays N times faster; the simulated walking time stays real. */
  | (Base & { kind: 'speed'; factor: Num })
  /** `cut levels on|off|auto`: also cut the 3D view with the section box at the level being walked (auto: buildings only). */
  | (Base & { kind: 'cutLevels'; mode: string })
  // ---- operators
  /** `run <operator id> [( name = value, ... )]`: runs a read or view operator of the registry (src/ops) at this moment. Instant.
   *  `export <operator id>(...)` is the same statement with `export` set: it runs an export operator, which hands out a file and changes nothing stored. */
  | (Base & { kind: 'run'; op: string; opSpan: Span; args: Array<{ name: string; nameSpan: Span; value: Num }>; export?: true; /** Tasks: `into <name>` keeps the result in a name. */ into?: { name: string; span: Span } })
  // ---- script extensions (docs/design/script-extensions.md A.9)
  /** A statement of an extension: `node` is what its `parse` returned. */
  | (Base & { kind: 'ext'; ext: string; stmt: string; node: unknown })
  /** `repeat for each <item> [name] in <source> [where ...] [in order of ...]`: the generic loop over a collection. */
  | (Base & { kind: 'forEachIn'; item: string; collection: string; name?: string; nameSpan?: Span; source?: Elements; where?: Elements | Str; order?: { by: string; desc?: boolean; span?: Span }; body: Stmt[] })
  /** `use <extension> [options]`: top level only. */
  | (Base & { kind: 'useExt'; ext: string; extSpan: Span; options: Array<{ name: string; nameSpan: Span; value: unknown }> })
  /** `ghost`, `desaturate`, `highlight`, `clear look`: parsed by the kernel, compiled by the look extension. */
  | (Base & { kind: 'look'; op: 'ghost' | 'desaturate' | 'highlight' | 'clear'; target: Elements | null; amount?: Num; off?: boolean; colour?: Text; fading?: Num; for?: Num })
  /** `legend ["Title"] [with <colour> "label", ...] [for N]` / `legend off`. */
  | (Base & { kind: 'legend'; off?: boolean; title?: Str; entries?: Array<{ colour: Text; label: Str }>; for?: Num })
  /** `try` ... `catch [name]` ... `end try`: the catch part runs when the try part has a run-time error. */
  | (Base & { kind: 'try'; body: Stmt[]; catchName?: { name: string; span: Span }; handler: Stmt[] })
  /** `throw "text"` raises an error (code `script.thrown`); `throw` alone inside a `catch` raises the caught error again. */
  | (Base & { kind: 'throw'; text?: Num })
  /** `check "rule" for each door in class IfcDoor [as warning]` ... `end check`: the body holds `where` and `expect` lines and ordinary statements; task mode only. */
  | (Base & { kind: 'check'; rule: string; ruleSpan: Span; word: string; wordSpan: Span; target: Elements; severity: 'error' | 'warning'; body: Stmt[]; /** `for each n in the nodes [where ...]`: the check runs over the nodes of the source trees (`target` is then unused). */ nodes?: { where?: Num } })
  /** `where <condition>` inside a check: an element that fails it is not applicable. `text` is the condition as written. */
  | (Base & { kind: 'where'; cond: Num; text: string })
  /** `expect <condition> [else "reason"]` inside a check: the first that fails gives the result; the reason is the `else` text, else `text`. */
  | (Base & { kind: 'expect'; cond: Num; text: string; reason?: Str })
  /** A line that did not parse (its error is already reported). Compiled as nothing; names it would have defined are poisoned. */
  | (Base & { kind: 'error'; defines?: string[] });

/** `tint <elements> by <field> ...`: parsed by the kernel, compiled by the look extension. `colour` is null then. */
export interface TintBy {
  field: string;
  fieldSpan: Span;
  ramp?: Text;
  /** From the word `ramp` to the end of `ramp <name> [reversed]`: what a fix removes. */
  rampSpan?: Span;
  reversed?: boolean;
  colours?: Text[];
  from?: Num;
  to?: Num;
  steps?: Num;
  as?: 'categories' | 'numbers';
}

export type StmtKind = Stmt['kind'];

/** An extension the script turns on, by a `use` line or by its first word. */
export interface ExtUse {
  ns: string;
  /** The options of its `use` line (none: only used). */
  options: Array<{ name: string; value: unknown }>;
  /** Where it was first named or used, for messages. */
  at: Span;
  explicit: boolean;
}

export interface Program {
  body: Stmt[];
  /** The first line was `script task`: the script runs against the live viewer (src/anim/script/task.ts), not as a film. */
  task?: true;
  /** Extensions the script uses (parser output, by namespace). */
  exts?: Record<string, ExtUse>;
}
