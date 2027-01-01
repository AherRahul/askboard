import { describe, expect, it } from 'vitest';
import {
  addTab,
  cellText,
  closeTab,
  collapseSql,
  columnWidth,
  completionContext,
  DEFAULT_SQL,
  dtypeFamily,
  executionLog,
  fileName,
  fillWidths,
  filterRows,
  formatDuration,
  historyBadge,
  IDLE_RUN,
  initialState,
  isUntouched,
  lastRunLabel,
  MAX_TABS,
  nextTitle,
  pageLimitNote,
  parseStored,
  pollDelay,
  previewSql,
  quoteName,
  resolveTable,
  rowsRange,
  selectStar,
  sortRows,
  tableRef,
  tablesInSql,
  toCsv,
  typeFamily,
  updateTab
} from './sqllab-logic';

describe('SQL editor tabs', () => {
  it('starts with one "Query 1" holding the default SQL', () => {
    const state = initialState(4);
    expect(state.tabs).toHaveLength(1);
    expect(state.tabs[0]).toMatchObject({ title: 'Query 1', sql: DEFAULT_SQL, connectionId: 4 });
    expect(state.activeId).toBe(state.tabs[0].id);
    expect(state.panelHeight).toBeNull();
  });

  it('names a new tab one more than the highest "Query n" open', () => {
    expect(nextTitle([{ title: 'Query 1' }, { title: 'Query 3' }, { title: 'Monthly revenue' }])).toBe('Query 4');
    expect(nextTitle([{ title: 'Monthly revenue' }])).toBe('Query 1');
  });

  it('selects a new tab, and past 20 the oldest tab that is not active makes room', () => {
    let state = initialState();
    for (let count = 1; count < MAX_TABS; count++) state = addTab(state);
    expect(state.tabs).toHaveLength(MAX_TABS);
    expect(state.activeId).toBe(state.tabs[MAX_TABS - 1].id);

    state = addTab(state);
    expect(state.tabs).toHaveLength(MAX_TABS);
    expect(state.tabs[0].title).toBe('Query 2');
    expect(state.tabs[MAX_TABS - 1].title).toBe('Query 21');
    expect(state.activeId).toBe(state.tabs[MAX_TABS - 1].id);
  });

  it('closing a tab selects its left neighbour; closing the last opens a fresh "Query 1"', () => {
    let state = addTab(addTab(initialState(2)));
    const [first, second, third] = state.tabs;
    state = { ...state, activeId: second.id };

    state = closeTab(state, second.id);
    expect(state.tabs.map((tab) => tab.id)).toEqual([first.id, third.id]);
    expect(state.activeId).toBe(first.id);

    state = closeTab(state, first.id);
    expect(state.activeId).toBe(third.id);

    state = updateTab(state, third.id, { schema: 'main' });
    state = closeTab(state, third.id);
    expect(state.tabs).toHaveLength(1);
    expect(state.tabs[0]).toMatchObject({ title: 'Query 1', sql: DEFAULT_SQL, schema: 'main' });
    expect(state.tabs[0].id).not.toBe(third.id);
  });

  it('closing an unknown tab changes nothing', () => {
    const state = initialState();
    expect(closeTab(state, 'missing')).toBe(state);
  });

  it('reads stored tabs back, dropping junk and filling gaps', () => {
    expect(parseStored(null)).toBeNull();
    expect(parseStored('not json')).toBeNull();
    expect(parseStored('{"tabs":[]}')).toBeNull();
    expect(parseStored('{"tabs":[{"id":1}]}')).toBeNull();

    const stored = parseStored(
      JSON.stringify({
        tabs: [
          {
            id: 'a',
            title: 'Query 1',
            sql: 'SELECT 1',
            connectionId: 3,
            extra: true,
            cursor: { lineNumber: 2, column: 5 }
          },
          { id: 'b', title: 'Query 2', sql: 'SELECT 2', connectionId: 'x', cursor: { lineNumber: 'bad' } }
        ],
        activeId: 'gone',
        panelHeight: -4
      })
    );
    expect(stored).not.toBeNull();
    expect(stored?.activeId).toBe('a');
    expect(stored?.panelHeight).toBeNull();
    expect(stored?.tabs[0]).toEqual({
      id: 'a',
      title: 'Query 1',
      sql: 'SELECT 1',
      connectionId: 3,
      schema: null,
      savedQueryId: null,
      lastRunAt: null,
      lastJobId: null,
      cursor: { lineNumber: 2, column: 5 }
    });
    expect(stored?.tabs[1]).toMatchObject({ connectionId: null, cursor: null });
  });

  it('treats an empty tab or the untouched default SQL as free to reuse', () => {
    expect(isUntouched('')).toBe(true);
    expect(isUntouched(`  ${DEFAULT_SQL}\n`)).toBe(true);
    expect(isUntouched('SELECT 2')).toBe(false);
  });
});

