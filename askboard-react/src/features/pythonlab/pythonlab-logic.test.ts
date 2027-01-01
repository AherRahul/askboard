import { describe, expect, it } from 'vitest';
import { figureFrom } from './pythonlab-api';
import {
  aliasPlaceholder,
  aliasProblem,
  codeBytes,
  copiedRowsText,
  datasetNameFrom,
  defaultAlias,
  elapsedText,
  failedText,
  filterTableRows,
  finishedText,
  formatCell,
  formatErrorText,
  formatNumber,
  formatTook,
  IStagedFrame,
  limitsLine,
  lineCountText,
  logLines,
  logText,
  MISSING,
  outputFileName,
  packagesText,
  parsePackages,
  pollDelay,
  queuedText,
  rawText,
  relativeTime,
  rowsRangeText,
  runInputs,
  scriptFileName,
  scriptMeta,
  shapeText,
  sourceLine,
  stagedToast,
  STARTER_SCRIPT,
  starterSql,
  tableCsv,
  tableTsv
} from './pythonlab-logic';

const frame = (alias: string): IStagedFrame => ({
  alias,
  type: 'sql',
  connection_id: 4,
  connection_name: 'demo sales',
  schema: 'demo_sales',
  sql: 'SELECT * FROM demo_sales LIMIT 500',
  row_limit: 10_000,
  columns: ['region', 'revenue']
});

describe('the starter script', () => {
  it('is 12 lines plus the trailing newline', () => {
    const lines = STARTER_SCRIPT.split('\n');
    expect(lines).toHaveLength(13);
    expect(lines[0]).toBe('import pandas as pd');
    expect(lines[11]).toBe('lab.output("summary", df)');
    expect(lines[12]).toBe('');
  });
});

describe('staged DataFrames', () => {
  it('sends the run input fields and nothing kept only in the browser', () => {
    expect(runInputs([frame('sales')])).toEqual([
      {
        alias: 'sales',
        type: 'sql',
        connection_id: 4,
        sql: 'SELECT * FROM demo_sales LIMIT 500',
        schema: 'demo_sales',
        row_limit: 10_000
      }
    ]);
  });

  it('writes the source line and the staging toast', () => {
    expect(sourceLine(frame('sales'))).toBe('demo sales \u00b7 demo_sales');
    expect(sourceLine({ connection_name: 'Orders', schema: null })).toBe('Orders');
    expect(stagedToast('sales')).toBe('Staged as sales (also tables["sales"])');
  });

  it('refuses names Python or the Python editor already uses', () => {
    expect(aliasProblem('sales', [])).toBeNull();
    expect(aliasProblem('2sales', [])).toBe('Start with a letter, then use only letters, digits and underscores.');
    expect(aliasProblem('my-sales', [])).toBe('Start with a letter, then use only letters, digits and underscores.');
    expect(aliasProblem(`a${'b'.repeat(64)}`, [])).toBe('Use at most 64 characters.');
    expect(aliasProblem('class', [])).toBe('class is a Python keyword. Pick another name.');
    expect(aliasProblem('tables', [])).toBe('tables is already defined in the Python editor. Pick another name.');
    expect(aliasProblem('pd', [])).toBe('pd is already defined in the Python editor. Pick another name.');
    expect(aliasProblem('list', [])).toBe('list is a Python built-in name. Pick another name.');
    expect(aliasProblem('sales', ['sales'])).toBe('sales is already staged. Pick another name or edit it below.');
    // Editing a frame keeps its own name.
    expect(aliasProblem('sales', ['sales'], 'sales')).toBeNull();
  });

  it('names an unnamed frame df, then df_2, df_3 (skipping names in use)', () => {
    expect(defaultAlias([])).toBe('df');
    expect(defaultAlias(['sales'])).toBe('df_2');
    expect(defaultAlias(['sales', 'df_3'])).toBe('df_4');
    expect(aliasPlaceholder([])).toBe('e.g. df, orders');
    expect(aliasPlaceholder(['sales'])).toBe('e.g. df_2');
  });

  it('starts a source with a SELECT * of the table', () => {
    expect(starterSql('demo_sales')).toBe('SELECT *\nFROM demo_sales\nLIMIT 1000');
  });
});

