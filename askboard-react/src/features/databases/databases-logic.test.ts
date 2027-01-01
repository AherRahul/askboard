import { describe, expect, it } from 'vitest';
import {
  checkAdvanced,
  Connection,
  ConnectionType,
  countGroups,
  dropZoneHeadline,
  emptyForm,
  filterConnections,
  formatBytes,
  formatCreated,
  formBody,
  pageButtons,
  pageOf,
  pickerGroups,
  requiredFilled,
  showingText,
  testedText,
  timeAgo,
  toCsv,
  typeMap,
  visibleFields,
  wrongExtensionMessage
} from './databases-logic';

function field(name: string, extra: Partial<ConnectionType['fields'][number]> = {}): ConnectionType['fields'][number] {
  return { name, label: name, kind: 'text', required: false, width: 'half', ...extra };
}

function type(db_type: string, kind: string, extra: Partial<ConnectionType> = {}): ConnectionType {
  return {
    db_type,
    label: db_type,
    category: kind === 'file' ? 'Files' : 'Relational databases',
    description: '',
    family: db_type,
    kind,
    icon: 'server',
    default_port: null,
    tls_port: null,
    tls_modes: [],
    tls_default: false,
    shows_tls: false,
    setup: null,
    fields: [],
    extensions: [],
    aliases: [],
    offered: true,
    available: true,
    ...extra
  };
}

const POSTGRES = type('postgres', 'server', {
  label: 'PostgreSQL',
  aliases: ['postgresql'],
  shows_tls: true,
  tls_modes: ['require', 'verify-ca', 'verify-full'],
  fields: [
    field('host', { required: true }),
    field('port', { kind: 'port' }),
    field('database_name'),
    field('username'),
    field('password', { kind: 'secret', width: 'full' })
  ]
});
const SNOWFLAKE = type('snowflake', 'warehouse', {
  label: 'Snowflake',
  fields: [
    field('account', { required: true }),
    field('auth_method', { kind: 'select', required: true, default: 'key_pair' }),
    field('private_key', {
      kind: 'secret_text',
      required: true,
      show_when: { field: 'auth_method', equals: ['key_pair'] }
    }),
    field('password', { kind: 'secret', required: true, show_when: { field: 'auth_method', equals: ['password'] } }),
    field('warehouse', { width: 'third' })
  ]
});
const CSV = type('csv', 'file', { label: 'CSV file', extensions: ['.csv'] });
const SHEETS = type('google_sheets', 'app', {
  label: 'Google Sheets',
  category: 'Apps & spreadsheets',
  available: false
});
const TYPES = typeMap([POSTGRES, SNOWFLAKE, CSV, SHEETS]);

let nextId = 1;
function connection(extra: Partial<Connection>): Connection {
  return {
    id: nextId++,
    name: 'x',
    db_type: 'postgres',
    engine: 'postgresql',
    host: null,
    port: null,
    database_name: null,
    username: null,
    details_hidden: true,
    file_name: null,
    has_password: false,
    last_tested_at: null,
    last_test_status: 'never_tested',
    last_test_error: null,
    read_only_verified: null,
    last_test_warnings: [],
    status: 'untested',
    datasets_count: 0,
    created_at: '2026-12-21T15:33:37.320346Z',
    created_by: 1,
    updated_at: '2026-12-21T15:33:37.320346Z',
    ...extra
  };
}