describe('SQL editor formats', () => {
  it('polls every 500 ms, then 1 s after 5 s, then 2 s after 30 s', () => {
    expect(pollDelay(0)).toBe(500);
    expect(pollDelay(4_999)).toBe(500);
    expect(pollDelay(5_000)).toBe(1_000);
    expect(pollDelay(29_999)).toBe(1_000);
    expect(pollDelay(30_000)).toBe(2_000);
  });

  it('shows durations as ms under a second and seconds above', () => {
    expect(formatDuration(95)).toBe('95ms');
    expect(formatDuration(2_400)).toBe('2.4s');
    expect(formatDuration(null)).toBe('0ms');
    expect(formatDuration(-3)).toBe('0ms');
  });

  it('counts the rows on a page with an en dash', () => {
    expect(rowsRange(0, 54)).toBe('Rows 1\u201354');
    expect(rowsRange(500, 54)).toBe('Rows 501\u2013554');
    expect(rowsRange(0, 0)).toBe('Rows 0');
  });

  it('says how long ago a tab last ran', () => {
    const now = Date.parse('2026-12-22T10:00:00Z');
    expect(lastRunLabel(null, now)).toBeNull();
    expect(lastRunLabel('garbage', now)).toBeNull();
    expect(lastRunLabel('2026-12-22T09:59:40Z', now)).toBe('Last run just now');
    expect(lastRunLabel('2026-12-22T09:59:00Z', now)).toBe('Last run 1 minute ago');
    expect(lastRunLabel('2026-12-22T09:55:00Z', now)).toBe('Last run 5 minutes ago');
    expect(lastRunLabel('2026-12-22T08:00:00Z', now)).toBe('Last run 2 hours ago');
    expect(lastRunLabel('2026-12-21T10:00:00Z', now)).toBe('Last run 1 day ago');
  });

  it('puts SQL on one line and cuts the preview at 96 characters', () => {
    expect(collapseSql('SELECT a,\n\t  b\nFROM t  ')).toBe('SELECT a, b FROM t');
    const long = `SELECT ${'x, '.repeat(60)}y FROM t`;
    const preview = previewSql(long);
    expect(preview).toHaveLength(99);
    expect(preview.endsWith('...')).toBe(true);
    expect(previewSql('SELECT 1')).toBe('SELECT 1');
  });
});

describe('type badges', () => {
  it('groups database types into families', () => {
    expect(typeFamily('BIGINT')).toBe('number');
    expect(typeFamily('int4')).toBe('number');
    expect(typeFamily('DOUBLE')).toBe('number');
    expect(typeFamily('numeric(10,2)')).toBe('number');
    expect(typeFamily('character varying')).toBe('text');
    expect(typeFamily('VARCHAR')).toBe('text');
    expect(typeFamily('UUID')).toBe('text');
    expect(typeFamily('DATE')).toBe('time');
    expect(typeFamily('TIMESTAMP WITH TIME ZONE')).toBe('time');
    expect(typeFamily('BOOLEAN')).toBe('bool');
    expect(typeFamily('JSON')).toBe('other');
  });

  it('groups pandas dtypes; text comes back as object and shows "?"', () => {
    expect(dtypeFamily('int64')).toBe('number');
    expect(dtypeFamily('float64')).toBe('number');
    expect(dtypeFamily('datetime64[ns]')).toBe('time');
    expect(dtypeFamily('bool')).toBe('bool');
    expect(dtypeFamily('object')).toBe('other');
  });
});