describe('number and value formats (4.14)', () => {
  it('groups digits and keeps at most two decimals', () => {
    expect(formatNumber(111625)).toBe('111,625');
    expect(formatNumber(52599.75)).toBe('52,599.75');
    expect(formatNumber(0.6612)).toBe('0.66');
    expect(formatNumber(-0.001)).toBe('0');
    expect(formatNumber(Number.NaN)).toBe(MISSING);
  });

  it('shows missing values as an en dash and timestamps without a zone', () => {
    expect(MISSING).toBe('\u2013');
    expect(formatCell(null)).toBe(MISSING);
    expect(formatCell(undefined)).toBe(MISSING);
    expect(formatCell('NaN', 'float64')).toBe(MISSING);
    expect(formatCell('NaN', 'object')).toBe('NaN');
    expect(formatCell('2025-01-01T00:00:00.000Z', 'datetime64[ns]')).toBe('2025-01-01T00:00:00');
    expect(formatCell('2025-01-01 08:30:00', 'datetime64[ns]')).toBe('2025-01-01T08:30:00');
    expect(formatCell(true)).toBe('true');
    expect(formatCell({ a: 1 })).toBe('{"a":1}');
    expect(formatCell('North America', 'object')).toBe('North America');
  });

  it('copies raw values: full numbers and nothing for missing ones', () => {
    expect(rawText(52599.756)).toBe('52599.756');
    expect(rawText(null)).toBe('');
    expect(rawText(Number.NaN)).toBe('');
  });
});

describe('tables', () => {
  const columns = [
    { name: 'region', type: 'object' },
    { name: 'revenue', type: 'float64' }
  ];
  const rows: unknown[][] = [
    ['North America', 111625],
    ['Europe', 98500.5],
    ['Asia, Pacific', null]
  ];

  it('searches every column, as stored and as shown', () => {
    expect(filterTableRows(rows, columns, 'europe')).toEqual([['Europe', 98500.5]]);
    expect(filterTableRows(rows, columns, '111,625')).toEqual([['North America', 111625]]);
    expect(filterTableRows(rows, columns, '  ')).toBe(rows);
  });

  it('writes the row range with an en dash', () => {
    expect(rowsRangeText(54, 54)).toBe('Rows 1\u201354 of 54');
    expect(rowsRangeText(500, 12000)).toBe('Rows 1\u2013500 of 12,000');
    expect(rowsRangeText(0, 0)).toBe('Rows 0 of 0');
    expect(rowsRangeText(3, 54, true, 54)).toBe('Rows 1\u20133 of 3 (filtered from 54)');
    expect(rowsRangeText(0, 54, true, 54)).toBe('Rows 0 (filtered from 54)');
  });

  it('writes CSV with a BOM and quoting, and TSV for the clipboard', () => {
    expect(tableCsv(columns, rows)).toBe(
      '\ufeffregion,revenue\r\nNorth America,111625\r\nEurope,98500.5\r\n"Asia, Pacific",\r\n'
    );
    expect(tableTsv(columns, rows.slice(0, 1))).toBe('region\trevenue\nNorth America\t111625');
    expect(copiedRowsText(54)).toBe('Copied 54 rows');
    expect(copiedRowsText(1)).toBe('Copied 1 row');
  });

  it('names a dataset and a download after the output', () => {
    expect(datasetNameFrom('revenue_by_region')).toBe('Revenue by region');
    expect(datasetNameFrom('Margin by category')).toBe('Margin by category');
    expect(datasetNameFrom('APAC__sales  q3')).toBe('APAC sales q3');
    expect(outputFileName('revenue_by_region', 'csv')).toBe('revenue_by_region.csv');
    expect(outputFileName('a/b: c?', 'png')).toBe('a b c.png');
    expect(outputFileName('   ', 'txt')).toBe('output.txt');
    expect(shapeText(54, 3)).toBe('54 rows \u2022 3 columns');
    expect(shapeText(1, 1)).toBe('1 row \u2022 1 column');
  });
});

describe('run timing and the run row', () => {
  it('polls every 500 ms for 5 s, then every second', () => {
    expect(pollDelay(0)).toBe(500);
    expect(pollDelay(4_999)).toBe(500);
    expect(pollDelay(5_000)).toBe(1_000);
  });

  it('writes Took and the elapsed seconds', () => {
    expect(formatTook(460)).toBe('460ms');
    expect(formatTook(1_234)).toBe('1.2s');
    expect(formatTook(null)).toBe('0ms');
    expect(elapsedText(6_400)).toBe('6s');
  });

  it('writes the limits line', () => {
    expect(
      limitsLine({ max_timeout_seconds: 10, memory_mb: 512, max_code_bytes: 20_000, max_concurrent_jobs: 5 })
    ).toBe('Time limit 10 s \u00b7 512 MB memory \u00b7 20,000 bytes of code \u00b7 5 runs at a time');
  });

  it('counts code in UTF-8 bytes', () => {
    expect(codeBytes('abc')).toBe(3);
    expect(codeBytes('\u00e9')).toBe(2);
  });

  it('writes the run toasts', () => {
    expect(finishedText(1)).toBe('Run finished: 1 output');
    expect(finishedText(2)).toBe('Run finished: 2 outputs');
    expect(failedText('ValueError')).toBe('Run failed: ValueError');
    expect(failedText(null)).toBe('Run failed: Error');
    expect(queuedText(5)).toBe('5 runs are already going in this workspace. This one will start when one finishes.');
  });
});

