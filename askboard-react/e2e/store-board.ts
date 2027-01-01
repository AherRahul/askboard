/**
 * A small store dashboard for the specs that need real numbers on a board (sharing, TV screens).
 *
 * makeStoreBoard uploads a CSV of three stores in two regions through the Connect Database dialog, then makes
 * a SQL dataset over it, a Bar chart of revenue by store and a published dashboard with a Region filter
 * through the API. removeStoreBoard deletes all of it. Every name carries the caller's stamp, so parallel
 * runs and leftovers from a failed run never clash.
 */
import { Locator, Page } from '@playwright/test';
import { expect, workspaceUrl } from './helpers';

/** Three stores in two regions; four sales each. */
export const STORES = [
  { id: 42, region: 'North', revenue: 120 },
  { id: 57, region: 'South', revenue: 340 },
  { id: 7, region: 'North', revenue: 560 }
];

function storesCsv(): string {
  const lines = ['store_id,store,region,revenue'];
  for (const store of STORES) {
    for (let sale = 0; sale < 4; sale++)
      lines.push(`${store.id},Store ${store.id},${store.region},${store.revenue + sale}`);
  }
  return `${lines.join('\n')}\n`;
}

/** The names one spec's board is made under. */
export interface IStoreNames {
  stamp: number;
  /** the CSV connection; its table is the name in snake case */
  connection: string;
  dataset: string;
  bar: string;
  dashboard: string;
}

/** Names for a spec: `prefix` sets the connection (e.g. "sharing" -> "sharing source 1712..."). */
export function storeNames(prefix: string, stamp = Date.now()): IStoreNames {
  return {
    stamp,
    connection: `${prefix} source ${stamp}`,
    dataset: `Store sales ${stamp}`,
    bar: `Revenue by store ${stamp}`,
    dashboard: `Store board ${stamp}`
  };
}

export interface IStoreBoard {
  dashboardId: number;
  slug: string;
}

type Scope = Page | ReturnType<Page['frameLocator']>;

/** A tile found by its title. */
export const tile = (scope: Scope, title: string): Locator =>
  scope.locator('[data-tile]').filter({ has: scope.getByRole('heading', { name: title, exact: true }) });

/** A store's bar label inside the board's Bar chart. */
export const bar = (scope: Scope, names: IStoreNames, store: number): Locator =>
  tile(scope, names.bar).getByRole('img', { name: 'Bar chart' }).getByText(`Store ${store}`, { exact: true });

export const toast = (page: Page, text: string | RegExp): Locator => page.getByRole('status').filter({ hasText: text });

/** Calls the API from the page: Node can't resolve *.localhost, the browser can, and it holds the cookies. */
export async function apiCall<T>(page: Page, method: string, path: string, body?: unknown): Promise<T> {
  return page.evaluate(
    async ({ method, path, body }) => {
      const refreshed = (await (await fetch('/api/v2/auth/refresh', { method: 'POST' })).json()) as {
        data?: { csrf_token?: string };
      };
      const response = await fetch(path, {
        method,
        headers: { 'X-CSRF-Token': refreshed.data?.csrf_token ?? '', 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body)
      });
      return (await response.json()) as T;
    },
    { method, path, body }
  );
}

/** Makes the board in the signed-in page's workspace. */
export async function makeStoreBoard(page: Page, slug: string, names: IStoreNames): Promise<IStoreBoard> {
  await page.goto(workspaceUrl(slug, '/app/databases'));
  await page.getByRole('button', { name: 'Add source' }).first().click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Search sources').fill('csv');
  await dialog.getByRole('button', { name: 'CSV file' }).click();
  await dialog
    .locator('input[type=file]')
    .setInputFiles({ name: 'store_sales.csv', mimeType: 'text/csv', buffer: Buffer.from(storesCsv()) });
  await dialog.getByLabel('Name', { exact: true }).fill(names.connection);
  await dialog.getByRole('button', { name: 'Connect', exact: true }).click();
  await expect(toast(page, 'Source connected')).toBeVisible();

  const connections = await apiCall<{ data: { id: number; name: string }[] }>(
    page,
    'GET',
    '/api/v2/connections?page_size=100'
  );
  const connectionId = connections.data.find((item) => item.name === names.connection)?.id;
  const table = names.connection.toLowerCase().replace(/\W+/g, '_');
  const dataset = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/datasets', {
    name: names.dataset,
    connection_id: connectionId,
    source_type: 'sql',
    schema_name: null,
    table_name: null,
    sql_text: `SELECT store_id, store, region, revenue FROM ${table}`,
    query_mode: 'direct_query',
    cache_timeout: 0
  });
  expect(dataset.data?.id, JSON.stringify(dataset.error)).toBeTruthy();
  const datasetId = dataset.data?.id ?? 0;

  const chart = await apiCall<{ data?: { id: number }; error?: unknown }>(page, 'POST', '/api/v2/charts', {
    name: names.bar,
    chart_type: 'bar',
    dataset_id: datasetId,
    config: { x: 'store', y: ['revenue'], metricAggregations: { revenue: 'sum' } },
    cache_timeout: -1
  });
  expect(chart.data?.id, JSON.stringify(chart.error)).toBeTruthy();

  const board = await apiCall<{ data?: { id: number; slug: string; version: number }; error?: unknown }>(
    page,
    'POST',
    '/api/v2/dashboards',
    { name: names.dashboard }
  );
  expect(board.data?.id, JSON.stringify(board.error)).toBeTruthy();
  const dashboardId = board.data?.id ?? 0;
  const saved = await apiCall<{ data?: unknown; error?: unknown }>(
    page,
    'PUT',
    `/api/v2/dashboards/${dashboardId}/document`,
    {
      base_version: board.data?.version,
      name: names.dashboard,
      layout_items: [{ kind: 'chart', chart_id: chart.data?.id, x: 0, y: 0, w: 12, h: 6 }],
      filters: [
        { name: 'Region', kind: 'multi_value', ui_type: 'multi-select', dataset_id: datasetId, column: 'region' }
      ],
      publish: true
    }
  );
  expect(saved.data, JSON.stringify(saved.error)).toBeTruthy();
  return { dashboardId, slug: board.data?.slug ?? '' };
}

/** Deletes the board, its dataset and chart (cascade) and the connection, by the stamp in their names. */
export async function removeStoreBoard(page: Page, names: IStoreNames): Promise<void> {
  const boards = await apiCall<{ data?: { id: number }[] }>(
    page,
    'GET',
    `/api/v2/dashboards?q=${names.stamp}&page_size=50`
  );
  for (const item of boards.data ?? []) await apiCall(page, 'DELETE', `/api/v2/dashboards/${item.id}`);
  const datasets = await apiCall<{ data?: { id: number }[] }>(
    page,
    'GET',
    `/api/v2/datasets?q=${names.stamp}&page_size=100`
  );
  for (const item of datasets.data ?? []) await apiCall(page, 'DELETE', `/api/v2/datasets/${item.id}?cascade=true`);
  const connections = await apiCall<{ data?: { id: number; name: string }[] }>(
    page,
    'GET',
    '/api/v2/connections?page_size=100'
  );
  for (const item of (connections.data ?? []).filter((connection) => connection.name === names.connection)) {
    await apiCall(page, 'DELETE', `/api/v2/connections/${item.id}`);
  }
}