describe('results grid', () => {
  const columns = [
    { name: 'region', type: 'object' },
    { name: 'units', type: 'int64' }
  ];

  it('prints values as the grid shows them', () => {
    expect(cellText(null)).toBe('NULL');
    expect(cellText(undefined)).toBe('NULL');
    expect(cellText(3.5)).toBe('3.5');
    expect(cellText(true)).toBe('true');
    expect(cellText({ a: 1 })).toBe('{"a":1}');
  });

  it('filters rows on any column, case-insensitive', () => {
    const rows = [
      { region: 'North', units: 10 },
      { region: 'South', units: 4 }
    ];
    expect(filterRows(rows, columns, 'NOR')).toEqual([rows[0]]);
    expect(filterRows(rows, columns, '4')).toEqual([rows[1]]);
    expect(filterRows(rows, columns, '  ')).toBe(rows);
  });

  it('sorts numbers by value and text naturally, nulls last both ways', () => {
    const rows = [{ v: 2 }, { v: null }, { v: 10 }, { v: 1 }];
    expect(sortRows(rows, 'v', 'asc').map((row) => row.v)).toEqual([1, 2, 10, null]);
    expect(sortRows(rows, 'v', 'desc').map((row) => row.v)).toEqual([10, 2, 1, null]);
    expect(sortRows([{ v: 'a10' }, { v: 'a2' }], 'v', 'asc').map((row) => row.v)).toEqual(['a2', 'a10']);
  });

  it('starts columns between 80 and 400 px wide', () => {
    expect(columnWidth({ name: 'id', type: 'int64' }, [{ id: 1 }])).toBe(80);
    expect(columnWidth({ name: 'note', type: 'object' }, [{ note: 'x'.repeat(500) }])).toBe(400);
  });

  it('writes CSV with a BOM, CRLF and quoted fields', () => {
    const csv = toCsv(
      [
        { name: 'a', type: 'object' },
        { name: 'b', type: 'int64' }
      ],
      [
        { a: 'x,y', b: null },
        { a: 'say "hi"', b: 3 }
      ]
    );
    expect(csv).toBe('\ufeffa,b\r\n"x,y",\r\n"say ""hi""",3\r\n');
  });

  it('makes a safe file name from a tab title', () => {
    expect(fileName('Q1: sales/region?', 'csv')).toBe('Q1 sales region.csv');
    expect(fileName('***', 'sql')).toBe('query.sql');
  });
});

describe('ready-made SQL', () => {
  it('quotes a name only when the engine needs it', () => {
    expect(quoteName('demo_sales', 'postgresql')).toBe('demo_sales');
    expect(quoteName('Demo', 'postgresql')).toBe('"Demo"');
    expect(quoteName('order', 'postgresql')).toBe('"order"');
    expect(quoteName('Sales', 'duckdb')).toBe('Sales');
    expect(quoteName('my table', 'mysql')).toBe('`my table`');
    expect(quoteName('my table', 'mssql')).toBe('[my table]');
    expect(quoteName('SALES', 'snowflake')).toBe('SALES');
    expect(quoteName('sales', 'snowflake')).toBe('"sales"');
  });

  it('adds the schema only when it is not the default one', () => {
    expect(tableRef('orders', 'sales', 'public', 'postgresql')).toBe('sales.orders');
    expect(tableRef('orders', 'public', 'public', 'postgresql')).toBe('orders');
    expect(tableRef('orders', 'sales', null, 'postgresql')).toBe('orders');
  });

  it("limits a preview to 100 rows in each engine's words", () => {
    expect(selectStar('orders', 'postgresql')).toBe('SELECT * FROM orders LIMIT 100');
    expect(selectStar('orders', 'mssql')).toBe('SELECT TOP 100 * FROM orders');
    expect(selectStar('orders', 'oracle')).toBe('SELECT * FROM orders FETCH FIRST 100 ROWS ONLY');
  });
});