describe('groups, stats, search and sort', () => {
  const list = [
    connection({
      name: 'demo sales',
      db_type: 'csv',
      engine: 'csv',
      file_name: 'sales.csv',
      created_at: '2026-12-20T10:00:00Z'
    }),
    connection({ name: 'Warehouse', db_type: 'snowflake', engine: 'snowflake', status: 'error', datasets_count: 4 }),
    connection({
      name: 'analytics',
      status: 'connected',
      last_tested_at: '2026-12-21T10:00:00Z',
      created_at: '2026-12-22T10:00:00Z'
    })
  ];

  it('counts the four stat cards: files and apps against everything with a server', () => {
    expect(countGroups(list, TYPES)).toEqual({ all: 3, servers: 2, apps_files: 1, errors: 1 });
  });

  it('filters by chip and searches name, engine label and file name, case-insensitively', () => {
    const names = (search: string, group: 'all' | 'servers' | 'apps_files' | 'errors' = 'all') =>
      filterConnections(list, { search, group, sort: 'name' }, TYPES).map((c) => c.name);
    expect(names('', 'servers')).toEqual(['analytics', 'Warehouse']);
    expect(names('', 'apps_files')).toEqual(['demo sales']);
    expect(names('', 'errors')).toEqual(['Warehouse']);
    expect(names('SALES.CSV')).toEqual(['demo sales']);
    expect(names('postgres')).toEqual(['analytics']);
    expect(names('csv file')).toEqual(['demo sales']);
  });

  it('sorts by name either way, by date, by last test (never tested last) and by datasets', () => {
    const names = (sort: Parameters<typeof filterConnections>[1]['sort']) =>
      filterConnections(list, { search: '', group: 'all', sort }, TYPES).map((c) => c.name);
    expect(names('name')).toEqual(['analytics', 'demo sales', 'Warehouse']);
    expect(names('-name')).toEqual(['Warehouse', 'demo sales', 'analytics']);
    expect(names('-created_at')[0]).toBe('analytics');
    expect(names('created_at')[0]).toBe('demo sales');
    expect(names('-last_tested_at')[0]).toBe('analytics');
    expect(names('-datasets_count')[0]).toBe('Warehouse');
  });
});

describe('paging', () => {
  it('says "{from}-{to} of {total} sources"', () => {
    expect(showingText(pageOf([1], 1, 12), 'en')).toBe('1-1 of 1 sources');
    const items = Array.from({ length: 30 }, (_, i) => i);
    expect(showingText(pageOf(items, 3, 12), 'en')).toBe('25-30 of 30 sources');
    expect(pageOf(items, 9, 12).page).toBe(3);
    expect(showingText(pageOf([], 1, 12), 'en')).toBe('0-0 of 0 sources');
  });

  it('shows every page button up to 7, then the ends and the neighbours', () => {
    expect(pageButtons(1, 3)).toEqual([1, 2, 3]);
    expect(pageButtons(5, 12)).toEqual([1, 'gap', 4, 5, 6, 'gap', 12]);
    expect(pageButtons(1, 12)).toEqual([1, 2, 'gap', 12]);
  });
});

describe('time formats', () => {
  const now = Date.parse('2026-12-22T12:00:00Z');

  it('formats CREATED in the browser locale and zone', () => {
    expect(formatCreated('2026-12-21T15:33:37.320346Z', 'en-GB', 'Asia/Kolkata')).toBe('21 Dec 2026, 21:03');
    expect(formatCreated('2026-11-15T06:27:00Z', 'en-US', 'UTC')).toBe('Nov 15, 2026, 06:27 AM');
  });

  it('says how long ago a test ran', () => {
    expect(testedText(null, now)).toBe('Never tested');
    expect(testedText('2026-12-22T11:59:30Z', now)).toBe('Tested just now');
    expect(timeAgo('2026-12-22T11:59:00Z', now)).toBe('1m ago');
    expect(timeAgo('2026-12-22T09:00:00Z', now)).toBe('3h ago');
    expect(timeAgo('2026-12-10T12:00:00Z', now)).toBe('12d ago');
    expect(timeAgo('2026-10-01T12:00:00Z', now, 'en-GB', 'UTC')).toBe('1 Oct 2026, 12:00');
  });
});

describe('export', () => {
  it('writes a BOM, a header and quoted cells', () => {
    const csv = toCsv([connection({ name: 'Sales, "EU"', db_type: 'csv', file_name: 'eu.csv' })], TYPES);
    expect(csv.startsWith('\uFEFFName,Engine,Status,Datasets,Last checked,Created,File\r\n')).toBe(true);
    expect(csv).toContain('"Sales, ""EU""",CSV file,NOT TESTED,0,,2026-12-21T15:33:37.320346Z,eu.csv\r\n');
  });
});

describe('the picker', () => {
  it('groups offered types by category in order and searches aliases', () => {
    expect(pickerGroups([SHEETS, POSTGRES, CSV], '').map((g) => g.category)).toEqual([
      'Apps & spreadsheets',
      'Relational databases',
      'Files'
    ]);
    expect(pickerGroups([SHEETS, POSTGRES, CSV], 'postgresql').flatMap((g) => g.types.map((t) => t.label))).toEqual([
      'PostgreSQL'
    ]);
    expect(pickerGroups([SHEETS, POSTGRES, CSV, { ...SNOWFLAKE, offered: false }], 'snow')).toEqual([]);
  });
});

