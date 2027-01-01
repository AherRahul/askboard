import { describe, expect, it } from 'vitest';
import {
  assignableRoles,
  countUsers,
  defaultRoleId,
  emailProblem,
  filterRows,
  Invitation,
  inviteRow,
  Member,
  memberRow,
  nameProblem,
  pageOf,
  reachOf,
  Role,
  showingText,
  sortRoles,
  viaText
} from './users-logic';

function member(id: number, first: string, last: string, extra: Partial<Member> = {}): Member {
  return {
    id,
    salutation: '',
    first_name: first,
    last_name: last,
    email: `${first.toLowerCase()}@kestrel.example`,
    mobile_number: null,
    is_active: true,
    is_email_verified: true,
    email_verified_at: null,
    is_otp_verified: false,
    otp_verified_at: null,
    mfa_enabled_at: null,
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    roles: [{ id: 2, name: 'member' }],
    joined_at: '2026-12-01T10:00:00Z',
    last_seen_at: null,
    is_owner: false,
    two_step_enabled: false,
    deactivated_at: null,
    ...extra
  } as Member;
}

function invite(id: number, email: string, extra: Partial<Invitation> = {}): Invitation {
  return {
    id,
    email,
    role: { id: 9, name: 'Regional analyst' },
    status: 'pending',
    invited_by: { id: 1, name: 'Maya Iyer' },
    email_sent: true,
    send_count: 1,
    last_sent_at: '2026-12-10T10:00:00Z',
    expires_at: '2026-12-17T10:00:00Z',
    created_at: '2026-12-10T10:00:00Z',
    ...extra
  } as Invitation;
}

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

const rows = [
  memberRow(member(1, 'Maya', 'Iyer', { joined_at: '2026-11-01T10:00:00Z', roles: [{ id: 1, name: 'admin' }] })),
  memberRow(member(2, 'Dev', 'Menon', { joined_at: '2026-12-05T10:00:00Z', is_active: false })),
  inviteRow(invite(7, 'sam@kestrel.example')),
  inviteRow(invite(8, 'old@kestrel.example', { status: 'expired', created_at: '2026-10-01T10:00:00Z' }))
];

describe('rows and counts', () => {
  it('turns members and invitations into one kind of row', () => {
    expect(rows.map((row) => [row.name, row.status])).toEqual([
      ['Maya Iyer', 'active'],
      ['Dev Menon', 'inactive'],
      ['sam@kestrel.example', 'pending'],
      ['old@kestrel.example', 'expired']
    ]);
  });

  it('counts members by sign-in and takes PENDING INVITES from the call total', () => {
    const members = [member(1, 'A', 'B'), member(2, 'C', 'D', { is_active: false })];
    expect(countUsers(members, 12)).toEqual({ members: 2, active: 1, inactive: 1, pending: 12 });
  });
});

describe('filterRows', () => {
  const names = (status: 'all' | 'active' | 'inactive' | 'pending', search = '', sort = 'newest' as const) =>
    filterRows(rows, { status, search, sort }).map((row) => row.name);

  it('keeps the chip: invitations only under Pending (expired ones too)', () => {
    expect(names('active')).toEqual(['Maya Iyer']);
    expect(names('inactive')).toEqual(['Dev Menon']);
    expect(names('pending')).toEqual(['sam@kestrel.example', 'old@kestrel.example']);
  });

  it('sorts newest first by joined or invited date', () => {
    expect(names('all')).toEqual(['sam@kestrel.example', 'Dev Menon', 'Maya Iyer', 'old@kestrel.example']);
  });

  it('searches names, emails and role names, every word', () => {
    expect(names('all', 'admin')).toEqual(['Maya Iyer']);
    expect(names('all', 'regional sam')).toEqual(['sam@kestrel.example']);
    expect(names('all', 'nobody')).toEqual([]);
  });

  it('sorts by name both ways', () => {
    expect(filterRows(rows, { status: 'active', search: '', sort: 'name' }).length).toBe(1);
    const az = filterRows(rows, { status: 'all', search: '', sort: 'name' }).map((row) => row.name);
    expect(az[0]).toBe('Dev Menon');
    const za = filterRows(rows, { status: 'all', search: '', sort: '-name' }).map((row) => row.name);
    expect(za[0]).toBe('sam@kestrel.example');
  });
});

describe('paging', () => {
  it('shows ten a page and says which', () => {
    const list = Array.from({ length: 23 }, (_, index) => index);
    const page = pageOf(list, 3);
    expect(page.items).toEqual([20, 21, 22]);
    expect(showingText(page, 'members')).toBe('21-23 of 23 members');
  });

  it('falls back to the last page when the list shrinks', () => {
    expect(pageOf([1, 2, 3], 4).page).toBe(1);
    expect(showingText(pageOf([], 1), 'members')).toBe('0-0 of 0 members');
  });
});

describe('roles in pickers', () => {
  const roles = [
    role(5, 'Zeta'),
    role(2, 'member', { is_system: true }),
    role(4, 'Alpha'),
    role(1, 'admin', { is_system: true }),
    role(6, 'Retired', { is_active: false })
  ];

  it('puts admin, member, then the workspace roles by name', () => {
    expect(sortRoles(roles).map((item) => item.name)).toEqual(['admin', 'member', 'Alpha', 'Retired', 'Zeta']);
  });

  it('offers switched-on roles only and starts on member', () => {
    expect(assignableRoles(roles).map((item) => item.name)).toEqual(['admin', 'member', 'Alpha', 'Zeta']);
    expect(defaultRoleId(roles)).toBe(2);
  });
});

describe('form checks', () => {
  it('checks the email and the name', () => {
    expect(emailProblem('sam@kestrel.example')).toBeNull();
    expect(emailProblem('sam@')).toBe('Enter a valid email address.');
    expect(nameProblem('  ')).toBe('This field is required.');
    expect(nameProblem('x'.repeat(201))).toBe('Use 200 characters or fewer.');
    expect(nameProblem('Sam Lee')).toBeNull();
  });
});

describe('reach', () => {
  const reach = {
    database: 'all',
    dataset: [{ id: 22, name: 'Orders', via: 'database:12' }],
    chart: [],
    dashboard: [{ id: 3, name: 'Sales', via: 'dashboard:3' }]
  };

  it('reads everything, nothing or a list per kind', () => {
    expect(reachOf(reach, 'database')).toEqual({ mode: 'all' });
    expect(reachOf(reach, 'chart')).toEqual({ mode: 'none' });
    expect(reachOf(reach, 'dataset')).toEqual({ mode: 'some', items: reach.dataset });
  });

  it('names the parent an item was reached through, and nothing for an item scoped itself', () => {
    const names = new Map([['database:12', 'Sales DB']]);
    expect(viaText(reach.dataset[0], 'dataset', names)).toBe('through Sales DB');
    expect(viaText(reach.dashboard[0], 'dashboard', names)).toBeNull();
    expect(viaText({ id: 1, name: 'x', via: 'database:99' }, 'dataset', names)).toBe('through a source');
  });
});