describe('run states', () => {
  it('writes the execution log in order', () => {
    const run = {
      ...IDLE_RUN,
      status: 'success' as const,
      connectionId: 12,
      schema: 'main',
      rows: [{}, {}],
      durationMs: 95
    };
    expect(executionLog(run)).toEqual([
      'Status: success',
      'Source: 12',
      'Schema: main',
      'Rows: 2',
      'Message: Returned 2 rows in 95 ms'
    ]);
    expect(executionLog(IDLE_RUN)[4]).toBe('Message: Run a query to see its log.');
    expect(executionLog({ ...IDLE_RUN, status: 'error', error: 'boom' })[4]).toBe('Message: boom');
  });

  it('notes when the workspace limit makes pages smaller', () => {
    const rows = Array.from({ length: 100 }, () => ({}));
    expect(pageLimitNote({ ...IDLE_RUN, limited: true, rows })).toBe(
      'Pages are limited to 100 rows by your workspace.'
    );
    expect(pageLimitNote({ ...IDLE_RUN, limited: false, rows })).toBeNull();
  });

  it('labels history rows', () => {
    expect(historyBadge('success')).toEqual({ label: 'SUCCESS', tone: 'good' });
    expect(historyBadge('rejected')).toEqual({ label: 'REFUSED', tone: 'bad' });
    expect(historyBadge('failed')).toEqual({ label: 'FAILED', tone: 'bad' });
    expect(historyBadge('running')).toEqual({ label: 'RUNNING', tone: 'busy' });
    expect(historyBadge('stopped')).toEqual({ label: 'STOPPED', tone: 'muted' });
  });
});

describe('autocomplete', () => {
  it('offers only a table\'s columns after "table."', () => {
    expect(completionContext('SELECT o.')).toEqual({ kind: 'columns', table: 'o' });
    expect(completionContext('SELECT o.na')).toEqual({ kind: 'columns', table: 'o' });
    expect(completionContext('SELECT "My Table".')).toEqual({ kind: 'columns', table: 'My Table' });
    expect(completionContext('SELECT na')).toEqual({ kind: 'all' });
  });

  it('finds the tables after FROM and JOIN with their aliases', () => {
    const sql = 'SELECT * FROM public.orders o JOIN customers AS c ON c.id = o.customer_id WHERE 1 = 1';
    expect(tablesInSql(sql)).toEqual([
      { table: 'orders', alias: 'o' },
      { table: 'customers', alias: 'c' }
    ]);
    expect(tablesInSql('SELECT * FROM orders WHERE x = 1')).toEqual([{ table: 'orders', alias: null }]);
    expect(tablesInSql('SELECT * FROM orders LIMIT 5')).toEqual([{ table: 'orders', alias: null }]);
  });

  it('resolves an alias to its table', () => {
    const sql = 'SELECT * FROM orders o';
    expect(resolveTable('o', sql)).toBe('orders');
    expect(resolveTable('O', sql)).toBe('orders');
    expect(resolveTable('orders', sql)).toBe('orders');
  });
});

describe('grid widths', () => {
  it('stretches narrow columns to one shared width', () => {
    expect(fillWidths([100, 100, 100, 100], [false, false, false, false], 1000)).toEqual([250, 250, 250, 250]);
  });

  it('lets a column wider than the share keep its width', () => {
    expect(fillWidths([600, 100, 100], [false, false, false], 1000)).toEqual([600, 200, 200]);
  });

  it('keeps dragged widths and changes nothing when the columns are already wider', () => {
    expect(fillWidths([300, 100, 100], [true, false, false], 1000)).toEqual([300, 350, 350]);
    expect(fillWidths([500, 600], [false, false], 1000)).toEqual([500, 600]);
    expect(fillWidths([100, 100], [true, true], 1000)).toEqual([100, 100]);
  });
});
