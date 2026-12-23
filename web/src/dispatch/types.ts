// The two files of the dispatch planner (docs/design/dispatch-planner): the problem (xray-dispatch-problem/1) and the solution
// (xray-dispatch-solution/1), with the names of the files. The JSON Schemas next to this file are the generated ones without their texts.
// Times are minutes from horizon_start, coordinates metres in the IFC project frame.

export const PROBLEM_FORMAT = 'xray-dispatch-problem/1';
export const SOLUTION_FORMAT = 'xray-dispatch-solution/1';

export type Goal = 'unserved_value' | 'late_minutes' | 'longest_minutes' | 'walk_minutes' | 'imbalance_minutes' | 'zone_changes' | 'slots_used' | 'value_delay';
export const GOALS: readonly Goal[] = ['unserved_value', 'late_minutes', 'longest_minutes', 'walk_minutes', 'imbalance_minutes', 'zone_changes', 'slots_used', 'value_delay'];
export type PriorityOrder = 'first' | 'bands' | 'free';
export type ExcludedReason = 'no_position' | 'closed' | 'constrained' | 'reported_done' | 'given_out' | 'no_team' | 'no_zone' | 'other';
export type UnassignedReason = 'no_time' | 'no_slot' | 'window' | 'max_jobs' | 'after' | 'other';

export interface Level { id: string; label: string; index: number; elevation?: number }
export interface Zone { id: string; label: string; level?: string; outline?: Array<{ x: number; y: number }>; access_factor?: number }
export interface Team { id: string; label: string }
export interface Location { id: string; x: number; y: number; z: number; level: string; access_factor?: number }
export interface Job {
  id: string; number?: number; title?: string; kind: string; discipline?: string; team: string; location: string; zone?: string;
  work_minutes: number; work_basis: 'issue' | 'standard'; priority: number; value: number;
  mandatory?: boolean; earliest?: number; latest?: number; due?: number; skills?: string[]; after?: string[]; fixed_slot?: string;
}
export interface Slot {
  id: string; label: string; teams: string[]; skills?: string[]; zones?: string[]; start: string; end?: string; from_minute: number; to_minute: number;
  max_jobs?: number; walk_speed?: number; balance_group?: string;
}
export interface Travel {
  method: 'formula' | 'matrix'; walk_speed: number; grid_angle?: number; access_factor?: number; level_change_metres?: number;
  matrix?: Array<{ from_location: string; metres: number[] }>;
}
export interface GoalTerm { goal: Goal; tier?: number; weight?: number; slack?: number }
export interface Goals { approach: 'tiers' | 'pareto'; terms: GoalTerm[]; max_plans?: number; max_seconds?: number; seed?: number }
export interface Problem {
  format: typeof PROBLEM_FORMAT; id: string; title?: string; made: string; horizon_start: string; mode: 'zones' | 'assignees';
  model: { name: string; sha256?: string }; levels: Level[]; zones?: Zone[]; teams: Team[]; locations: Location[]; jobs: Job[]; slots: Slot[];
  travel: Travel; rules: { priority_order: PriorityOrder; one_zone_per_slot: boolean }; goals: Goals;
  excluded?: Array<{ issue: string; number?: number; reason: ExcludedReason }>; backdrops?: unknown[];
}

export interface Stop { job: string; arrive: number; start: number; finish: number; path?: Array<{ x: number; y: number; z: number }> }
export interface Route { slot: string; stops: Stop[]; finish: number }
export type GoalValues = Record<Goal, number>;
export interface Plan {
  id: string; label?: string; proven_optimal?: boolean; goals: Array<{ goal: Goal; value: number }>; routes: Route[];
  unassigned?: Array<{ job: string; reason: UnassignedReason; note?: string }>;
}
export interface Solution {
  format: typeof SOLUTION_FORMAT; problem_id: string; outcome: 'solved' | 'infeasible' | 'failed'; message?: string; made: string;
  solver: { name: string; version?: string; seed?: number; seconds?: number }; plans?: Plan[]; recommended?: string;
  search?: Array<{ seconds: number; goals: Array<{ goal: Goal; value: number }>; routes?: Array<{ slot: string; jobs: string[] }> }>;
}
