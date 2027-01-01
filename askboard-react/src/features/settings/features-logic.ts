/**
 * Settings > Workspace features (plan 07, 3.19 and 4.14): the switch rules, kept apart from the page so they can be
 * tested.
 *
 * The draft holds one on/off per part (submodule) that the workspace may switch; essential parts (Members & Access,
 * Roles & Permissions, Audit trail, Organization Profile) and parts outside the plan aren't in it. A module is on when
 * any of its parts is on; its switch sets all of its switchable parts, and while it is off its parts' switches are
 * disabled. Save sends only the parts that changed.
 */
import type { Schemas } from '../../shared/api/client';

export type Features = Schemas['FeaturesOut'];
export type FeatureModule = Schemas['FeatureModuleOut'];
export type FeaturePart = Schemas['FeaturePartOut'];

/** Part place ("sqllab.query_history") to on. */
export type Switches = Record<string, boolean>;

export const FEATURES_QUERY = ['workspace', 'features'];

export const ALWAYS_ON = 'Always on - the workspace needs it';
export const NOT_IN_PLAN = 'Not in your plan';

/** A part the workspace may switch (not essential, not taken away by the plan). */
export const isSwitchable = (part: FeaturePart): boolean => part.switch && !part.plan_off && !part.essential;

export function switchesFrom(features: Features): Switches {
  const switches: Switches = {};
  features.modules.forEach((module) =>
    module.submodules.filter(isSwitchable).forEach((part) => {
      switches[part.place] = part.on;
    })
  );
  return switches;
}

/** A part's state in the draft (essential parts are on, plan-off ones off, as the server says). */
export const partOn = (part: FeaturePart, switches: Switches): boolean =>
  isSwitchable(part) ? (switches[part.place] ?? part.on) : part.on;

export function moduleOn(module: FeatureModule, switches: Switches): boolean {
  if (module.whole_module_essential) return true;
  return module.submodules.some((part) => partOn(part, switches));
}

/** The module's switch can move: not always on, not outside the plan, and it has a part to switch. */
export const moduleSwitchable = (module: FeatureModule): boolean =>
  module.switch && !module.essential && !module.plan_off && module.submodules.some(isSwitchable);

/** Switching a module sets every part of it the workspace may switch. */
export function setModule(module: FeatureModule, switches: Switches, on: boolean): Switches {
  const next = { ...switches };
  module.submodules.filter(isSwitchable).forEach((part) => {
    next[part.place] = on;
  });
  return next;
}

export const setPart = (switches: Switches, place: string, on: boolean): Switches => ({ ...switches, [place]: on });

/** What Save sends: `{place: on}` for each part that differs from what was saved. */
export function featureChanges(saved: Switches, draft: Switches): Switches {
  const changes: Switches = {};
  Object.keys(draft).forEach((place) => {
    if (saved[place] !== draft[place]) changes[place] = draft[place];
  });
  return changes;
}

/** A module with one part named like itself (Boards, Ask AI, Team chat) shows no part rows. */
export const showsParts = (module: FeatureModule): boolean =>
  !(module.submodules.length === 1 && module.submodules[0].name === module.name);

/** "Search features": every word typed appears in the module's name or description, or in one of its parts' names. */
export function matchesFeature(module: FeatureModule, query: string): boolean {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (words.length === 0) return true;
  const haystack = [module.name, module.description, ...module.submodules.map((part) => part.name)]
    .join(' ')
    .toLowerCase();
  return words.every((word) => haystack.includes(word));
}

/** A part switched off for the workspace (the "switched off" page says so instead of "your role", 3.25). */
export function partSwitchedOff(features: Features | undefined, place: string): boolean {
  const part = features?.modules.flatMap((module) => module.submodules).find((item) => item.place === place);
  return part !== undefined && !part.on;
}
