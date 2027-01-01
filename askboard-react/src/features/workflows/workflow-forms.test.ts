import { describe, expect, it } from 'vitest';
import { CATALOG } from './workflow-catalog.fixture';
import {
  cardFields,
  columnListText,
  draftFrom,
  hintFor,
  idValue,
  intervalLabel,
  isShown,
  jsonText,
  mappedFields,
  numberValue,
  paletteMatches,
  panelFields,
  parseColumnList,
  placeholderFor,
  presetOf,
  publicationOf,
  retryLabel,
  retrySentence,
  saveBody,
  saveUnpublishes,
  scheduleShort,
  snapshotOf,
  splitHint,
  withValue
} from './workflow-forms';
import { IGraph, makeNode } from './workflow-graph';
import type { IWorkflow } from './workflow-types';

const step = (type: string) => CATALOG.steps.find((item) => item.type === type)!;
const keys = (type: string, config: Record<string, unknown> = {}) =>
  panelFields(step(type), { ...step(type).defaults, ...config }).map((field) => field.key);

function workflow(patch: Partial<IWorkflow> = {}): IWorkflow {
  return {
    id: 1,
    organization_id: 1,
    name: 'Study pipeline',
    description: null,
    status: 'draft',
    paused_reason: null,
    risk: { items: [], required: false, approved: true },
    is_published: false,
    published: false,
    max_retries: 3,
    retry_interval_seconds: 60,
    schedule_cron: null,
    timezone: 'UTC',
    next_run_at: null,
    last_run_at: null,
    last_run_status: null,
    version: 4,
    node_count: 0,
    edge_count: 0,
    created_by: 1,
    created_at: '2026-12-20T10:00:00Z',
    updated_at: '2026-12-20T10:00:00Z',
    settings: {
      timezone: 'UTC',
      on_failure: null,
      max_retries: 3,
      is_published: false,
      overlap_policy: 'skip',
      timeout_seconds: 3600,
      default_node_retries: null,
      retry_interval_seconds: 60,
      auto_disable_after_failures: 0
    },
    updated_by: 1,
    schedule_description: null,
    published_at: null,
    published_by: null,
    published_version: null,
    nodes: [],
    edges: [],
    graph: { workflow_id: 1, version: 4, nodes: [], edges: [] },
    files: [],
    ...patch
  };
}

describe('forms from the catalogue', () => {
  it('shows the API fields for the chosen authentication and method', () => {
    expect(keys('api')).toEqual([
      'url',
      'method',
      'auth_type',
      'headers',
      'query',
      'timeout_seconds',
      'records_path',
      'pagination'
    ]);
    expect(keys('api', { auth_type: 'bearer' })).toContain('bearer_token');
    expect(keys('api', { auth_type: 'api_key' })).toEqual(expect.arrayContaining(['api_key_header', 'api_key']));
    expect(keys('api', { method: 'POST' })).toContain('body');
    expect(keys('api', { pagination: 'cursor' })).toEqual(
      expect.arrayContaining(['cursor_param', 'cursor_path', 'max_pages'])
    );
  });

  it('keeps the Database table on the card and shows the watermark only for Incremental', () => {
    expect(keys('database')).toEqual([
      'connection_id',
      'schema',
      'sql',
      'known_columns',
      'read_mode',
      'watermark_column'
    ]);
    expect(keys('database', { read_mode: 'full' })).not.toContain('watermark_column');
    expect(cardFields(step('database'), step('database').defaults).map((field) => field.key)).toEqual([
      'connection_id',
      'schema',
      'table'
    ]);
  });

  it('shows only the note for Filter and Join, whose controls are on the card', () => {
    expect(keys('filter')).toEqual([]);
    expect(keys('join')).toEqual([]);
    expect(step('filter').note).toBe("Set the field, operator and value on this node's card in the canvas.");
    expect(cardFields(step('join'), { join_type: 'union' }).map((field) => field.key)).toEqual(['join_type']);
    expect(cardFields(step('join'), { join_type: 'left' }).map((field) => field.key)).toEqual([
      'join_type',
      'left_key',
      'right_key'
    ]);
  });

  it('follows Store to Database target and Upsert', () => {
    expect(keys('store_database')).toEqual(['target', 'connection_id', 'schema', 'table', 'write_mode']);
    expect(keys('store_database', { target: 'dataset', write_mode: 'upsert' })).toEqual([
      'target',
      'dataset_id',
      'table',
      'write_mode',
      'primary_key'
    ]);
  });

  it('reads show_when against the current values', () => {
    const field = step('clean_na').fields.find((item) => item.key === 'fill_value')!;
    expect(isShown(field, { action: 'drop' })).toBe(false);
    expect(isShown(field, { action: 'fill_value' })).toBe(true);
  });

  it("changes Visual Transform's help and placeholder with the operation", () => {
    const expression = step('visual_transform').fields.find((item) => item.key === 'expression')!;
    expect(hintFor(expression, { operation: 'filter' })).toBe('Format for Filter: status = Done');
    expect(placeholderFor(expression, { operation: 'filter' })).toBe('status = Done');
    expect(hintFor(expression, { operation: 'aggregate' })).toContain('sum(revenue) as total');
    expect(splitHint('Format for Filter: status = Done')).toEqual({
      lead: 'Format for Filter:',
      code: 'status = Done'
    });
    expect(splitHint('Up to 100 MB.')).toEqual({ lead: 'Up to 100 MB.', code: null });
  });

  it('turns typed text into stored values', () => {
    expect(parseColumnList('order_id, customer_id,, amount ')).toEqual(['order_id', 'customer_id', 'amount']);
    expect(columnListText(['a', 'b'])).toBe('a, b');
    expect(columnListText(null)).toBe('');
    expect(numberValue('')).toBeNull();
    expect(numberValue(' 30 ')).toBe(30);
    expect(numberValue('3x')).toBe('3x');
    expect(idValue('')).toBeNull();
    expect(idValue('12')).toBe(12);
    expect(jsonText({ limit: 50 })).toBe('{\n  "limit": 50\n}');
    expect(jsonText('{ "limit": 50 }')).toBe('{ "limit": 50 }');
  });

  it('lists the Field Mapper rows: stored first, then new columns kept', () => {
    const rows = mappedFields(
      [
        { name: 'b', keep: false, rename: '' },
        { name: 'a', keep: true, rename: 'alpha' }
      ],
      [
        { name: 'a', type: 'int' },
        { name: 'c', type: 'text' }
      ]
    );
    expect(rows).toEqual([
      { name: 'b', keep: false, rename: '' },
      { name: 'a', keep: true, rename: 'alpha' },
      { name: 'c', keep: true, rename: '' }
    ]);
  });

  it('searches the palette by name and description', () => {
    expect(paletteMatches(step('email'), 'ATTACH')).toBe(true);
    expect(paletteMatches(step('email'), 'pandas')).toBe(false);
    expect(paletteMatches(step('python'), 'pandas')).toBe(true);
  });
});

