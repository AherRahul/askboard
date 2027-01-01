import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { ReactElement, useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { TooltipProvider } from '../../shared/ui/overlays';
import type { IPreviewRequest } from './pythonlab-api';
import type { IStagedFrame } from './pythonlab-logic';
import SourcesPanel from './sources-panel';

// The inline SQL runs (Preview SQL results and the staging check), the schema and table lists, and the toasts.
const server = vi.hoisted(() => {
  const rows = (count: number): Record<string, unknown>[] =>
    Array.from({ length: count }, (_, i) => ({ id: i + 1, region: 'North America', revenue: 1000 + i }));
  const answer = (request: {
    fetchSize: number;
  }): Promise<{
    columns: string[];
    rows: Record<string, unknown>[];
    hasMore: boolean;
    durationMs: number;
  }> =>
    Promise.resolve({
      columns: ['id', 'region', 'revenue'],
      rows: rows(request.fetchSize),
      hasMore: true,
      durationMs: 42
    });
  return {
    answer,
    preview: answer as (request: { fetchSize: number }) => Promise<unknown>,
    calls: [] as { connectionId: number; schema: string | null; sql: string; fetchSize: number }[],
    schemas: {
      data: { names: ['demo_sales'], defaultSchema: 'demo_sales' },
      isPending: false,
      isError: false,
      error: null
    },
    tables: { data: [{ name: 'demo_sales' }] },
    none: { data: undefined, isPending: false, isError: false, error: null },
    toasts: [] as string[]
  };
});

vi.mock('./pythonlab-api', () => ({
  previewSql: (request: IPreviewRequest) => {
    server.calls.push(request);
    return server.preview(request);
  },
  useSchemas: (connectionId: number | null) => (connectionId ? server.schemas : server.none),
  useTables: (connectionId: number | null, schema: string | null) =>
    connectionId && schema ? server.tables : server.none,
  dialectOf: () => 'duckdb'
}));

vi.mock('../../shared/ui/toast', () => ({
  toast: {
    success: (text: string) => server.toasts.push(text),
    error: (error: unknown) => server.toasts.push(`error: ${String(error)}`)
  }
}));

const CONNECTIONS = [{ id: 4, name: 'demo sales', engine: 'duckdb', db_type: 'csv', file_name: 'demo.csv' }];

function Harness({ start = [] }: { start?: IStagedFrame[] }): ReactElement {
  const [staged, setStaged] = useState<IStagedFrame[]>(start);
  const [collapsed, setCollapsed] = useState(false);
  return (
    <MemoryRouter>
      <TooltipProvider>
        <SourcesPanel
          connections={CONNECTIONS}
          connectionsLoading={false}
          connectionsError={null}
          staged={staged}
          onStage={(frame) => setStaged((current) => [...current, frame])}
          onReplace={(alias, frame) =>
            setStaged((current) => current.map((item) => (item.alias === alias ? frame : item)))
          }
          onRemove={(alias) => setStaged((current) => current.filter((item) => item.alias !== alias))}
          collapsed={collapsed}
          onCollapsed={setCollapsed}
          maxInputs={20}
          canManageDatabases
        />
      </TooltipProvider>
    </MemoryRouter>
  );
}

const sales: IStagedFrame = {
  alias: 'sales',
  type: 'sql',
  connection_id: 4,
  connection_name: 'demo sales',
  schema: 'demo_sales',
  sql: 'SELECT * FROM demo_sales LIMIT 500',
  row_limit: 10_000
};

beforeEach(() => {
  server.calls.length = 0;
  server.toasts.length = 0;
  server.preview = server.answer;
});

describe('DATAFRAMES & SOURCES', () => {
  it('shows the first visit: the form for a first source and an empty list', async () => {
    render(<Harness />);
    expect(screen.getByText('DataFrames & Sources')).toBeInTheDocument();
    expect(screen.getByText('Start with a SQL query')).toBeInTheDocument();
    expect(screen.getByText('No DataFrames staged')).toBeInTheDocument();
    expect(screen.getByText('0 in Python')).toBeInTheDocument();
    expect(screen.getByLabelText('Variable name')).toHaveAttribute('placeholder', 'e.g. df, orders');
    // The SQL box starts on the first table of the default schema.
    await waitFor(() =>
      expect(screen.getByLabelText('SQL query')).toHaveValue('SELECT *\nFROM demo_sales\nLIMIT 1000')
    );
  });

  it('stages a source after a one-row check and clears the name', async () => {
    render(<Harness />);
    const sql = screen.getByLabelText('SQL query');
    await waitFor(() => expect(sql).not.toHaveValue(''));
    fireEvent.change(screen.getByLabelText('Variable name'), { target: { value: 'sales' } });
    fireEvent.change(sql, { target: { value: 'SELECT * FROM demo_sales LIMIT 500' } });
    fireEvent.click(screen.getByRole('button', { name: /Stage DataFrame/ }));

    await waitFor(() => expect(server.toasts).toEqual(['Staged as sales (also tables["sales"])']));
    expect(server.calls).toEqual([
      { connectionId: 4, schema: 'demo_sales', sql: 'SELECT * FROM demo_sales LIMIT 500', fetchSize: 1 }
    ]);
    const item = screen.getByRole('listitem', { name: 'sales' });
    expect(within(item).getByText('demo sales \u00b7 demo_sales')).toBeInTheDocument();
    expect(screen.getByText('1 staged')).toBeInTheDocument();
    expect(screen.getByText('1 in Python')).toBeInTheDocument();
    expect(screen.getByText('Add a SQL DataFrame')).toBeInTheDocument();
    // The name is cleared and the next default is offered; the SQL stays.
    expect(screen.getByLabelText('Variable name')).toHaveValue('');
    expect(screen.getByLabelText('Variable name')).toHaveAttribute('placeholder', 'e.g. df_2');
    expect(sql).toHaveValue('SELECT * FROM demo_sales LIMIT 500');
  });

  it('refuses a name Python already uses, without a query', async () => {
    render(<Harness start={[sales]} />);
    await waitFor(() => expect(screen.getByLabelText('SQL query')).not.toHaveValue(''));
    fireEvent.change(screen.getByLabelText('Variable name'), { target: { value: 'class' } });
    fireEvent.click(screen.getByRole('button', { name: /Stage DataFrame/ }));
    expect(await screen.findByText('class is a Python keyword. Pick another name.')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Variable name'), { target: { value: 'sales' } });
    fireEvent.click(screen.getByRole('button', { name: /Stage DataFrame/ }));
    expect(await screen.findByText('sales is already staged. Pick another name or edit it below.')).toBeInTheDocument();
    expect(server.calls).toHaveLength(0);
  });

  it("shows the database's refusal under the SQL and stages nothing", async () => {
    server.preview = () => Promise.reject(new Error('Catalog Error: Table with name nope does not exist!'));
    render(<Harness />);
    await waitFor(() => expect(screen.getByLabelText('SQL query')).not.toHaveValue(''));
    fireEvent.change(screen.getByLabelText('SQL query'), { target: { value: 'SELECT * FROM nope' } });
    fireEvent.click(screen.getByRole('button', { name: /Stage DataFrame/ }));
    expect(await screen.findByText('Catalog Error: Table with name nope does not exist!')).toBeInTheDocument();
    expect(screen.getByText('No DataFrames staged')).toBeInTheDocument();
    expect(server.toasts).toEqual([]);
  });

  it('previews 100 rows and stages from the preview', async () => {
    render(<Harness />);
    await waitFor(() => expect(screen.getByLabelText('SQL query')).not.toHaveValue(''));
    fireEvent.change(screen.getByLabelText('Variable name'), { target: { value: 'sales' } });
    fireEvent.click(screen.getByRole('button', { name: /Preview SQL results/ }));

    const dialog = await screen.findByRole('dialog', { name: 'SQL query preview' });
    expect(
      await within(dialog).findByText('demo sales \u00b7 demo_sales \u00b7 100+ rows, 42 ms')
    ).toBeInTheDocument();
    expect(server.calls[0].fetchSize).toBe(100);
    fireEvent.click(within(dialog).getByRole('button', { name: /Stage as DataFrame/ }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    // The preview's rows were the check: no second query.
    expect(server.calls).toHaveLength(1);
    expect(server.toasts).toEqual(['Staged as sales (also tables["sales"])']);
    expect(screen.getByRole('listitem', { name: 'sales' })).toBeInTheDocument();
  });

  it('removes a staged frame with a toast', () => {
    render(<Harness start={[sales]} />);
    fireEvent.click(screen.getByRole('button', { name: 'Remove sales' }));
    expect(server.toasts).toEqual(['Removed sales']);
    expect(screen.getByText('No DataFrames staged')).toBeInTheDocument();
  });

  it('folds the form', () => {
    render(<Harness />);
    fireEvent.click(screen.getByRole('button', { name: 'Hide the SQL source form' }));
    expect(screen.queryByLabelText('SQL query')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Show the SQL source form' }));
    expect(screen.getByLabelText('SQL query')).toBeInTheDocument();
  });
});
