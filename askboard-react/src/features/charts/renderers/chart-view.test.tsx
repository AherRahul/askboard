/** ChartView's React parts: the table, the pivot, the not-yet-drawn fallback, and the CUSTOMIZE tab. */
import { fireEvent, render, screen, within } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { currencyOptionsOf } from '../currency-options';
import CustomizeTab from '../customize-tab';
import ChartView, { isDrawn } from './chart-view';
import { DataTable, ScreenReaderTable } from './data-table';

const reply = {
  columns: ['region', 'revenue'],
  rows: [
    { region: 'Europe', revenue: 877530 },
    { region: 'Latin America', revenue: 585810 },
    { region: 'Africa', revenue: 486810 },
    { region: 'North America', revenue: 973230 },
    { region: 'Asia Pacific', revenue: 779190 },
    { region: 'Middle East', revenue: 486810 }
  ]
};
const tableConfig = {
  queryMode: 'aggregate',
  dimensions: ['region'],
  y: ['revenue'],
  showSummaryRow: true,
  tablePageSize: 25
};

describe('DataTable', () => {
  it('lists the rows with a total, a row count and a search box', () => {
    render(<DataTable reply={reply} config={tableConfig} />);
    expect(screen.getByPlaceholderText('Search rows...')).toBeInTheDocument();
    expect(screen.getByText('6 rows')).toBeInTheDocument();
    const total = screen.getByText('Total').closest('tr') as HTMLElement;
    expect(within(total).getByText('4,189,380')).toBeInTheDocument();
  });

  it('sorts by a header and searches the rows', () => {
    render(<DataTable reply={reply} config={tableConfig} />);
    fireEvent.click(screen.getByRole('button', { name: /revenue/ }));
    fireEvent.click(screen.getByRole('button', { name: /revenue/ }));
    const firstRow = screen.getAllByRole('row')[1];
    expect(within(firstRow).getByText('North America')).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: /revenue/ })).toHaveAttribute('aria-sort', 'descending');
    fireEvent.change(screen.getByPlaceholderText('Search rows...'), { target: { value: 'america' } });
    expect(screen.getByText('2 rows')).toBeInTheDocument();
  });
});

describe('ScreenReaderTable', () => {
  it('hides the table inside an sr-only box, not on the table itself', () => {
    // A table box ignores height: 1px and overflow: hidden, so an sr-only table stretched the chat scroller.
    render(<ScreenReaderTable reply={reply} config={tableConfig} caption="Bar data" />);
    const table = screen.getByRole('table', { name: 'Bar data' });
    expect(table).not.toHaveClass('sr-only');
    expect(table.parentElement).toHaveClass('sr-only');
    expect(within(table).getAllByRole('row')).toHaveLength(7);
  });
});

describe('ChartView', () => {
  it('knows which types it draws', () => {
    expect(isDrawn('bar')).toBe(true);
    expect(isDrawn('geo')).toBe(true);
    expect(isDrawn('waffle')).toBe(true);
    expect(isDrawn('control')).toBe(true);
    expect(isDrawn('not_a_type')).toBe(false);
  });

  it('shows the data of a type it has no drawing for, with a note', () => {
    render(<ChartView chartType="not_a_type" reply={reply} config={{ x: 'region', y: ['revenue'] }} />);
    expect(screen.getByText("not_a_type charts aren't drawn in this version. Here is the data.")).toBeInTheDocument();
    expect(screen.getByText('Latin America')).toBeInTheDocument();
  });

  it('draws a pivot with its title above it', () => {
    render(
      <ChartView
        chartType="pivot"
        reply={reply}
        config={{ pivotRows: ['region'], y: ['revenue'], title: 'Revenue by region' }}
      />
    );
    expect(screen.getByRole('heading', { name: 'Revenue by region' })).toBeInTheDocument();
    const rows = screen.getAllByRole('row');
    expect(within(rows[1]).getByText('Africa')).toBeInTheDocument();
    expect(within(rows[rows.length - 1]).getByText('4,189,380')).toBeInTheDocument();
  });

  it('draws a Big Number without a trend as plain text', () => {
    render(
      <ChartView
        chartType="big_number"
        reply={{ columns: ['revenue'], rows: [{ revenue: 973230 }] }}
        config={{ y: ['revenue'] }}
      />
    );
    expect(screen.getByText('973.2K')).toBeInTheDocument();
    expect(screen.getByText('revenue')).toBeInTheDocument();
  });

  const converted = {
    ...reply,
    currency: 'EUR',
    fx: {
      to: 'EUR',
      from: ['USD', 'GBP'],
      per_row: true,
      mode: 'row_date',
      as_of: '2026-12-01',
      missing: ['GBP'],
      note: "Converted from each row's currency to EUR at each month's average rate."
    }
  };
  const money = { ...tableConfig, yFormat: 'currency', currencyCode: 'USD' };

  it("writes a converted reply in its own currency, over the chart's and the workspace's, with the note", () => {
    render(<ChartView chartType="table" reply={converted} config={money} locale="en-IN" currency="INR" />);
    // euros, grouped in threes even in an en-IN workspace
    expect(screen.getByText('€877,530')).toBeInTheDocument();
    expect(screen.getByText('€4,189,380')).toBeInTheDocument();
    expect(screen.queryByText('$877,530')).not.toBeInTheDocument();
    expect(
      screen.getByText("Converted from each row's currency to EUR at each month's average rate.")
    ).toBeInTheDocument();
    expect(screen.getByText('No exchange rate for GBP, so amounts in GBP are left empty.')).toBeInTheDocument();
  });

  it('writes an unconverted reply as before, and leaves the note to a tile that shows its own', () => {
    const { unmount } = render(
      <ChartView chartType="table" reply={{ ...reply, currency: null, fx: null }} config={money} locale="en-IN" />
    );
    expect(screen.getByText('$877,530')).toBeInTheDocument();
    expect(screen.queryByText(/Converted from/)).not.toBeInTheDocument();
    unmount();
    render(<ChartView chartType="table" reply={converted} config={money} fxNote={false} />);
    expect(screen.getByText('€877,530')).toBeInTheDocument();
    expect(screen.queryByText(/Converted from/)).not.toBeInTheDocument();
  });

  it('says a missing rate is why a chart has nothing to draw, not the filters', () => {
    const noRate = {
      columns: ['region', 'revenue'],
      rows: [
        { region: 'Europe', revenue: null },
        { region: 'Africa', revenue: null }
      ],
      currency: 'JPY',
      fx: { ...converted.fx, to: 'JPY', missing: ['JPY'], note: 'Converted from USD to JPY at the latest rate.' }
    };
    render(<ChartView chartType="bar" reply={noRate} config={{ x: 'region', y: ['revenue'], yFormat: 'currency' }} />);
    expect(screen.getByText('No exchange rate for JPY.')).toBeInTheDocument();
    expect(screen.queryByText('There are no numbers to draw.')).not.toBeInTheDocument();
  });
});

