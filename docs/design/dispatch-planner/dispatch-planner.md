# Dispatch planner

Status: design. The formats below are complete and checked with an example; no part of X-ray writes or reads them yet.

Turns a pile of issues into dispatches: **"Do these 8 in this zone, in this order. Go."**

X-ray sets up the problem, a separate offline solver finds the plans, and X-ray checks the answer and makes one issue page for each dispatch.

```
configure  ->  problem.json  ->  solver  ->  solution.json  ->  check, choose a plan  ->  one page per dispatch
 (X-ray)                        (separate)                          (X-ray)
```

| File here | What it is |
|---|---|
| `xray-dispatch.linkml.yaml` | The model of both files in LinkML. The source; edit this one |
| `xray-dispatch-problem-1.schema.json` | JSON Schema of the problem, generated from it |
| `xray-dispatch-solution-1.schema.json` | JSON Schema of the solution, generated from it |
| `example-problem.json` | 27 inspections and piping jobs of the process plant, 3 teams, 5 slots |
| `example-solution.json` | Two plans for it, with search frames. From a throwaway search, not optimal |

## 1. Words

- **Job**: one issue, inspection or work order, done in one visit.
- **Team**: a responsibility, such as QA Mechanical or Foreman Piping. Not a person.
- **Slot**: one dispatch to fill: one walk, by one person or crew, in one period. Two people are two slots; one person with two shifts is also two.
- **Plan**: every slot with its jobs in order. A solution can hold several plans to choose from.

## 2. Configurator

One dialog, four short steps. The same settings can be saved as a file and used from the command line.

**1. What, and whose.** The issues in the current filter, then a table that gives each to a team. The first line that matches wins:

| Issues | Team |
|---|---|
| Inspection, by discipline | QA + the discipline |
| Punch and work order, by discipline | Foreman + the discipline |
| Anything else | left out, and listed |

Each line is an ordinary issue filter. Closed, constrained and unplaced issues are left out with the reason.

**2. Zones or people.**

- **Zones**: choose areas of the model (levels, areas, grid bays, or drawn). Each gets as many slots as it needs, and a slot stays in its zone.
- **People**: a number for each team. The solver divides the work.

Both: the start point, the length of the shift, and the most jobs in one dispatch (10).

X-ray turns both choices into slots, so **a solver never needs to know which one was used.**

**3. Times.** The standard minutes for each kind of job, which can be changed here. An issue's own estimate comes first. Walking speed and the access factors, for the site and for each zone, are under **More**.

**4. Goal.** One choice:

| Choice | Sent to the solver as |
|---|---|
| **Most important first** (default) | Tiers: jobs left out, then walking, then evenness |
| **Show me options** | Pareto: the same three goals, up to 5 plans |

**Order in each walk**, also one choice, saved with the settings:

| Choice | `priority_order` | Walking in the example |
|---|---|---|
| **High, then medium, then low** (default) | `bands` | About 25 minutes. As on today's pages |
| **Priority 1 first, then the best route** | `first` | About 22 minutes |
| **Best route** | `free` | About 20 minutes |

This is only the order inside a walk. Which jobs are left out when time is short always follows their priority.

Then **Save problem**. Later, **Open solution** shows the plans side by side, draws the routes on the plan, and has **Make the pages**.

## 3. Walking and work time

Walking is site walking: along the two directions of the building grid (**Manhattan distance**), not a straight line. No roads, no aisles.

```
manhattan(a, b) = |difference along the grid| + |difference across the grid|     (axes turned by grid_angle)
access(a, b)    = access_factor of the site x the larger access_factor of the two places
metres(a, b)    = manhattan x access + level_change_metres x |level index a - level index b|
minutes(a, b)   = metres / walk_speed / 60
```

