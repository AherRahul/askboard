import { describe, expect, it } from 'vitest';
import {
  columnText,
  compileRow,
  compileRows,
  conditionBody,
  conditionState,
  IColumnChoice,
  IConditionRow,
  newRow,
  OPERATORS,
  parseCondition,
  QUANTIFIERS,
  rowComplete,
  valueText
} from './condition-logic';

const COLUMNS: IColumnChoice[] = [
  { name: 'category', numeric: false },
  { name: 'region', numeric: false },
  { name: 'revenue', numeric: true },
  { name: 'Order Date', numeric: false },
  { name: 'returned', numeric: false }
];

const row = (patch: Partial<IConditionRow>): IConditionRow => ({
  join: null,
  quantifier: 'any',
  column: 'revenue',
  op: '<',
  value: '',
  ...patch
});

describe('option lists (3.5.2)', () => {
  it('starts with "Any row\'s" and ends with "Number of rows"', () => {
    expect(QUANTIFIERS[0].label).toBe("Any row's");
    expect(QUANTIFIERS.at(-1)?.label).toBe('Number of rows');
    expect(QUANTIFIERS).toHaveLength(10);
  });

  it('offers "is above" and "is below" first', () => {
    expect(OPERATORS.slice(0, 2).map((option) => option.label)).toEqual(['is above', 'is below']);
    expect(OPERATORS).toHaveLength(12);
  });

  it('adds "Any row\'s" on the first column, "is above", no value', () => {
    expect(newRow(COLUMNS, true)).toEqual({ join: null, quantifier: 'any', column: 'category', op: '>', value: '' });
    expect(newRow(COLUMNS, false).join).toBe('and');
    expect(newRow([], true).column).toBe('');
  });
});

describe('compiling a row (4.4)', () => {
  it('writes the recording\'s comparison: "Any row\'s revenue is below 200000"', () => {
    expect(compileRow(row({ value: '200000' }), COLUMNS)).toBe('revenue < 200000');
  });

  it('wraps totals in their function', () => {
    expect(compileRow(row({ quantifier: 'sum', value: '50000' }), COLUMNS)).toBe('sum(revenue) < 50000');
    expect(compileRow(row({ quantifier: 'avg', op: '>', value: '0.1' }), COLUMNS)).toBe('avg(revenue) > 0.1');
    expect(compileRow(row({ quantifier: 'count_distinct', column: 'region', op: '>=', value: '3' }), COLUMNS)).toBe(
      'count_distinct(region) >= 3'
    );
    expect(compileRow(row({ quantifier: 'first', column: 'region', op: '=', value: 'Europe' }), COLUMNS)).toBe(
      "first(region) = 'Europe'"
    );
  });

  it('writes "Number of rows is 0" as row_count = 0', () => {
    expect(compileRow(row({ quantifier: 'row_count', column: '', op: '=', value: '0' }), COLUMNS)).toBe(
      'row_count = 0'
    );
  });

  it('keeps numbers bare on numeric columns and quotes everything else', () => {
    expect(compileRow(row({ column: 'region', op: '=', value: 'Europe' }), COLUMNS)).toBe("region = 'Europe'");
    expect(compileRow(row({ column: 'category', op: '=', value: '42' }), COLUMNS)).toBe("category = '42'");
    expect(compileRow(row({ column: 'region', op: '!=', value: "O'Brien" }), COLUMNS)).toBe("region != 'O''Brien'");
    // A count is a number whatever its column holds.
    expect(compileRow(row({ quantifier: 'count', column: 'region', op: '>', value: '10' }), COLUMNS)).toBe(
      'count(region) > 10'
    );
  });

  it('keeps a number bare when the column is unknown (no source picked)', () => {
    expect(compileRow(row({ column: 'amount', value: '5' }), [])).toBe('amount < 5');
    expect(compileRow(row({ column: 'status', op: '=', value: 'open' }), [])).toBe("status = 'open'");
    expect(compileRow(row({ column: 'returned', op: '=', value: 'TRUE' }), [])).toBe('returned = true');
  });

  it('writes lists, ranges, text matches and empties', () => {
    expect(compileRow(row({ column: 'region', op: 'in', value: 'Europe, Asia ,' }), COLUMNS)).toBe(
      "region in ('Europe', 'Asia')"
    );
    expect(compileRow(row({ op: 'between', value: '10', value2: '20' }), COLUMNS)).toBe('revenue between 10 and 20');
    expect(compileRow(row({ column: 'region', op: 'contains', value: 'Amer' }), COLUMNS)).toBe("region like '%Amer%'");
    expect(compileRow(row({ column: 'region', op: 'starts_with', value: 'Acme' }), COLUMNS)).toBe(
      "region like 'Acme%'"
    );
    expect(compileRow(row({ op: 'is_null' }), COLUMNS)).toBe('revenue is null');
    expect(compileRow(row({ op: 'is_not_null' }), COLUMNS)).toBe('revenue is not null');
  });

  it('writes a name with spaces or a reserved word in double quotes', () => {
    expect(columnText('Order Date')).toBe('"Order Date"');
    expect(columnText('order')).toBe('"order"');
    expect(columnText('say "hi"')).toBe('"say ""hi"""');
    expect(columnText('order_id')).toBe('order_id');
    expect(compileRow(row({ column: 'Order Date', op: '>=', value: '2026-12-01' }), COLUMNS)).toBe(
      '"Order Date" >= \'2026-12-01\''
    );
  });

  it('reads values the way the language does', () => {
    expect(valueText(' -3 ', true)).toBe('-3');
    expect(valueText('+4', null)).toBe('4');
    expect(valueText('1e3', true)).toBe('1e3');
    expect(valueText('12abc', true)).toBe("'12abc'");
  });
});