describe('the execution log', () => {
  it('prefixes stderr, tones [system] lines and ends a failed run with [ERROR]', () => {
    const lines = logLines(
      [
        { stream: 'stdout', text: "[system] Loaded table 'sales' (500 rows)" },
        { stream: 'stdout', text: 'hello' },
        { stream: 'stderr', text: 'Traceback (most recent call last):' }
      ],
      { errorMessage: 'ValueError: no rows for this region (line 2)' }
    );
    expect(lines).toEqual([
      { text: "[system] Loaded table 'sales' (500 rows)", tone: 'system' },
      { text: 'hello', tone: 'stdout' },
      { text: '[STDERR] Traceback (most recent call last):', tone: 'stderr' },
      { text: '[ERROR] ValueError: no rows for this region (line 2)', tone: 'error' }
    ]);
    expect(logText(lines.slice(0, 2))).toBe("[system] Loaded table 'sales' (500 rows)\nhello");
  });

  it('notes a cut log', () => {
    expect(logLines([], { truncated: true, maxLogBytes: 20_000 })).toEqual([
      { text: '[system] Output truncated at 20,000 bytes.', tone: 'system' }
    ]);
    expect(lineCountText(8)).toBe('8 lines');
    expect(lineCountText(1)).toBe('1 line');
  });
});

describe('scripts and formats', () => {
  it('names the exported file in snake case', () => {
    expect(scriptFileName('Python 1')).toBe('python_1.py');
    expect(scriptFileName('Daily Revenue: Transformation!')).toBe('daily_revenue_transformation.py');
    expect(scriptFileName('***')).toBe('script.py');
  });

  it('words a Format refusal', () => {
    expect(formatErrorText('invalid syntax', 3)).toBe('Format needs valid Python: invalid syntax (line 3).');
    expect(formatErrorText('Line 3: invalid syntax.')).toBe('Format needs valid Python: invalid syntax.');
  });

  it('writes a saved script meta line', () => {
    const now = Date.parse('2026-12-25T12:00:00Z');
    expect(relativeTime('2026-12-25T11:59:30Z', now)).toBe('just now');
    expect(relativeTime('2026-12-25T11:55:00Z', now)).toBe('5 minutes ago');
    expect(relativeTime('2026-12-25T10:00:00Z', now)).toBe('2 hours ago');
    expect(relativeTime('2026-12-22T12:00:00Z', now)).toBe('3 days ago');
    expect(relativeTime('not a date', now)).toBeNull();
    expect(scriptMeta(3, '2026-12-25T11:55:00Z', 'Kestrel Admin', now)).toBe(
      'v3 \u00b7 updated 5 minutes ago by Kestrel Admin'
    );
    expect(scriptMeta(1, null, null, now)).toBe('v1');
  });
});

describe('environments', () => {
  it('reads one name==version per line', () => {
    expect(parsePackages('pandas==2.2.3\n\n  polars==1.9.0 \n')).toEqual({
      packages: ['pandas==2.2.3', 'polars==1.9.0'],
      problem: null
    });
    expect(parsePackages('requests').problem).toBe(
      'Write each package as name==version, one per line. "requests" isn\'t.'
    );
    expect(parsePackages('scikit-learn[all]==1.5.2').problem).toBeNull();
    expect(packagesText(0)).toBe('Base packages');
    expect(packagesText(1)).toBe('1 package');
  });
});

describe('the Plotly figure of a download', () => {
  it('reads the figure block of the HTML page, or plain JSON', () => {
    const page =
      '<html><script src="x"></script><script type="application/json" id="figure">' +
      '{"data":[{"type":"bar","name":"a\\u003cb"}],"layout":{}}</script></html>';
    expect(figureFrom(page)).toEqual({ data: [{ type: 'bar', name: 'a<b' }], layout: {} });
    expect(figureFrom('{"data":[]}')).toEqual({ data: [] });
  });
});