describe('Execution Schedule and retries', () => {
  it('finds the preset of a saved schedule', () => {
    expect(presetOf(null)).toBe('manual');
    expect(presetOf('0  2 * * *')).toBe('0 2 * * *');
    expect(presetOf('5 4 * * *')).toBe('custom');
  });

  it('labels the header button', () => {
    expect(scheduleShort(null)).toBe('Manual');
    expect(scheduleShort('*/15 * * * *')).toBe('Every 15 min');
    expect(scheduleShort('5 * * * *')).toBe('Hourly :05');
    expect(scheduleShort('0 2 * * *')).toBe('Daily 02:00');
    expect(scheduleShort('0 6 * * 1-5')).toBe('Weekdays 06:00');
    expect(scheduleShort('0 6 * * 1')).toBe('Mon 06:00');
    expect(scheduleShort('0 6 1 * *')).toBe('Monthly 1 06:00');
    expect(scheduleShort('every monday')).toBe('Scheduled');
  });

  it('writes the retry sentence', () => {
    expect(retrySentence(3, 60)).toBe(
      'After a failure, it retries up to 3 time(s), 1 minute apart.'
    );
    expect(retrySentence(0, 60)).toBe("After a failure, it won't retry on its own.");
    expect([0, 1, 3].map(retryLabel)).toEqual(['No retries', '1 retry', '3 retries']);
    expect([30, 60, 300, 3600, 7200].map(intervalLabel)).toEqual([
      '30 seconds',
      '1 minute',
      '5 minutes',
      '1 hour',
      '2 hours'
    ]);
    expect(withValue([1, 3], 2)).toEqual([1, 2, 3]);
    expect(withValue([1, 3], 3)).toEqual([1, 3]);
  });
});

describe('Save', () => {
  const graph: IGraph = { nodes: [makeNode(step('api'), 'a', { x: 0, y: 0 })], edges: [] };

  it('sends the version, the graph and the settings without the timezone', () => {
    const draft = { ...draftFrom(workflow()), name: '  Renamed ', description: ' ' };
    const body = saveBody(4, draft, graph);
    expect(body).toMatchObject({
      version: 4,
      name: 'Renamed',
      description: null,
      max_retries: 3,
      retry_interval_seconds: 60
    });
    expect(body.nodes).toBe(graph.nodes);
    expect(body.settings).toEqual({
      overlap_policy: 'skip',
      timeout_seconds: 3600,
      default_node_retries: null,
      auto_disable_after_failures: 0,
      on_failure: null
    });
  });

  it('sees unsaved changes in the graph and in the settings', () => {
    const draft = draftFrom(workflow());
    const empty: IGraph = { nodes: [], edges: [] };
    expect(snapshotOf(draft, empty)).toBe(snapshotOf(draftFrom(workflow()), empty));
    expect(snapshotOf(draft, graph)).not.toBe(snapshotOf(draft, empty));
    expect(snapshotOf({ ...draft, max_retries: 1 }, empty)).not.toBe(snapshotOf(draft, empty));
  });

  it('asks before a save puts a published workflow back in draft', () => {
    const empty: IGraph = { nodes: [], edges: [] };
    const draft = draftFrom(workflow());
    expect(saveUnpublishes(workflow(), draft, draft, empty, graph)).toBe(false);
    const ready = workflow({ status: 'ready', is_published: true });
    expect(saveUnpublishes(ready, draft, { ...draft, name: 'New name' }, empty, empty)).toBe(false);
    expect(saveUnpublishes(ready, draft, draft, empty, graph)).toBe(true);
    expect(saveUnpublishes(ready, draft, { ...draft, max_retries: 0 }, empty, empty)).toBe(true);
  });

  it('words the state pill', () => {
    expect(publicationOf(workflow())).toEqual({ pill: 'DRAFT', text: 'Draft. Nothing runs automatically yet.' });
    expect(publicationOf(workflow({ status: 'ready', is_published: true, schedule_cron: '0 2 * * *' }))).toEqual({
      pill: 'READY',
      text: 'Published. Runs on its schedule.'
    });
    expect(
      publicationOf(
        workflow({ status: 'paused', is_published: true, paused_reason: 'Paused after 3 failed runs in a row.' })
      )
    ).toEqual({ pill: 'PAUSED', text: 'Paused after 3 failed runs in a row.' });
  });
});
