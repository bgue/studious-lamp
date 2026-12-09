// The settings registry: every user-facing setting once, under one canonical path. Tables are in defs/.

import { createFieldRegistry } from '../registry/field';
import { CLASSIFY_DEFS } from './defs/classify';
import { FILM_DEFS } from './defs/film';
import { FOURD_DEFS } from './defs/fourd';
import { ISSUES_DEFS } from './defs/issues';
import { MODEL_DEFS } from './defs/model';
import { TOOL_DEFS } from './defs/tools';
import { UI_DEFS } from './defs/ui';
import { VIEW_DEFS } from './defs/view';
import type { SettingDef } from './types';

export const settingsRegistry = createFieldRegistry<SettingDef>('setting');
settingsRegistry.define(...VIEW_DEFS, ...MODEL_DEFS, ...CLASSIFY_DEFS, ...FOURD_DEFS, ...ISSUES_DEFS, ...FILM_DEFS, ...TOOL_DEFS, ...UI_DEFS);
