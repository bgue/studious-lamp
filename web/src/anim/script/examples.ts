// Example scripts for the editor's Examples menu. Each compiles without errors on a model that has what it names (the
// process-plant sample for the pumps, synth5k for the storeys); the tests compile them with a fake model.

import { extensions } from './ext/registry';
import './ext';

export interface ScriptExample {
  id: string;
  title: string;
  /** One line for the menu. */
  about: string;
  text: string;
  /** A saved script the example `use`s: loading the example saves it under this name when there is none yet. */
  library?: { name: string; text: string };
}

export const EXAMPLES: readonly ScriptExample[] = [
  {
    id: 'pumps',
    title: 'A walk around the pumps',
    about: 'Ghost the model, fly to the pumps, circle them, then visit each one.',
    text: `-- A walk around the pumps (try it on the process-plant sample)
mode ghost
caption "The pumps" "Where the water is moved" for 3 seconds
fly to class IfcPump over 3 seconds margin 2.5
select class IfcPump
together
  orbit 120 degrees about class IfcPump over 6 seconds
  caption "Four pumps" "Seen from every side" for 6 seconds
end together
select nothing
repeat for each element in class IfcPump
  together
    fly to it over 2 seconds margin 3
    hover it for 2 seconds
  end together
end repeat
fly to everything over 3 seconds
`,
  },
  {
    id: 'slabs',
    title: 'Peel back the slabs storey by storey',
    about: 'Fade out the slabs from the top level down to look inside (synth5k).',
    text: `-- Peel back the slabs, top level first (try it on the synth5k sample)
put 1.5 into fade
mode solid
fly to everything over 3 seconds
caption "Peel back" "One storey at a time" for 2 seconds
hide where class = IfcSlab and storey = "Level 5" fading over fade seconds
wait 0.5 seconds
hide where class = IfcSlab and storey = "Level 4" fading over fade seconds
wait 0.5 seconds
hide where class = IfcSlab and storey = "Level 3" fading over fade seconds
caption "Inside" "The services show through the open storeys" for 3 seconds
show everything fading over 2 seconds
`,
  },
  {
    id: 'task-close-low',
    title: 'Task: close the low-priority issues',
    about: 'A task: ask first, then change the issues now. One Undo takes it back.',
    text: `script task
-- A task runs one statement after another on the open model and may change stored data.
confirm "Close every issue of Low priority?"
if it = yes then
  run issue.bulkUpdate(where = "priority = 'Low'", fields = "status: Closed")
  log the result
else
  stop task "Nothing was changed."
end if
`,
  },
  {
    id: 'task-storey-stills',
    title: 'Task: a still of every storey',
    about: 'A task: isolate each storey and hand out a picture of it.',
    text: `script task
-- One picture per storey, named after it. Pictures are downloaded: an export needs its own statement.
ask "File name prefix?" default "Storey"
put it into prefix
repeat for each storey in storeys
  isolate where storey = it
  fly to everything over 1 seconds
  export still.take(width = 1280, name = prefix & " " & it)
end repeat
show everything
`,
  },
  {
    id: 'floors',
    title: 'Floor by floor',
    about: 'A handler for each storey, called in a counting loop; a storey without walls is skipped (synth5k).',
    text: `-- Floor by floor: one handler, called for each storey. A storey with no walls is skipped.
-- (try it on the synth5k sample: its storeys are "Level 1" ... "Level 5")
on showFloor name
  if there are (where class = IfcWall and storey = name) then
    show where storey = name fading over 0.5 seconds
    fly to where storey = name over 2 seconds margin 2
    caption name "Walls: " & the count of (where class = IfcWall and storey = name) for 2 seconds
  end if
end showFloor

mode ghost
hide everything
fly to everything over 2 seconds
repeat with i from 1 to 6
  showFloor "Level " & i
end repeat
show everything fading over 1 seconds
`,
  },
  {
    id: 'pumpcount',
    title: 'Count the pumps',
    about: 'Decide by what the model holds: a function for the wording, an if for the story (process-plant).',
    text: `-- Tell the story of the pumps. The script looks at the model when it compiles and picks what to show.
function plural n
  if n = 1 then return n & " pump"
  return n & " pumps"
end plural

put the count of class IfcPump into pumps
if pumps = 0 then
  caption "No pumps" "This model has none" for 3 seconds
else
  mode ghost
  caption "Pumps" "This model has " & plural(pumps) for 3 seconds
  fly to class IfcPump over 3 seconds margin 2.5
  select class IfcPump
  if pumps > 1 then
    orbit 90 degrees about class IfcPump over 4 seconds
  end if
  select nothing
end if
`,
  },
  {
    id: 'film4d',
    title: 'A 4D film: follow the work',
    about: 'Play a 4D plan, follow the active work, explode the storeys when it spreads, clip to one storey (needs a plan named "Demo").',
    text: `-- A 4D film. It needs the 4D plan "Demo" (the demo plan of the 4D tools); change the name and the dates to yours.
schedule "Demo" over 40 seconds
together
  fly to everything over 3 seconds
  caption "Construction sequence" "Follow the work as it is built" for 3 seconds
end together
at date "2027-01-20"
  fly to active over 2 seconds margin 2
  label active with activity, percent for 4 seconds
at date "2027-02-01"
  explode storeys by 1.5 over 2 seconds
at date "2027-02-12"
  collapse over 2 seconds
at date "2027-02-18"
  section box around storey "Level 2" over 1.5 seconds
  focus active
at date "2027-03-01"
  section box off over 1 seconds
  tint critical red fading over 1 seconds
`,
  },
  {
    id: 'firewalls',
    title: 'Label the fire-rated walls',
    about: 'Read a property of each wall, keep the ones whose rating contains a text, label them one by one.',
    text: `-- Label the fire-rated walls. Try it on a model whose walls have Pset_WallCommon.FireRating (for example "EI 60").
mode ghost
put 0 into found
repeat for each element in class IfcWall
  put property "Pset_WallCommon.FireRating" of it into rating
  if rating contains "60" or rating contains "90" then
    put found + 1 into found
    together
      fly to it over 1.5 seconds margin 3
      label it with name, "Pset_WallCommon.FireRating" for 2 seconds
      caption the name of it && "is rated" && rating for 2 seconds
    end together
  end if
  if found = 8 then exit repeat
end repeat
if found = 0 then
  caption "No wall has a 60 or 90 minute rating" for 3 seconds
else
  caption found & " fire-rated walls shown" for 3 seconds
end if
`,
  },
  {
    id: 'inspection-round',
    title: 'Inspection round',
    about: 'Walk the inspections nearest first, examine each, and close (in the simulation only) the ones In progress. Needs issues: import the sample punch list on the process plant.',
    text: `-- Inspection round: an inspector walks to every Inspection issue, nearest first, and looks at it.
-- The ones that are In progress are closed. Only the picture changes (the pins and the counter): no issue is edited.
-- Works in the 3D view, the overhead plan and the split screen (Issues tab > the ... menu > Split screen).
caption "Inspection round" "Nearest first" for 2 seconds
repeat for each issue in issues where "Type = 'Inspection'" in order of nearest
  walk to issue it
  examine issue it for 3 seconds
  if the status of it = "In progress" then
    complete issue it
  end if
end repeat
caption "Round done" "Closed in the simulation" for 3 seconds
`,
  },
  {
    id: 'walk-issues-route',
    title: 'Walk the issues (route by level)',
    about: 'Turn the split screen on, then walk every open issue of the open model level by level (by the stairs between levels), examine each, close the low priority punch items in the simulation, and log it all. Load the sample issues first: Issues tab > the ... menu > Load sample issues.',
    text: `-- Walk the issues (route by level): load the sample issues first (Issues tab > the ... menu > Load sample issues).
-- It turns the split screen on, walks the open issues level by level, nearest first on each level, and passes the stairs between levels.
-- Low priority punch items are closed and inspections started, in the simulation only. Every step is logged in the browser console.
-- A round of about 60 issues plays in one to two minutes; the logs and the summary count real walking at 1.4 m/s plus the examining time.
run issues.split(on = true)
wait 1 seconds
caption "Walk the issues" "Route by level" for 2 seconds
put 0 into seen
put 0 into closedNow
repeat for each issue in issues where "Status <> 'Closed'" in order of route
  walk to issue it
  examine issue it for 3 seconds
  add 1 to seen
  if the type of it = "Punch" and the priority of it = "Low" then
    complete issue it
    add 1 to closedNow
  else if the type of it = "Inspection" then
    set status of issue it to "In progress"
  end if
end repeat
log "visited " & seen & " issues, closed " & closedNow & ", walked " & the walked distance & " m in " & the elapsed time & " s"
caption "Round finished" seen & " issues visited, " & closedNow & " closed (simulated)" for 5 seconds
`,
  },
  {
    id: 'punch-closeout',
    title: 'Punch close-out',
    about: 'Take the high priority punch items one by one, most urgent first: walk, fly to the viewpoint, start the work and close it, with the counter running.',
    text: `-- Punch close-out: the high priority punch items, closed one after another. The statuses are simulated while it plays.
caption "Punch close-out" "High priority first" for 2 seconds
repeat for each issue in issues where "Type = 'Punch' and Priority = 'High'" in order of priority
  walk to issue it at 2 metres per second
  fly to issue it over 1.5 seconds
  caption "#" & the number of it && the title of it for 2 seconds
  set status of issue it to "In progress"
  examine issue it for 1.5 seconds
  complete issue it
end repeat
caption "Close-out finished" for 3 seconds
`,
  },
  {
    id: 'anyfloor',
    title: 'One script, any floor',
    about: 'A parameter picks the floor (change it in the Parameters form); the handlers come from the saved script "Floor helpers".',
    text: `-- One script, any floor. Change the floor in the Parameters form above Run.
-- The handlers live in the saved script "Floor helpers" (this example saves it for you).
use "Floor helpers"
param floor default "Level 1"
param pause default 3
mode ghost
fly to where storey = floor over 3 seconds
showFloor floor
caption floorLabel(floor) for pause seconds
`,
    library: {
      name: 'Floor helpers',
      text: `-- Floor helpers: handlers and functions that other scripts pull in with: use "Floor helpers"
on showFloor name
  show where storey = name fading over 1 seconds
  select where storey = name
end showFloor

function floorLabel name
  return name & " (" & the count of (where storey = name) & " elements)"
end floorLabel
`,
    },
  },
];

/** The built-in examples and the ones the registered extensions bring (`ext.examples`); an id is never taken twice. */
export function allExamples(): ScriptExample[] {
  const out: ScriptExample[] = [...EXAMPLES];
  const ids = new Set(out.map((e) => e.id));
  for (const x of extensions()) {
    for (const e of x.examples ?? []) {
      const id = `${x.ns}-${e.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`;
      if (ids.has(id)) continue;
      ids.add(id);
      out.push({ id, title: e.name, about: `Example of the ${x.title} extension.`, text: e.text });
    }
  }
  return out;
}
