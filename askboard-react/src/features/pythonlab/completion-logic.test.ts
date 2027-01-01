import { describe, expect, it } from 'vitest';
import { completionContext, DATAFRAME_MEMBERS, isAttributeName, LAB_MEMBERS, MODULE_MEMBERS } from './completion-logic';

const aliases = ['sales', 'orders'];

describe('what the editor suggests', () => {
  it("offers a staged frame's columns inside its brackets", () => {
    expect(completionContext('x = sales["', aliases)).toEqual({ kind: 'columns', alias: 'sales' });
    expect(completionContext("x = sales['reg", aliases)).toEqual({ kind: 'columns', alias: 'sales' });
    expect(completionContext('x = tables["orders"]["', aliases)).toEqual({ kind: 'columns', alias: 'orders' });
  });

  it('offers the staged names inside tables[...]', () => {
    expect(completionContext('df = tables["', aliases)).toEqual({ kind: 'aliases' });
    expect(completionContext('df = tables["unknown"]["', aliases)).toEqual({ kind: 'aliases' });
  });

  it("offers members after a dot, a frame's own first", () => {
    expect(completionContext('sales.', aliases)).toEqual({ kind: 'members', object: 'sales' });
    expect(completionContext('x = pd.Data', aliases)).toEqual({ kind: 'members', object: 'pd' });
    expect(completionContext('lab.', aliases)).toEqual({ kind: 'members', object: 'lab' });
    expect(completionContext('tables["sales"].gro', aliases)).toEqual({ kind: 'members', object: 'sales' });
    expect(completionContext('tables["other"].', aliases)).toEqual({ kind: 'members', object: 'DataFrame' });
  });

  it('offers everything elsewhere, reading only the current line', () => {
    expect(completionContext('x = sa', aliases)).toEqual({ kind: 'all' });
    expect(completionContext('sales["a"]\nre', aliases)).toEqual({ kind: 'all' });
    // A subscript of something that isn't staged is not a column list.
    expect(completionContext('row["', aliases)).toEqual({ kind: 'all' });
  });

  it('only suggests columns as attributes when Python allows it', () => {
    expect(isAttributeName('revenue')).toBe(true);
    expect(isAttributeName('order date')).toBe(false);
    expect(isAttributeName('2024')).toBe(false);
  });

  it('knows the common pandas, NumPy and Plotly members and lab.output', () => {
    expect(DATAFRAME_MEMBERS).toEqual(expect.arrayContaining(['groupby', 'rolling', 'sort_values']));
    expect(MODULE_MEMBERS.pd).toContain('DataFrame');
    expect(MODULE_MEMBERS.np).toContain('where');
    expect(MODULE_MEMBERS.px).toContain('bar');
    expect(LAB_MEMBERS.map((item) => item.name)).toEqual(['output', 'params']);
  });
});