| Setting | Default | |
|---|---|---|
| `walk_speed` | 1.0 m/s | A site pace |
| `grid_angle` | From the model's grid, else 0 | Without it, a building at an angle would get the wrong distances |
| `access_factor`, site | 1.0 | Raise it for detours everywhere: fences, excavations, one-way routes |
| `access_factor`, zone | 1.0 | Raise it for a zone that is hard to get to: scaffold, ladders, congested. X-ray puts it on each place in the zone |
| `level_change_metres` | 30 | For each level, to the stairs and up |

These are planning assumptions, not measurements. When measured walking distances exist, `travel.method` is `matrix` and the file carries them; -1 means there is no way through. A solver uses whichever the file names and does not make up its own.

Today's pages order stops by straight-line distance. They change to this same calculation when the planner is built, so a page and a plan never disagree.

Standard minutes are today's table: RFI 10, Inspection 15, Punch 20, Defect 20, Clash 15, Work order 45, other 15.

**Times are for the solver.** They show in the planner's comparison, not on the crew's page.

## 4. Rules

A plan that breaks one is refused.

| | Rule |
|---|---|
| H1 | A job is done at most once |
| H2 | The slot has the job's team and all its skills |
| H3 | The job's zone is one of the slot's zones, when the slot lists any |
| H4 | A job with `fixed_slot` is done by that slot or not at all |
| H5 | A slot leaves `start` at `from_minute`, and is finished, back at `end` if it has one, by `to_minute` |
| H6 | A slot has at most `max_jobs` |
| H7 | A job starts at or after `earliest`, finishes by `latest`, and starts after every job in `after` is finished. If one of those is not done, neither is this |
| H8 | With `one_zone_per_slot`: all jobs of a slot are in one zone |
| H9 | In a slot, with `priority_order` = `bands`: no job comes before one of a more urgent priority. With `first`: no job comes before a priority 1 job. With `free`: no rule |
| H10 | Every `mandatory` job is done |

Arriving early means waiting. Jobs without a zone count as one zone of their own.

No job is mandatory unless the planner says so, so a crowded day still gives a plan, with a list of what did not fit.

## 5. Goals

All are minimised. X-ray works them out again when it reads a solution.

| Goal | Value |
|---|---|
| `unserved_value` | Sum of `value` of the jobs not done |
| `late_minutes` | Sum of max(0, finish - `due`) of the jobs done that have a `due` |
| `longest_minutes` | Largest (route finish - `from_minute`) |
| `walk_minutes` | All walking, including the walk to `end` |
| `imbalance_minutes` | In each `balance_group`: most minus least (walking + work), empty slots counting as 0. The largest of these |
| `zone_changes` | Times two jobs in a row are in different zones |
| `slots_used` | Slots with at least one job |
| `value_delay` | Sum of `value` x start minute of the jobs done |

`value` comes from the priority: 1 is 1000, then 100, 10 and 1. So ten lower jobs weigh the same as one from the priority above.

**Tiers** gives one plan: settle tier 1, then improve tier 2 without making tier 1 worse than its `slack` allows, and so on. **Pareto** gives several, none better than another in every goal.

In the example, making the two crews even costs 8 minutes more walking (25 to 33) and cuts the difference in their workload from 89 minutes to almost none. That is a choice for a person, which is why options are offered.

## 6. The solver

A separate program in any language. X-ray does not contain it.

```
xray dispatch export --config monday.json --issues punch.json --out problem.json plant.ifc
xray dispatch solve  problem.json --solver "python solve.py" --out solution.json
xray dispatch check  problem.json solution.json
xray dispatch pages  problem.json solution.json --plan plan-1 --out crew/ plant.ifc
```

`solve` runs `<solver> problem.json solution.json`. The solver:

1. Reads only that file and uses no network.
2. Writes the solution and exits with 0, also when nothing was found (`outcome` = `infeasible`, with a `message`).
3. Writes progress to standard error, stops near `max_seconds`, and gives the best found so far.
4. Copies `problem.id` to `problem_id`.
5. Says why each job left out was left out.

