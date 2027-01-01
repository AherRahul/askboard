/**
 * A board in another currency: the switcher's pick goes with the tile data and filter-option calls, a converted
 * tile is written in its reply's currency, and its footer says so (with the currencies that had no rate).
 */
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '../../shared/ui/overlays';
import { CurrencySwitcher } from './currency-switcher';
import { DashboardBoard } from './dashboard-board';
import type { DashboardFilter, DataIn, DataReply, Tile, TileData } from './dashboards-api';
import type { OptionsFetcher } from './filter-bar';
import { DEFAULT_THEME } from './themes';
import { ITileModel, TileFrame } from './tile';

// A table tile of revenue by region, set to show US dollars.
const MONEY = {
  queryMode: 'aggregate',
  dimensions: ['region'],
  y: ['revenue'],
  yFormat: 'currency',
  currencyCode: 'USD'
};
// The tile's chart is a lazy import: load it once up front, so no test waits on the first draw.
const LOAD = { timeout: 15000 };
beforeAll(async () => {
  await import('../charts/renderers/chart-view');
}, 60_000);

const tile = {
  key: 'revenue',
  tab: null,
  x: 0,
  y: 0,
  w: 6,
  h: 4,
  kind: 'chart',
  chart_id: 7,
  title: 'Revenue by region',
  description: null,
  chart_type: 'table',
  dataset_id: 3,
  config: MONEY,
  meta: {},
  forbidden: false,
  missing: false
} as unknown as Tile;

const model: ITileModel = {
  key: 'revenue',
  kind: 'chart',
  title: 'Revenue by region',
  description: null,
  chartType: 'table',
  config: MONEY,
  meta: {},
  chartId: 7,
  datasetId: 3,
  missing: false,
  forbidden: false
};

function tileData(extra: Partial<TileData> = {}): TileData {
  return {
    key: 'revenue',
    chart_id: 7,
    tab: null,
    dataset_id: 3,
    chart_type: 'table',
    status: 'ok',
    columns: ['region', 'revenue'],
    rows: [
      { region: 'Europe', revenue: 877530 },
      { region: 'Africa', revenue: 486810 }
    ],
    metricFormats: {},
    row_count: 2,
    truncated: false,
    cached: false,
    filtered: false,
    error: null,
    ...extra
  } as TileData;
}

const FX = {
  to: 'EUR',
  from: ['USD', 'GBP'],
  per_row: true,
  mode: 'row_date',
  as_of: '2026-12-01',
  missing: ['GBP'],
  note: "Converted from each row's currency to EUR at each month's average rate. No rate for GBP, so those amounts are empty."
};

describe('a converted tile', () => {
  it("writes the amounts in the reply's currency and says so in its footer", async () => {
    render(
      <TooltipProvider>
        <TileFrame
          tile={model}
          state={{ data: tileData({ currency: 'EUR', fx: FX }), loading: false, refreshing: false }}
          palette={DEFAULT_THEME.series}
          locale="en-IN"
          currency="INR"
          now={Date.now()}
        />
      </TooltipProvider>
    );
    expect(await screen.findByText('€877,530', {}, LOAD)).toBeInTheDocument();
    expect(screen.getByText('In EUR, no rate for GBP')).toBeInTheDocument();
    // the whole note is the tag's name; ChartView's own note stays off in a tile
    expect(screen.getByLabelText(FX.note)).toBeInTheDocument();
    expect(screen.queryByText(/Converted from/)).not.toBeInTheDocument();
    // no "Updated" time (as on a public link): the tag is the footer's first word, with no dot before it
    expect(screen.queryByText('·')).not.toBeInTheDocument();
  });

  it('puts a dot between the updated time and the tag', async () => {
    const summary = { computed_at: new Date().toISOString() };
    render(
      <TooltipProvider>
        <TileFrame
          tile={model}
          state={{
            data: tileData({ currency: 'EUR', fx: FX, summary } as Partial<TileData>),
            loading: false,
            refreshing: false
          }}
          palette={DEFAULT_THEME.series}
          locale="en-IN"
          currency="INR"
          now={Date.now()}
        />
      </TooltipProvider>
    );
    expect(await screen.findByText('Updated just now', {}, LOAD)).toBeInTheDocument();
    expect(screen.getByText('·')).toBeInTheDocument();
  });

  it('writes an unconverted tile as before, with no tag', async () => {
    render(
      <TooltipProvider>
        <TileFrame
          tile={model}
          state={{ data: tileData(), loading: false, refreshing: false }}
          palette={DEFAULT_THEME.series}
          locale="en-IN"
          currency="INR"
          now={Date.now()}
        />
      </TooltipProvider>
    );
    expect(await screen.findByText('$877,530', {}, LOAD)).toBeInTheDocument();
    expect(screen.queryByText(/^In /)).not.toBeInTheDocument();
  });
});