describe('files', () => {
  it('builds the drop zone headline with the right article and no doubled "file"', () => {
    expect(dropZoneHeadline('CSV file')).toBe('Drop a CSV file here or browse');
    expect(dropZoneHeadline('Excel file')).toBe('Drop an Excel file here or browse');
    expect(dropZoneHeadline('SQLite')).toBe('Drop a SQLite file here or browse');
  });

  it('formats sizes and extension refusals like the server', () => {
    expect(formatBytes(24 * 1024)).toBe('24 KB');
    expect(formatBytes(1.4 * 1024 * 1024)).toBe('1.4 MB');
    expect(wrongExtensionMessage(['.csv'])).toBe('Choose a .csv file.');
    expect(wrongExtensionMessage(['.sqlite', '.sqlite3', '.db'])).toBe('Choose a .sqlite, .sqlite3 or .db file.');
  });
});

describe('the connector form', () => {
  it('keeps Connect off until Name and every shown required field have a value', () => {
    const form = emptyForm(POSTGRES);
    expect(requiredFilled(POSTGRES, form)).toBe(false);
    form.name = 'Local';
    expect(requiredFilled(POSTGRES, form)).toBe(false);
    form.values.host = 'db.example.com';
    expect(requiredFilled(POSTGRES, form)).toBe(true);
    expect(requiredFilled(CSV, { ...emptyForm(CSV), name: 'x' })).toBe(false);
    expect(requiredFilled(CSV, { ...emptyForm(CSV), name: 'x' }, { hasFile: true })).toBe(true);
  });

  it('switches Snowflake fields with "Sign in with", and a saved secret counts as filled', () => {
    const form = { ...emptyForm(SNOWFLAKE), name: 'Snow' };
    expect(visibleFields(SNOWFLAKE, form.values).map((f) => f.name)).toEqual([
      'account',
      'auth_method',
      'private_key',
      'warehouse'
    ]);
    form.values = { ...form.values, account: 'org-acct', auth_method: 'password' };
    expect(visibleFields(SNOWFLAKE, form.values).map((f) => f.name)).toEqual([
      'account',
      'auth_method',
      'password',
      'warehouse'
    ]);
    expect(requiredFilled(SNOWFLAKE, form)).toBe(false);
    expect(requiredFilled(SNOWFLAKE, form, { secretsSet: ['password'] })).toBe(true);
  });

  it('puts column fields at the top, secrets under secrets, the rest under options; blank secrets stay out', () => {
    const form = { ...emptyForm(POSTGRES), name: ' Local ', tls: true, tlsMode: 'require' };
    form.values = { ...form.values, host: 'db', port: '5434', username: 'dataviz', password: '' };
    const body = formBody(POSTGRES, form);
    expect(body).toMatchObject({
      name: 'Local',
      db_type: 'postgres',
      host: 'db',
      port: '5434',
      database_name: null,
      username: 'dataviz',
      secrets: {},
      tls_enabled: true,
      tls_mode: 'require'
    });
    expect(body.metadata_json).toMatchObject({ expose_in_sqllab: true, chart_cache_timeout: null });
    expect(body.extra_json).toEqual({ metadata_params: {}, engine_params: {}, version: null });
    expect('secure_extra' in body).toBe(false);

    const snow = { ...emptyForm(SNOWFLAKE), name: 'S' };
    snow.values = { ...snow.values, account: 'org-acct', private_key: 'KEY', warehouse: 'WH' };
    expect(formBody(SNOWFLAKE, snow)).toMatchObject({
      options: { account: 'org-acct', auth_method: 'key_pair', warehouse: 'WH' },
      secrets: { private_key: 'KEY' }
    });
  });

  it('checks ADVANCED: whole seconds and JSON objects', () => {
    const form = emptyForm(POSTGRES);
    form.metadata = {
      ...form.metadata,
      chart_cache_timeout: '-1',
      schema_cache_timeout: '-1',
      table_cache_timeout: '1.5'
    };
    form.engineParams = '{"pool_size": 5';
    form.secureExtra = '[]';
    expect(checkAdvanced(form)).toEqual({
      'metadata_json.schema_cache_timeout': 'Enter a whole number of seconds.',
      'metadata_json.table_cache_timeout': 'Enter a whole number of seconds.',
      'extra_json.engine_params': 'Enter valid JSON.',
      secure_extra: 'Enter valid JSON.'
    });
  });
});
