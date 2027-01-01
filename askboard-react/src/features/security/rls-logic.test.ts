import { describe, expect, it } from 'vitest';
import {
  appendCondition,
  appliedChips,
  buildCondition,
  columnRef,
  conditionMessage,
  coverageFooter,
  coverageHelp,
  coveredCount,
  healthSentence,
  initialsOf,
  insertAt,
  IPolicyRow,
  matchesSearch,
  modifiedParts,
  pageOf,
  previewSummary,
  rowStatus,
  ruleSummary,
  showingText,
  sortPolicies,
  splitList,
  STATUS_OPTIONS,
  valueCount,
  valueRef,
  visiblePolicies
} from './rls-logic';

function policy(overrides: Partial<IPolicyRow> = {}): IPolicyRow {
  return {
    id: 1,
    name: 'Europe only',
    policy_type: 'rls',
    status: 'active',
    is_valid: true,
    invalid_reason: null,
    condition: "region = 'Europe'",
    hidden_columns: null,
    applies_to_everyone: false,
    targets: [{ type: 'role', id: 7, name: 'Regional analyst' }],
    dataset: { id: 3, name: 'Orders' },
    updated_at: '2026-11-15T09:37:00Z',
    ...overrides
  };
}

describe('the list', () => {
  it('reads a rule that cannot be applied as broken, whatever its saved status', () => {
    expect(rowStatus(policy())).toBe('active');
    expect(rowStatus(policy({ status: 'draft' }))).toBe('draft');
    expect(rowStatus(policy({ is_valid: false }))).toBe('broken');
    expect(rowStatus(policy({ status: 'draft', is_valid: false }))).toBe('broken');
  });

  it('searches the name, the dataset and who it covers, case ignored', () => {
    expect(matchesSearch(policy(), '')).toBe(true);
    expect(matchesSearch(policy(), 'EUROPE')).toBe(true);
    expect(matchesSearch(policy(), 'orders')).toBe(true);
    expect(matchesSearch(policy(), 'regional')).toBe(true);
    expect(matchesSearch(policy(), 'everyone')).toBe(false);
    expect(matchesSearch(policy({ applies_to_everyone: true }), 'everyone')).toBe(true);
  });

  it('shows one type at a time, filtered and sorted', () => {
    const list = [
      policy({ id: 1, name: 'b rule', updated_at: '2026-11-01T00:00:00Z' }),
      policy({ id: 2, name: 'A rule', status: 'draft', updated_at: '2026-11-03T00:00:00Z' }),
      policy({ id: 3, name: 'Hide cost', policy_type: 'cls', condition: null, hidden_columns: ['cost'] }),
      policy({ id: 4, name: 'Broken', is_valid: false, dataset: { id: 4, name: 'Alpha' } })
    ];
    const base = { type: 'rls' as const, filter: 'all' as const, query: '', sort: 'name' as const };
    expect(visiblePolicies(list, base).map((p) => p.id)).toEqual([2, 1, 4]);
    expect(visiblePolicies(list, { ...base, filter: 'draft' }).map((p) => p.id)).toEqual([2]);
    expect(visiblePolicies(list, { ...base, filter: 'broken' }).map((p) => p.id)).toEqual([4]);
    expect(visiblePolicies(list, { ...base, type: 'cls' }).map((p) => p.id)).toEqual([3]);
    // Newest change first; a tie goes to the newer policy.
    expect(sortPolicies(list, 'modified').map((p) => p.id)).toEqual([4, 3, 2, 1]);
    expect(sortPolicies(list, 'dataset').map((p) => p.id)[0]).toBe(4);
  });

  it('draws the APPLIED TO chips: everyone first, initials, then +n past four', () => {
    expect(appliedChips(policy())).toEqual([{ key: 'role-7', label: 'RA', title: 'Regional analyst' }]);
    expect(appliedChips(policy({ applies_to_everyone: true, targets: [] }))[0].label).toBe('Everyone');
    expect(appliedChips(policy({ targets: [] }))).toEqual([]);
    const many = Array.from({ length: 6 }, (_, i) => ({ type: 'user', id: i, name: `Person ${i}` }));
    const chips = appliedChips(policy({ targets: many }));
    expect(chips).toHaveLength(4);
    expect(chips[3]).toEqual({ key: 'more', label: '+3', title: 'Person 3, Person 4, Person 5' });
    expect(initialsOf('admin')).toBe('AD');
    expect(initialsOf('ana.silva@example.com')).toBe('AS');
    expect(initialsOf('  ')).toBe('?');
  });

  it('writes the line under the name and the two-line date', () => {
    expect(ruleSummary(policy({ condition: "region = 'Europe'\n  AND id > 1" }))).toBe("region = 'Europe' AND id > 1");
    expect(ruleSummary(policy({ policy_type: 'cls', hidden_columns: ['cost', 'email'] }))).toBe('Hides: cost, email');
    const [day, time] = modifiedParts('2026-11-15T09:37:00');
    expect(day).toBe('2026-11-15');
    expect(time).toBe('09:37');
    expect(modifiedParts('not a date')).toEqual(['', '']);
  });

  it('counts and pages the rules table', () => {
    expect(showingText(1, 0)).toBe('0-0 of 0 rules');
    expect(showingText(1, 1)).toBe('1-1 of 1 rules');
    expect(showingText(2, 23, 10)).toBe('11-20 of 23 rules');
    expect(showingText(3, 23, 10)).toBe('21-23 of 23 rules');
    expect(pageOf([1, 2, 3, 4, 5], 2, 2)).toEqual([3, 4]);
    expect(healthSentence(0, 1)).toBe('0 of 1 dataset is covered by an active rule that works.');
    expect(healthSentence(1, 2)).toBe('1 of 2 datasets are covered by an active rule that works.');
  });
});

