import { describe, expect, it } from 'vitest';
import {
  appendTemplate,
  ContextColumn,
  ContextTable,
  ContextTableItem,
  documentedCount,
  draftFrom,
  filterColumns,
  filterTables,
  isDirty,
  mergeDraft,
  percentOf,
  readinessView,
  sampleView,
  saveBody,
  tableCounts,
  tableKey,
  typeTone
} from './data-context-logic';

const item = (table: string, described: boolean, schema: string | null = null): ContextTableItem => ({
  table,
  schema,
  type: 'table',
  described,
  description: described ? 'Something' : null,
  columns_read: false,
  documented_columns: 0,
  total_columns: 0
});

const column = (name: string, extra: Partial<ContextColumn> = {}): ContextColumn => ({
  name,
  type: 'VARCHAR',
  nullable: true,
  label: null,
  description: null,
  is_pii: false,
  values: null,
  distinct_values: null,
  documented: false,
  ...extra
});

const table = (columns: ContextColumn[], description: string | null = null): ContextTable => ({
  table: 'demo_sales',
  schema: null,
  description,
  columns,
  documented_columns: 0,
  columns_read_at: null,
  sampled: null,
  connection_id: 1,
  connection_name: 'demo sales'
});

describe('readiness', () => {
  it('names the level and the note', () => {
    expect(readinessView({ total: 1, described: 0, percent: 0, need_context: 1, level: 'needs_context' })).toEqual({
      label: 'Needs Context',
      tone: 'orange',
      note: '1 table(s) need context'
    });
    expect(
      readinessView({ total: 4, described: 2, percent: 50, need_context: 2, level: 'partially_grounded' }).label
    ).toBe('Partially Grounded');
    expect(readinessView({ total: 1, described: 1, percent: 100, need_context: 0, level: 'production_ready' })).toEqual(
      { label: 'Production Ready', tone: 'green', note: 'All tables fully described' }
    );
  });
});

describe('the tables list', () => {
  const tables = [item('orders', true), item('order_lines', false), item('customers', false, 'crm')];

  it('counts All, Done and Todo', () => {
    expect(tableCounts(tables)).toEqual({ all: 3, done: 1, todo: 2 });
  });

  it('filters by name and state', () => {
    expect(filterTables(tables, 'ORDER', 'all').map((t) => t.table)).toEqual(['orders', 'order_lines']);
    expect(filterTables(tables, '', 'done').map((t) => t.table)).toEqual(['orders']);
    expect(filterTables(tables, 'order', 'todo').map((t) => t.table)).toEqual(['order_lines']);
    expect(filterTables(tables, 'crm', 'all').map((t) => t.table)).toEqual(['customers']);
  });

  it('keys tables by schema and name', () => {
    expect(tableKey({ schema: null, table: 'orders' })).toBe('.orders');
    expect(tableKey({ schema: 'crm', table: 'orders' })).not.toBe(tableKey({ schema: null, table: 'orders' }));
  });
});

describe('the draft', () => {
  const saved = draftFrom(table([column('region', { label: 'Region' }), column('revenue')], 'Sales'));

  it('starts from the saved text', () => {
    expect(saved).toEqual({
      description: 'Sales',
      columns: { region: { label: 'Region', description: '' }, revenue: { label: '', description: '' } }
    });
    expect(isDirty(saved, saved)).toBe(false);
  });

  it('notices edits but not spaces at the ends', () => {
    expect(isDirty({ ...saved, description: 'Sales ' }, saved)).toBe(false);
    expect(isDirty({ ...saved, description: 'Daily sales' }, saved)).toBe(true);
    const meaning = { ...saved, columns: { ...saved.columns, revenue: { label: '', description: 'Money in' } } };
    expect(isDirty(meaning, saved)).toBe(true);
    expect(documentedCount(meaning)).toBe(1);
  });

  it('keeps unsaved edits when the table is read again', () => {
    const edited = {
      description: 'Sales',
      columns: { region: { label: 'Region', description: 'Where' }, revenue: { label: 'Rev', description: '' } }
    };
    const reread = draftFrom(table([column('region', { label: 'Region' }), column('sold_on')], 'Sales'));
    expect(mergeDraft(reread, edited, saved)).toEqual({
      description: 'Sales',
      columns: { region: { label: 'Region', description: 'Where' }, sold_on: { label: '', description: '' } }
    });
  });

  it('sends the description and every column', () => {
    expect(saveBody(saved, null)).toEqual({
      schema: null,
      description: 'Sales',
      columns: [
        { name: 'region', label: 'Region', description: '' },
        { name: 'revenue', label: '', description: '' }
      ]
    });
  });

  it('adds a template on a new line', () => {
    expect(appendTemplate('', 'Primary key: ')).toBe('Primary key: ');
    expect(appendTemplate('Orders', 'Primary key: ')).toBe('Orders\nPrimary key: ');
    expect(appendTemplate('Orders\n', 'Primary key: ')).toBe('Orders\nPrimary key: ');
  });

  it('works out percentages', () => {
    expect(percentOf(0, 0)).toBe(0);
    expect(percentOf(1, 3)).toBe(33);
  });
});

describe('the columns table', () => {
  it('filters by name or type', () => {
    const columns = [column('region'), column('sold_on', { type: 'DATE' }), column('revenue', { type: 'DOUBLE' })];
    expect(filterColumns(columns, 'date').map((c) => c.name)).toEqual(['sold_on']);
    expect(filterColumns(columns, 'RE').map((c) => c.name)).toEqual(['region', 'revenue']);
    expect(filterColumns(columns, ' ')).toHaveLength(3);
  });

  it('colours the type pills', () => {
    expect(typeTone('VARCHAR')).toBe('blue');
    expect(typeTone('BIGINT')).toBe('blue');
    expect(typeTone('DOUBLE')).toBe('blue');
    expect(typeTone('DATE')).toBe('orange');
    expect(typeTone('timestamp with time zone')).toBe('orange');
    expect(typeTone('BOOLEAN')).toBe('gray');
  });

  it('shows four chips and the rest as "+N more", or the count', () => {
    const values = ['Laptops', 'Phones', 'Tablets', 'Monitors', 'Audio', 'Cameras'];
    expect(sampleView(column('category', { values }))).toEqual({
      chips: ['Laptops', 'Phones', 'Tablets', 'Monitors'],
      more: ['Audio', 'Cameras'],
      text: null
    });
    expect(sampleView(column('id', { distinct_values: 26 })).text).toBe('26 distinct values');
    expect(sampleView(column('email', { is_pii: true, values: ['a@b.co'] })).text).toBe('Not sampled (personal data)');
    expect(sampleView(column('n', { values: [1, 2] })).chips).toEqual(['1', '2']);
  });
});