describe('CustomizeTab', () => {
  it('opens with search and GENERAL SETTINGS first, and writes on blur', () => {
    const onChange = vi.fn();
    render(<CustomizeTab chartType="bar" config={{ x: 'region', y: ['revenue'] }} onChange={onChange} />);
    expect(screen.getByPlaceholderText('Search settings...')).toBeInTheDocument();
    const headings = screen.getAllByRole('button', { expanded: true });
    expect(headings[0]).toHaveTextContent('GENERAL SETTINGS');
    const title = screen.getByLabelText('Chart title');
    fireEvent.change(title, { target: { value: 'Revenue' } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.blur(title);
    expect(onChange).toHaveBeenCalledWith({ title: 'Revenue' });
  });

  it('turns settings on and off, folds sections and filters by search', () => {
    const onChange = vi.fn();
    render(<CustomizeTab chartType="bar" config={{ x: 'region', y: ['revenue'] }} onChange={onChange} />);
    fireEvent.click(screen.getByRole('switch', { name: 'Horizontal bars' }));
    expect(onChange).toHaveBeenCalledWith({ horizontal: true });
    fireEvent.click(screen.getByRole('button', { name: /BAR DISPLAY/ }));
    expect(screen.queryByRole('switch', { name: 'Horizontal bars' })).not.toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText('Search settings...'), { target: { value: 'corner' } });
    expect(screen.getByLabelText('Corner radius')).toBeInTheDocument();
    expect(screen.queryByLabelText('Chart title')).not.toBeInTheDocument();
  });

  it('adds reference lines and clears a number back to automatic', () => {
    const onChange = vi.fn();
    render(<CustomizeTab chartType="bar" config={{ x: 'region', y: ['revenue'], yMin: 10 }} onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: 'Average line' }));
    expect(onChange).toHaveBeenCalledWith({ referenceLines: [{ type: 'average' }] });
    const min = screen.getByLabelText('Min');
    fireEvent.change(min, { target: { value: '' } });
    fireEvent.keyDown(min, { key: 'Enter' });
    expect(onChange).toHaveBeenCalledWith({ yMin: null });
  });

  it('picks "Show amounts in" from a searchable list, and goes back to the workspace currency', () => {
    const onChange = vi.fn();
    const currencies = currencyOptionsOf([
      { code: 'USD', symbol: '$', name: 'US Dollar', label: 'USD - US Dollar ($)' },
      { code: 'EUR', symbol: '€', name: 'Euro', label: 'EUR - Euro (€)' },
      { code: 'INR', symbol: '₹', name: 'Indian Rupee', label: 'INR - Indian Rupee (₹)' }
    ]);
    const tab = (config: Record<string, unknown>) => (
      <CustomizeTab
        chartType="bar"
        config={{ x: 'region', y: ['revenue'], yFormat: 'currency', ...config }}
        onChange={onChange}
        currencies={currencies}
        workspaceCurrency="INR"
      />
    );
    const { rerender } = render(tab({}));
    expect(screen.getByText('Money columns tagged with a currency are converted into this one.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('combobox', { name: 'Show amounts in: Workspace currency (INR)' }));
    fireEvent.change(screen.getByRole('searchbox', { name: 'Search currencies' }), { target: { value: 'euro' } });
    const list = screen.getByRole('listbox', { name: 'Show amounts in' });
    expect(within(list).getAllByRole('option')).toHaveLength(1);
    fireEvent.click(within(list).getByRole('option', { name: /EUR/ }));
    expect(onChange).toHaveBeenCalledWith({ currencyCode: 'EUR' });

    rerender(tab({ currencyCode: 'EUR' }));
    fireEvent.click(screen.getByRole('combobox', { name: 'Show amounts in: EUR - Euro (€)' }));
    fireEvent.click(screen.getByRole('option', { name: 'Workspace currency (INR)' }));
    expect(onChange).toHaveBeenLastCalledWith({ currencyCode: null });
  });

  it('has no "Show amounts in" for percents', () => {
    render(
      <CustomizeTab chartType="bar" config={{ x: 'region', y: ['revenue'], yFormat: 'percent' }} onChange={vi.fn()} />
    );
    expect(screen.queryByRole('combobox', { name: /Show amounts in/ })).not.toBeInTheDocument();
  });
});