describe('compiling the rows', () => {
  it('joins rows with their and / or in order, no parentheses', () => {
    const rows = [
      row({ value: '200000' }),
      row({ join: 'and', column: 'region', op: '=', value: 'Europe' }),
      row({ join: 'or', quantifier: 'row_count', column: '', op: '=', value: '0' })
    ];
    expect(compileRows(rows, COLUMNS)).toBe("revenue < 200000 and region = 'Europe' or row_count = 0");
  });

  it('leaves unfinished rows out, so the line shows what would be saved', () => {
    expect(compileRows([row({})], COLUMNS)).toBe('');
    expect(compileRows([row({}), row({ join: 'or', value: '5' })], COLUMNS)).toBe('revenue < 5');
    expect(rowComplete(row({ op: 'between', value: '1' }))).toBe(false);
    expect(rowComplete(row({ op: 'in', value: ' , ' }))).toBe(false);
    expect(rowComplete(row({ column: ' ', value: '1' }))).toBe(false);
    expect(rowComplete(row({ quantifier: 'row_count', column: '', value: '0' }))).toBe(true);
    expect(rowComplete(row({ op: 'is_null' }))).toBe(true);
  });
});

describe('reading a typed condition back into rows (3.5.3)', () => {
  const roundTrip = (rows: IConditionRow[]): void => {
    const text = compileRows(rows, COLUMNS);
    const parsed = parseCondition(text);
    expect(parsed).not.toBeNull();
    expect(compileRows(parsed ?? [], COLUMNS)).toBe(text);
  };

  it("reads the recording's condition", () => {
    expect(parseCondition('revenue < 200000')).toEqual([
      { join: null, quantifier: 'any', column: 'revenue', op: '<', value: '200000' }
    ]);
  });

  it('keeps every builder row through "Type it instead" and back', () => {
    roundTrip([row({ value: '200000' })]);
    roundTrip([
      row({ quantifier: 'sum', value: '50000' }),
      row({ join: 'or', column: 'region', op: 'in', value: 'Europe, Asia' }),
      row({ join: 'and', column: 'Order Date', op: 'between', value: '2026-01-01', value2: '2026-02-01' }),
      row({ join: 'and', column: 'region', op: 'contains', value: 'Amer' }),
      row({ join: 'or', column: 'region', op: 'starts_with', value: "O'B" }),
      row({ join: 'and', op: 'is_not_null' }),
      row({ join: 'and', quantifier: 'row_count', column: '', op: '=', value: '0' })
    ]);
  });

  it('reads <> as != and names without case for functions', () => {
    expect(parseCondition('SUM(revenue) <> 3 AND region IS NULL')).toEqual([
      { join: null, quantifier: 'sum', column: 'revenue', op: '!=', value: '3' },
      { join: 'and', quantifier: 'any', column: 'region', op: 'is_null', value: '' }
    ]);
  });

  it('gives no rows for an empty text', () => {
    expect(parseCondition('   ')).toEqual([]);
  });

  it("refuses what the rows can't show", () => {
    for (const text of [
      "(revenue < 1 or revenue > 5) and region = 'x'",
      'not revenue < 1',
      "region like 'A_me'",
      "region like '%A%B%'",
      'revenue < cost',
      'revenue + 1 < 5',
      'upper(region) = 1',
      'revenue <',
      "region = 'open",
      'revenue < 1 region = 2',
      'revenue @ 1'
    ]) {
      expect(parseCondition(text), text).toBeNull();
    }
  });
});

describe('the saved condition', () => {
  it('is {} while nothing is written', () => {
    expect(conditionBody('builder', [], '', COLUMNS)).toEqual({});
    expect(conditionBody('text', [], '  ', COLUMNS)).toEqual({});
  });

  it('holds the text, the mode and the rows', () => {
    const rows = [row({ value: '200000' })];
    expect(conditionBody('builder', rows, '', COLUMNS)).toEqual({
      expression: 'revenue < 200000',
      mode: 'builder',
      rows
    });
    expect(conditionBody('text', rows, ' revenue < 250000 ', COLUMNS)).toEqual({
      expression: 'revenue < 250000',
      mode: 'text',
      rows: []
    });
  });

  it('opens a saved condition in the mode it was saved in', () => {
    const rows = [row({ value: '1' })];
    expect(conditionState({ expression: 'revenue < 1', mode: 'builder', rows })).toEqual({
      mode: 'builder',
      rows,
      typed: 'revenue < 1'
    });
    expect(conditionState({ expression: 'revenue < 250000', mode: 'text', rows: [] })).toEqual({
      mode: 'text',
      rows: [],
      typed: 'revenue < 250000'
    });
    expect(conditionState({})).toEqual({ mode: 'builder', rows: [], typed: '' });
    expect(conditionState(null)).toEqual({ mode: 'builder', rows: [], typed: '' });
  });
});
