import { describe, expect, it } from 'vitest';
import {
  Catalogue,
  countRoles,
  draftChanged,
  EMPTY_DRAFT,
  filterRoles,
  groupCounter,
  groupState,
  holdersText,
  IScopeOption,
  reachedThrough,
  rightGroups,
  rightsSelectedText,
  Role,
  roleNameProblem,
  scopeLine,
  searchRights,
  selectionItems,
  selectionOf,
  selectionSummary,
  switchedOffNote,
  toggleGroup,
  toggleRight,
  twoColumns
} from './roles-logic';

function role(id: number, name: string, extra: Partial<Role> = {}): Role {
  return {
    id,
    name,
    description: null,
    is_system: false,
    is_active: true,
    permission_count: 0,
    user_count: 0,
    scope_summary: null,
    created_by: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    warnings: [],
    ...extra
  } as Role;
}

function permission(id: number, key: string, label: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    action: key.split('.').pop() ?? '',
    key,
    code: key,
    name: label,
    description: '',
    editor_label: label,
    editor_description: `${label} permission`,
    workspace_off: false,
    plan_off: false,
    ...extra
  };
}

const catalogue = {
  modules: [
    {
      id: 8,
      key: 'dashboards',
      name: 'Boards',
      icon: null,
      editor_title: 'Boards',
      essential: false,
      workspace_off: false,
      submodules: [
        {
          id: 1,
          key: 'dashboards',
          place: 'dashboards.dashboards',
          name: 'Boards',
          essential: false,
          workspace_off: false,
          permissions: [
            permission(1, 'dashboards.dashboards.read', 'Read Boards'),
            permission(2, 'dashboards.dashboards.manage', 'Manage Boards')
          ]
        }
      ]
    },
    {
      id: 14,
      key: 'mcp',
      name: 'AI Connectors (MCP)',
      icon: null,
      editor_title: 'AI Connectors',
      essential: false,
      workspace_off: true,
      submodules: [
        {
          id: 2,
          key: 'mcp',
          place: 'mcp.mcp',
          name: 'MCP',
          essential: false,
          workspace_off: true,
          permissions: [
            permission(3, 'mcp.mcp.execute', 'Connect AI Clients', { workspace_off: true }),
            permission(4, 'mcp.mcp.manage', 'Manage AI Connectors', { workspace_off: true })
          ]
        }
      ]
    }
  ]
} as unknown as Catalogue;

describe('the list', () => {
  const roles = [
    role(3, 'Analyst', { description: 'Reads sales' }),
    role(1, 'admin', { is_system: true }),
    role(4, 'Retired', { is_active: false }),
    role(2, 'member', { is_system: true })
  ];

  it('counts every kind of role', () => {
    expect(countRoles(roles)).toEqual({ all: 4, own: 2, builtIn: 2, off: 1 });
  });

  it('filters by card and search, built-in first', () => {
    expect(filterRoles(roles, 'all', '').map((item) => item.name)).toEqual(['admin', 'member', 'Analyst', 'Retired']);
    expect(filterRoles(roles, 'own', '').map((item) => item.name)).toEqual(['Analyst', 'Retired']);
    expect(filterRoles(roles, 'off', '').map((item) => item.name)).toEqual(['Retired']);
    expect(filterRoles(roles, 'all', 'sales').map((item) => item.name)).toEqual(['Analyst']);
  });

  it('words member counts and scope lines', () => {
    expect(holdersText(1)).toBe('1 member has this role.');
    expect(holdersText(0)).toBe('0 members have this role.');
    expect(scopeLine({ database: 2, dashboard: 1 })).toBe('Limited to 2 sources, 1 board');
    expect(scopeLine(null)).toBe('Reaches everything of each kind it has rights to');
  });
});