describe('the condition builder', () => {
  it('quotes columns only when it has to', () => {
    expect(columnRef('region')).toBe('region');
    expect(columnRef('Owner Email')).toBe('"Owner Email"');
    expect(columnRef('Region')).toBe('"Region"');
    expect(columnRef('say "hi"')).toBe('"say ""hi"""');
  });

  it('leaves numbers, variables and keywords bare and quotes text', () => {
    expect(valueRef('42')).toBe('42');
    expect(valueRef('-3.5')).toBe('-3.5');
    expect(valueRef('${user.email}')).toBe('${user.email}');
    expect(valueRef('true')).toBe('TRUE');
    expect(valueRef("'East'")).toBe("'East'");
    expect(valueRef('East')).toBe("'East'");
    expect(valueRef("O'Brien")).toBe("'O''Brien'");
    expect(valueRef('${user.mail}')).toBe("'${user.mail}'");
  });

  it('builds each operator, or nothing while a value is missing', () => {
    expect(buildCondition('', '=', 'x')).toBeNull();
    expect(buildCondition('region', '=', '')).toBeNull();
    expect(buildCondition('region', '=', 'East')).toBe("region = 'East'");
    expect(buildCondition('amount', '>=', '100')).toBe('amount >= 100');
    expect(buildCondition('region', 'IN', "East, West, 'North, Upper'")).toBe(
      "region IN ('East', 'West', 'North, Upper')"
    );
    expect(buildCondition('region', 'NOT IN', '${user.roles}')).toBe('region NOT IN (${user.roles})');
    expect(buildCondition('amount', 'BETWEEN', '1', '')).toBeNull();
    expect(buildCondition('amount', 'BETWEEN', '1', '9')).toBe('amount BETWEEN 1 AND 9');
    expect(buildCondition('region', 'IS NULL')).toBe('region IS NULL');
    expect(buildCondition('Owner Email', 'ILIKE', '%@acme.com')).toBe(`"Owner Email" ILIKE '%@acme.com'`);
    expect(valueCount('IS NOT NULL')).toBe(0);
    expect(valueCount('BETWEEN')).toBe(2);
    expect(splitList(' a , , b ')).toEqual(['a', 'b']);
  });

  it('appends with AND and inserts variables at the cursor', () => {
    expect(appendCondition('', "region = 'East'")).toBe("region = 'East'");
    expect(appendCondition("region = 'East'  ", 'id > 1')).toBe("region = 'East' AND id > 1");
    expect(insertAt('email = ', 8, 8, '${user.email}')).toEqual({ text: 'email = ${user.email}', cursor: 21 });
    expect(insertAt('a = XX', 4, 6, '1')).toEqual({ text: 'a = 1', cursor: 5 });
    expect(insertAt('abc', 99, 99, 'd')).toEqual({ text: 'abcd', cursor: 4 });
  });

  it('keeps the long dash in the two status labels', () => {
    expect(STATUS_OPTIONS.map((option) => option.label)).toEqual(['Draft - not enforced', 'Active - enforced']);
  });

  it('adds "Did you mean" to an unknown column', () => {
    expect(conditionMessage(null)).toBe('');
    expect(conditionMessage({ message: "This condition can't be read: something is missing here." })).toBe(
      "This condition can't be read: something is missing here."
    );
    expect(conditionMessage({ message: 'There\'s no column "regon" in this dataset.', suggestion: 'region' })).toBe(
      'There\'s no column "regon" in this dataset. Did you mean "region"?'
    );
  });
});

describe('who a policy covers', () => {
  const roles = [
    { id: 1, name: 'admin' },
    { id: 2, name: 'Analyst' }
  ];
  const members = [
    { id: 10, roles: ['admin'] },
    { id: 11, roles: ['member', 'Analyst'] },
    { id: 12, roles: ['member'] }
  ];

  it('counts everyone, picked members and holders of picked roles once each', () => {
    expect(coveredCount(true, [], roles, members)).toBe(3);
    expect(coveredCount(false, [], roles, members)).toBe(0);
    expect(coveredCount(false, [{ type: 'role', id: 2 }], roles, members)).toBe(1);
    expect(
      coveredCount(
        false,
        [
          { type: 'role', id: 2 },
          { type: 'user', id: 11 },
          { type: 'user', id: 12 }
        ],
        roles,
        members
      )
    ).toBe(2);
  });

  it('words the helper under "Applies to" and the report footer', () => {
    expect(coverageHelp(false, 0, 0)).toBe('No one yet. A draft applies to nobody until you pick who it covers.');
    expect(coverageHelp(false, 1, 1)).toBe('Covers 1 member now.');
    expect(coverageHelp(true, 0, 3)).toBe('Covers 3 members now.');
    expect(coverageFooter(2, 5)).toBe('2 of 5 members are limited');
    expect(coverageFooter(1, 1)).toBe('1 of 1 member is limited');
  });

  it('sums up a test as a member', () => {
    const reply = {
      visible_rows: 1080,
      total_rows: 6480,
      user: { name: 'Member Heron' },
      applied_policies: [{ name: 'Europe only' }, { name: 'No cost' }]
    };
    expect(previewSummary(reply)).toBe('1,080 rows of 6,480 · as Member Heron · rules applied: Europe only, No cost');
    expect(previewSummary({ ...reply, visible_rows: 1, applied_policies: [] })).toBe(
      '1 row of 6,480 · as Member Heron · rules applied: none'
    );
  });
});