describe('the board sends the pick', () => {
  const filter = {
    key: 'region',
    name: 'Region',
    kind: 'multi_value',
    column: 'region',
    hidden: false,
    locked: false,
    editable: true,
    targets: []
  } as unknown as DashboardFilter;

  function board(
    amountsIn: string | null,
    fetcher: (body: DataIn) => Promise<DataReply>,
    fetchOptions: OptionsFetcher = vi.fn()
  ) {
    return (
      <TooltipProvider>
        <DashboardBoard
          tiles={[tile]}
          tab={null}
          filters={[filter]}
          theme={DEFAULT_THEME}
          state={{ filters: {}, cross: [] }}
          onState={vi.fn()}
          fetcher={fetcher}
          fetchOptions={fetchOptions}
          documentKey="1:1"
          tz="UTC"
          rights={{ refresh: false, openChart: false }}
          amountsIn={amountsIn}
        />
      </TooltipProvider>
    );
  }

  it('sends the currency with the tile data only when one was picked, and reloads on a new pick', async () => {
    const fetcher = vi.fn(async (body: DataIn) => ({
      tiles: [tileData({ currency: body.currency ?? null })],
      ignored_filters: []
    })) as unknown as (body: DataIn) => Promise<DataReply>;
    const { rerender } = render(board(null, fetcher));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    expect(vi.mocked(fetcher).mock.calls[0][0]).not.toHaveProperty('currency');

    rerender(board('EUR', fetcher));
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    expect(vi.mocked(fetcher).mock.calls[1][0]).toMatchObject({ currency: 'EUR', tile_keys: ['revenue'] });
    expect(await screen.findByText('€877,530', {}, LOAD)).toBeInTheDocument();
  });

  it('asks for filter options in the same currency', async () => {
    const fetcher = vi.fn(async () => ({ tiles: [tileData()], ignored_filters: [] })) as unknown as (
      body: DataIn
    ) => Promise<DataReply>;
    const fetchOptions = vi.fn<OptionsFetcher>(async () => ({ options: [], total: 0, truncated: false }));
    render(board('EUR', fetcher, fetchOptions));
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Region/ }));
    });
    await waitFor(() => expect(fetchOptions).toHaveBeenCalled());
    expect(fetchOptions.mock.calls[0][0]).toBe('region');
    expect(fetchOptions.mock.calls[0][1]).toMatchObject({ currency: 'EUR' });
  });
});

describe('the switcher', () => {
  it('lists the choices and picks one', async () => {
    const onPick = vi.fn();
    render(
      <TooltipProvider>
        <CurrencySwitcher
          choices={[
            { code: 'INR', name: 'Indian Rupee' },
            { code: 'USD', name: 'US Dollar' },
            { code: 'EUR', name: 'Euro' }
          ]}
          value="INR"
          onPick={onPick}
        />
      </TooltipProvider>
    );
    const trigger = screen.getByRole('button', { name: 'Show amounts in: INR' });
    fireEvent.keyDown(trigger, { key: 'Enter' });
    fireEvent.click(await screen.findByRole('menuitem', { name: /EUR/ }));
    expect(onPick).toHaveBeenCalledWith('EUR');
  });
});
