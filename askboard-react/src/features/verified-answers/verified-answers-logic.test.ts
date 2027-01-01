import { describe, expect, it } from 'vitest';
import {
  cellText,
  CHOOSE_TARGET,
  countText,
  createBody,
  ENTER_QUESTION,
  ENTER_SQL,
  formFrom,
  formProblems,
  parseTarget,
  patchBody,
  queryChanged,
  runSummary,
  targetFields,
  targetValue,
  VerifiedAnswer
} from './verified-answers-logic';

const answer: VerifiedAnswer = {
  id: 3,
  question: 'Which product sold the most units this quarter?',
  sql: 'SELECT product, SUM(units) AS units FROM "Orders" GROUP BY product ORDER BY units DESC',
  note: 'This quarter means the fiscal quarter so far.',
  applies_to: { type: 'dataset', id: 12, name: 'Orders' },
  is_verified: true,
  verified_by: 1,
  verified_by_name: 'Alex Morgan',
  verified_at: '2026-12-05T04:01:00Z',
  created_by: 1,
  created_by_name: 'Alex Morgan',
  created_through: 'app',
  created_at: '2026-12-05T04:01:00Z',
  updated_at: '2026-12-05T04:01:00Z'
};

describe('applies to', () => {
  it('round-trips the select value', () => {
    expect(targetValue({ type: 'dataset', id: 12 })).toBe('dataset:12');
    expect(parseTarget('connection:3')).toEqual({ type: 'connection', id: 3 });
    expect(parseTarget('nope')).toBeNull();
  });

  it('sets exactly one of the two ids', () => {
    expect(targetFields({ type: 'dataset', id: 12 })).toEqual({ dataset_id: 12, connection_id: null });
    expect(targetFields({ type: 'connection', id: 3 })).toEqual({ dataset_id: null, connection_id: 3 });
    expect(targetFields(null)).toEqual({ dataset_id: null, connection_id: null });
  });
});

describe('the form', () => {
  it('starts empty or from the answer', () => {
    expect(formFrom(null)).toEqual({
      question: '',
      target: null,
      sql: '',
      note: '',
      verified: false,
      verifiedTouched: false
    });
    expect(formFrom(answer).target).toEqual({ type: 'dataset', id: 12 });
    expect(formFrom(answer).verified).toBe(true);
  });

  it('checks the fields with the plan messages', () => {
    expect(formProblems(formFrom(null))).toEqual({
      question: ENTER_QUESTION,
      applies_to: CHOOSE_TARGET,
      sql: ENTER_SQL
    });
    expect(formProblems(formFrom(answer))).toEqual({});
    expect(formProblems({ ...formFrom(answer), question: 'Hi?' }).question).toBe(ENTER_QUESTION);
  });

  it('notices new SQL or a new target', () => {
    const form = formFrom(answer);
    expect(queryChanged(form, answer)).toBe(false);
    expect(queryChanged({ ...form, sql: `${answer.sql} ORDER BY 2` }, answer)).toBe(true);
    expect(queryChanged({ ...form, target: { type: 'connection', id: 12 } }, answer)).toBe(true);
    expect(queryChanged({ ...form, question: 'Other' }, answer)).toBe(false);
  });

  it('sends "Mark as verified" on an edit only when it was changed', () => {
    const form = formFrom(answer);
    expect(patchBody(form)).not.toHaveProperty('is_verified');
    expect(patchBody({ ...form, verified: false, verifiedTouched: true }).is_verified).toBe(false);
    expect(createBody({ ...form, note: '  ' }, true)).toEqual({
      question: answer.question,
      sql: answer.sql,
      note: null,
      dataset_id: 12,
      connection_id: null,
      is_verified: true
    });
    expect(createBody(form, false).is_verified).toBe(false);
  });
});

describe('text', () => {
  it('counts the verified answers', () => {
    expect(countText(1, 1)).toBe('1 of 1 verified');
  });

  it('sums up a run', () => {
    expect(runSummary({ row_count: 1, truncated: false })).toBe('1 row');
    expect(runSummary({ row_count: 5, truncated: true })).toBe('5 rows (first 5 shown)');
  });

  it('shows cells as text', () => {
    expect(cellText(null)).toBe('');
    expect(cellText(12.5)).toBe('12.5');
    expect(cellText({ a: 1 })).toBe('{"a":1}');
  });
});
