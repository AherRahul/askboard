import { describe, expect, it } from 'vitest';
import {
  activityParams,
  activityParts,
  ANY,
  argumentsText,
  filtersFromSearch,
  fromOption,
  kindOptions,
  NO_FILTERS,
  outcomeOf,
  resultOptions,
  showingText,
  whoOf
} from './ai-activity-logic';

const NOW = new Date(2026, 11, 21, 21, 52, 30);

describe('filters', () => {
  it('opens with the filters a link carries', () => {
    expect(filtersFromSearch(new URLSearchParams(''))).toEqual(NO_FILTERS);
    expect(filtersFromSearch(new URLSearchParams('through=mcp'))).toEqual({ ...NO_FILTERS, through: 'mcp' });
    expect(filtersFromSearch(new URLSearchParams('kind=tool_call&result=refused&tool=run_sql&user_id=7'))).toEqual({
      ...NO_FILTERS,
      kind: 'tool_call',
      result: 'refused',
      tool: 'run_sql',
      userId: 7
    });
  });

  it('ignores a link filter it does not know', () => {
    expect(filtersFromSearch(new URLSearchParams('through=email&user_id=abc'))).toEqual(NO_FILTERS);
    expect(filtersFromSearch(new URLSearchParams(`through=${ANY}&user_id=-3`))).toEqual(NO_FILTERS);
  });

  it('sends nothing without filters', () => {
    expect(activityParams(NO_FILTERS, NOW)).toEqual({});
  });

  it('sends each filter and the date range', () => {
    const params = activityParams(
      {
        kind: 'tool_call',
        result: 'refused',
        through: 'mcp',
        userId: 7,
        tool: 'run_sql',
        dates: { preset: 'today' }
      },
      NOW
    );
    expect(params).toEqual({
      kind: 'tool_call',
      result: 'refused',
      through: 'mcp',
      user_id: 7,
      tool: 'run_sql',
      from: new Date(2026, 11, 21).toISOString(),
      to: new Date(2026, 11, 22).toISOString()
    });
  });

  it('labels the kinds and results with "any" first', () => {
    expect(kindOptions(['tool_call', 'undo', 'approval', 'connection', 'settings']).map((o) => o.label)).toEqual([
      'All activity',
      'Tool calls',
      'Undos',
      'Approvals',
      'Connections',
      'Settings changes'
    ]);
    expect(resultOptions(['ok', 'refused', 'error', 'needs_approval']).map((o) => o.label)).toEqual([
      'Any result',
      'Succeeded',
      'Waiting for approval',
      'Refused',
      'Failed'
    ]);
    expect(kindOptions(undefined)[0]).toEqual({ value: ANY, label: 'All activity' });
    expect(fromOption(ANY)).toBeNull();
    expect(fromOption('ok')).toBe('ok');
  });
});

describe('a row', () => {
  const person = { id: 1, name: 'Alex Morgan', email: 'alex@example.com' };

  it('shows the member the AI acted for, or who acted', () => {
    expect(whoOf({ user: person, actor: null })).toEqual({ name: 'Alex Morgan', email: 'alex@example.com' });
    expect(whoOf({ user: null, actor: person })?.name).toBe('Alex Morgan');
    expect(whoOf({ user: null, actor: null })).toBeNull();
  });

  it('reads a tool call as Called and the tool', () => {
    expect(activityParts({ kind: 'tool_call', tool: 'render_chart', summary: 'Called render_chart' })).toEqual({
      calledTool: 'render_chart',
      text: 'Called'
    });
    expect(activityParts({ kind: 'undo', tool: null, summary: 'Undid "Built the dashboard"' })).toEqual({
      calledTool: null,
      text: 'Undid "Built the dashboard"'
    });
  });

  it('names the outcome', () => {
    expect(outcomeOf('ok')).toEqual({ label: 'Succeeded', tone: 'good' });
    expect(outcomeOf('needs_approval').label).toBe('Waiting for approval');
    expect(outcomeOf('refused').tone).toBe('refused');
    expect(outcomeOf('error').label).toBe('Failed');
  });

  it('pretty-prints the arguments', () => {
    expect(argumentsText({ dataset: 'ds_1', limit: 5 })).toBe('{\n  "dataset": "ds_1",\n  "limit": 5\n}');
    expect(argumentsText(null)).toBe('{}');
  });
});

describe('the footer', () => {
  it('counts the rows shown with a hyphen', () => {
    expect(showingText(1, 25, 0)).toBe('0-0 of 0');
    expect(showingText(1, 25, 40)).toBe('1-25 of 40');
    expect(showingText(2, 25, 40)).toBe('26-40 of 40');
  });
});
