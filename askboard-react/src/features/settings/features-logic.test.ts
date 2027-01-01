import { describe, expect, it } from 'vitest';
import {
  featureChanges,
  FeatureModule,
  FeaturePart,
  Features,
  matchesFeature,
  moduleOn,
  moduleSwitchable,
  partOn,
  setModule,
  setPart,
  showsParts,
  switchesFrom
} from './features-logic';

const part = (place: string, name: string, extra: Partial<FeaturePart> = {}): FeaturePart => ({
  place,
  key: place.split('.')[1],
  name,
  description: '',
  essential: false,
  switch: true,
  plan_off: false,
  on: true,
  ...extra
});

const module = (
  place: string,
  name: string,
  parts: FeaturePart[],
  extra: Partial<FeatureModule> = {}
): FeatureModule => ({
  place,
  key: place,
  name,
  description: `${name} things`,
  icon: 'box',
  essential: false,
  whole_module_essential: false,
  switch: true,
  plan_off: false,
  on: parts.some((p) => p.on),
  submodules: parts,
  ...extra
});

const DASHBOARDS = module('dashboards', 'Boards', [part('dashboards.dashboards', 'Boards')]);
const SQLLAB = module('sqllab', 'SQL editor', [
  part('sqllab.sqllab', 'SQL editor'),
  part('sqllab.saved_queries', 'Query library'),
  part('sqllab.query_history', 'Run history', { on: false })
]);
const ROLES = module(
  'roles',
  'Roles & Governance',
  [
    part('roles.roles', 'Roles & Permissions', { essential: true, switch: false }),
    part('roles.key_management', 'Encryption keys'),
    part('roles.security_policies', 'Access rules')
  ],
  { essential: true }
);
const USERS = module(
  'users',
  'Team & Members',
  [part('users.members', 'Members & Access', { essential: true, switch: false })],
  {
    essential: true,
    whole_module_essential: true,
    switch: false
  }
);
const FEATURES: Features = {
  enforced: true,
  configured: true,
  updated_at: null,
  modules: [DASHBOARDS, SQLLAB, ROLES, USERS],
  plan_features: []
};

describe('the draft', () => {
  it('holds only the parts the workspace may switch', () => {
    expect(switchesFrom(FEATURES)).toEqual({
      'dashboards.dashboards': true,
      'sqllab.sqllab': true,
      'sqllab.saved_queries': true,
      'sqllab.query_history': false,
      'roles.key_management': true,
      'roles.security_policies': true
    });
  });

  it('turns every part of a module off with its switch, and on again', () => {
    const off = setModule(SQLLAB, switchesFrom(FEATURES), false);
    expect(moduleOn(SQLLAB, off)).toBe(false);
    expect(SQLLAB.submodules.map((p) => partOn(p, off))).toEqual([false, false, false]);
    const on = setModule(SQLLAB, off, true);
    expect(SQLLAB.submodules.map((p) => partOn(p, on))).toEqual([true, true, true]);
  });

  it('keeps a module on while any part is, and essentials always on', () => {
    const switches = setPart(setPart(switchesFrom(FEATURES), 'sqllab.sqllab', false), 'sqllab.saved_queries', false);
    expect(moduleOn(SQLLAB, switches)).toBe(false);
    expect(moduleOn(SQLLAB, setPart(switches, 'sqllab.query_history', true))).toBe(true);
    // Roles & Governance keeps its essential part on, whatever its other parts do.
    const rolesOff = setModule(ROLES, switchesFrom(FEATURES), false);
    expect(moduleOn(ROLES, rolesOff)).toBe(true);
    expect(partOn(ROLES.submodules[0], rolesOff)).toBe(true);
    expect(moduleOn(USERS, {})).toBe(true);
  });

  it('sends only the parts that changed', () => {
    const saved = switchesFrom(FEATURES);
    expect(featureChanges(saved, saved)).toEqual({});
    const draft = setPart(setPart(saved, 'roles.key_management', false), 'sqllab.query_history', true);
    expect(featureChanges(saved, draft)).toEqual({ 'roles.key_management': false, 'sqllab.query_history': true });
  });
});

describe('the cards', () => {
  it('locks the module switch of a module with an always-on part', () => {
    expect(moduleSwitchable(SQLLAB)).toBe(true);
    expect(moduleSwitchable(ROLES)).toBe(false);
    expect(moduleSwitchable(USERS)).toBe(false);
  });

  it('hides the part rows of a module whose one part is named like it', () => {
    expect(showsParts(DASHBOARDS)).toBe(false);
    expect(showsParts(SQLLAB)).toBe(true);
    expect(showsParts(module('charts', 'Charts Studio', [part('charts.charts', 'Charts')]))).toBe(true);
  });

  it('finds modules by their name, description or a part name', () => {
    expect(matchesFeature(SQLLAB, '')).toBe(true);
    expect(matchesFeature(SQLLAB, 'history')).toBe(true);
    expect(matchesFeature(ROLES, 'encryption keys')).toBe(true);
    expect(matchesFeature(DASHBOARDS, 'history')).toBe(false);
  });
});