describe('the rights grid', () => {
  const groups = rightGroups(catalogue);

  it('keeps the server order and fades rights the workspace switched off, except the one that turns it on', () => {
    expect(groups.map((group) => group.title)).toEqual(['Boards', 'AI Connectors']);
    expect(groups[1].rights.map((right) => [right.label, right.off])).toEqual([
      ['Connect AI Clients', 'workspace'],
      ['Manage AI Connectors', null]
    ]);
    expect(switchedOffNote(groups[1])).toMatch(/^This workspace has AI connectors switched off/);
  });

  it('searches labels, keys and descriptions and drops empty groups', () => {
    expect(searchRights(groups, 'manage').map((group) => group.rights.length)).toEqual([1, 1]);
    expect(searchRights(groups, 'dashboards.dashboards.read').map((group) => group.key)).toEqual(['dashboards']);
  });

  it('ticks and clears a whole group', () => {
    const none = new Set<number>();
    const some = toggleRight(1, none);
    expect(groupState(groups[0], some)).toBe('some');
    const all = toggleGroup(groups[0], some);
    expect(groupState(groups[0], all)).toBe('all');
    expect(groupState(groups[0], toggleGroup(groups[0], all))).toBe('none');
    expect(groupCounter(groups[0], groups, some)).toBe('1/2');
    // The counter keeps the full total while a search hides rights.
    expect(groupCounter(searchRights(groups, 'manage')[0], groups, some)).toBe('1/2');
  });

  it('fills two columns across', () => {
    expect(twoColumns([1, 2, 3, 4, 5])).toEqual([
      [1, 3, 5],
      [2, 4]
    ]);
    expect(rightsSelectedText(1)).toBe('1 right selected');
    expect(rightsSelectedText(0)).toBe('0 rights selected');
  });
});

describe('the role form', () => {
  const roles = [role(1, 'admin', { is_system: true }), role(3, 'Analyst')];

  it('checks the name', () => {
    expect(roleNameProblem('', roles)).toBe('This field is required.');
    expect(roleNameProblem('A', roles)).toBe('Use 2 to 80 characters.');
    expect(roleNameProblem('ADMIN', roles)).toBe('A role with this name already exists.');
    expect(roleNameProblem('analyst', roles)).toBe('A role with this name already exists.');
    expect(roleNameProblem('analyst', roles, 3)).toBeNull();
    expect(roleNameProblem('Regional analyst', roles)).toBeNull();
  });

  it('notices changes', () => {
    expect(draftChanged(EMPTY_DRAFT, EMPTY_DRAFT)).toBe(false);
    expect(draftChanged({ ...EMPTY_DRAFT, rights: new Set([1]) }, EMPTY_DRAFT)).toBe(true);
    expect(draftChanged({ ...EMPTY_DRAFT, name: ' ' }, EMPTY_DRAFT)).toBe(false);
  });
});

describe('scopes', () => {
  const options: Record<'database' | 'dataset' | 'chart' | 'dashboard', IScopeOption[]> = {
    database: [{ id: 12, name: 'Sales DB', detail: 'PostgreSQL', parent: null }],
    dataset: [
      { id: 22, name: 'Orders', detail: 'Sales DB', parent: { kind: 'database', id: 12 } },
      { id: 23, name: 'Leads', detail: 'CRM', parent: { kind: 'database', id: 13 } }
    ],
    chart: [
      { id: 5, name: 'Revenue', detail: 'Orders', parent: { kind: 'dataset', id: 22 } },
      { id: 6, name: 'Funnel', detail: 'Leads', parent: { kind: 'dataset', id: 23 } }
    ],
    dashboard: []
  };

  it('round-trips the selection', () => {
    const selection = selectionOf([
      { resource_type: 'dashboard', resource_id: 4 },
      { resource_type: 'database', resource_id: 12 }
    ]);
    expect(selectionItems(selection)).toEqual([
      { resource_type: 'database', resource_id: 12 },
      { resource_type: 'dashboard', resource_id: 4 }
    ]);
    expect(selectionSummary(selection)).toBe('1 source, 0 datasets, 0 charts, 1 board selected');
  });

  it('flows down from a database to its datasets and their charts', () => {
    const via = reachedThrough(selectionOf([{ resource_type: 'database', resource_id: 12 }]), options);
    expect([...via.entries()]).toEqual([
      ['dataset:22', 'Sales DB'],
      ['chart:5', 'Sales DB']
    ]);
    const fromDataset = reachedThrough(selectionOf([{ resource_type: 'dataset', resource_id: 23 }]), options);
    expect([...fromDataset.entries()]).toEqual([['chart:6', 'Leads']]);
  });
});