The solver command comes only from the command line, never from a file, so opening somebody's problem cannot run a program. Running the solver by hand and opening its file works just as well.

**What kind of problem it is:** vehicle routing with teams, time windows and optional jobs. Three notes from trying it:

- Teams that share no slot and no `after` can be solved separately, and that makes it much smaller. Goals that span teams (`longest_minutes`) are put together afterwards.
- On a site this size walking is small: 25 minutes against 450 of work. Who gets what matters more than the exact path.
- The number of slots and `max_jobs` often decide what is left out, not time. In the example one job is left out by `max_jobs`.

A good start is OR-Tools for tiers, repeated with a limit on one goal at a time for Pareto. That is a suggestion; the files do not depend on it.

## 7. The animated visualizer

Also separate, and needs only the two files.

- **The day**: a slot is at a known place at every minute. It walks to the stop until `arrive`, waits until `start`, works until `finish`. `path` gives the line to walk; without it, a straight one.
- **The search**: `search` holds moments of the solver's work, with goal values and routes, to show plans improving.
- **Background**: `backdrops` names a picture or 3D file for each level, beside the problem, with its corners in model metres.

## 8. Reading a solution

1. It fits the schema and belongs to this problem (`problem_id`).
2. Every rule holds. A plan that breaks one is shown with the rule and the job, and cannot be used. Other plans still can.
3. Times and goals are worked out again. If the file says something else, ours are used and it says so.
4. The issues are compared with today's. An issue closed since is left off, a moved or changed one is marked, and the planner sees both before making pages.

**The page of a dispatch** is a normal issue page, titled "QA Civil and E&I 1: 8 jobs". Its list, its route line and **Next** follow the plan. It shows no times. The person may do them in any order; it is a suggestion.

This needs one new page option, an order given from outside. Today's pages always work out their own.

**Nothing here is needed to make pages.** Without a solver, the export works as today.

**Privacy:** the files hold issue keys, titles, places, kinds and priorities. No descriptions, comments, assignees or names. Slot labels are roles.

## 9. Build order

1. `export` and `check` on the command line, with the formats here. Then the solver and the visualizer can be started.
2. The order from outside, and `pages`.
3. `solve`, with a small built-in search as the default. It is not optimal, but works before a real solver exists and gives it something to beat.
4. The configurator and the plan comparison in the viewer.

Not in version 1: jobs that need two teams at once, lunch breaks, tools or permits as shared resources, moving a plan during the day. A new plan is made from what is left, and jobs already given out are held with `fixed_slot`.

## 10. Later: calibrate walking from real walks

The walking numbers above are assumptions. A special version of the issue page can measure them, a bit like Strava for a site walk.

**For the person:** Start, Pause and Finish. Afterwards, their own route on the plan with distance and moving time. Never the default page; the office chooses this version, and the person presses Start.

**For the planner:** one line for each leg between two stops: the metres walked, the moving minutes and the GPS accuracy. `xray dispatch calibrate` reads many walks and proposes:

| Setting | From |
|---|---|
| `walk_speed` | Metres walked / moving time |
| `access_factor`, site and zone | Metres walked / Manhattan distance |
| `level_change_metres` | Extra time on legs that change level |
| Distance `matrix` | Legs walked often enough |

It proposes and a person accepts. Standard task times are not taken from it.

**Privacy.** Our rule is that a phone's position never leaves the page. So the page works out the legs itself, and **only those legs are sent, never the track**, and without a name. Sending a full track would be a separate choice by the person. Legs with times can still show how somebody worked, so they are used only in totals over many walks.

**Limits to test on real phones first:** the page has to stay open with the screen on, GPS is poor indoors and under steel, and it does not tell levels apart well. Legs with poor accuracy are dropped; the level comes from the stop, not from GPS.

The formats need no change: calibration only fills in numbers that are already there.

## 11. To decide

**People and zones together.** Should "people" keep each person in one zone when possible? It is available as the goal `zone_changes`, but is not in the default.
