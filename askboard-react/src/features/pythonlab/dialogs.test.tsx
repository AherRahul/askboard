import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { ReactElement, ReactNode } from 'react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../shared/api/client';
import { TooltipProvider } from '../../shared/ui/overlays';
import type { IArtifact, IScript } from './pythonlab-api';
import SaveDatasetDialog, { SNAPSHOT_TEXT } from './save-dataset-dialog';
import SaveScriptDialog, { NAME_TAKEN } from './save-script-dialog';
import ScriptsDialog from './scripts-dialog';

// The save-as-dataset and scripts routes (6.12, 6.14, 6.15), and the toasts with their actions.
const server = vi.hoisted(() => ({
  saved: [] as { id: string; body: unknown }[],
  saveReply: null as null | (() => Promise<unknown>),
  scripts: [] as unknown[],
  queries: [] as string[],
  deleted: [] as number[],
  toasts: [] as string[],
  actions: [] as { text: string; label: string; onClick: () => void }[]
}));

vi.mock('./pythonlab-api', () => ({
  pyKeys: {
    scripts: ['pythonlab', 'scripts'],
    versions: (id: number) => ['pythonlab', 'scripts', 'versions', id]
  },
  saveArtifactDataset: (id: string, body: unknown) => {
    server.saved.push({ id, body });
    return server.saveReply ? server.saveReply() : Promise.resolve({ id: 31, name: (body as { name: string }).name });
  },
  useScripts: (q: string, enabled: boolean) => {
    if (enabled) server.queries.push(q);
    const items = (server.scripts as IScript[]).filter((item) => item.name.toLowerCase().includes(q.toLowerCase()));
    return { data: items, isPending: false, isError: false, error: null };
  },
  listScriptVersions: () =>
    Promise.resolve([
      { version: 1, created_by: 1, created_by_name: 'Kestrel Admin', created_at: '2026-12-25T09:00:00Z' },
      { version: 2, created_by: 1, created_by_name: 'Kestrel Admin', created_at: '2026-12-25T10:00:00Z' }
    ]),
  deleteScript: (id: number) => {
    server.deleted.push(id);
    return Promise.resolve();
  }
}));

vi.mock('../datasets/datasets-api', () => ({ DATASETS_KEY: ['datasets'] }));

vi.mock('../../shared/ui/toast', () => ({
  toast: {
    success: (text: string) => server.toasts.push(text),
    error: (error: unknown) => server.toasts.push(`error: ${error instanceof Error ? error.message : String(error)}`),
    action: (text: string, action: { label: string; onClick: () => void }) => server.actions.push({ text, ...action })
  }
}));

function Where(): ReactElement {
  const location = useLocation();
  return <p data-testid="where">{location.pathname + location.search}</p>;
}

function wrap(children: ReactNode): ReactElement {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return (
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/app/pythonlab']}>
        <TooltipProvider>
          {children}
          <Routes>
            <Route path="*" element={<Where />} />
          </Routes>
        </TooltipProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const output: IArtifact = {
  id: 'art-7',
  job_id: 'job-7',
  kind: 'dataframe',
  name: 'revenue_by_region',
  mime_type: 'application/vnd.apache.parquet',
  byte_size: 4096,
  row_count: 54,
  schema: [
    { name: 'region', type: 'object' },
    { name: 'category', type: 'object' },
    { name: 'revenue', type: 'float64' }
  ],
  preview: null,
  contains_pii: false,
  created_at: '2026-12-25T10:00:00Z',
  expires_at: null
};

beforeEach(() => {
  Object.assign(server, {
    saved: [],
    saveReply: null,
    scripts: [],
    queries: [],
    deleted: [],
    toasts: [],
    actions: []
  });
});

describe('Save Dataset (3.17)', () => {
  it('prefills the name from the output and shows the snapshot card and the shape', () => {
    render(wrap(<SaveDatasetDialog artifact={output} onClose={() => undefined} />));
    const dialog = screen.getByRole('dialog', { name: 'Save Dataset' });
    expect(within(dialog).getByRole('textbox', { name: /Dataset Name/ })).toHaveValue('Revenue by region');
    expect(within(dialog).getByRole('radio', { name: 'Snapshot of this run' })).toHaveAttribute('aria-checked', 'true');
    expect(within(dialog).getByText(SNAPSHOT_TEXT)).toBeInTheDocument();
    expect(within(dialog).getByText('54 rows \u2022 3 columns')).toBeInTheDocument();
    expect(within(within(dialog).getByRole('list', { name: 'Columns' })).getAllByRole('listitem')).toHaveLength(3);
  });

  it('saves, toasts and offers Create Chart', async () => {
    const onClose = vi.fn();
    render(wrap(<SaveDatasetDialog artifact={output} onClose={onClose} />));
    fireEvent.change(screen.getByPlaceholderText('Describe metrics, transformations, and purpose of this dataset...'), {
      target: { value: 'By region and category' }
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Dataset/ }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(server.saved).toEqual([
      { id: 'art-7', body: { name: 'Revenue by region', description: 'By region and category' } }
    ]);
    expect(server.toasts).toEqual(['Dataset "Revenue by region" saved successfully!']);
    expect(server.actions.map(({ text, label }) => [text, label])).toEqual([
      ['Create a visual chart from your new dataset?', 'Create Chart']
    ]);
    server.actions[0].onClick();
    await waitFor(() =>
      expect(screen.getByTestId('where')).toHaveTextContent('/app/charts/new/edit?chart_type=table&dataset_id=31')
    );
  });

  it('shows a taken name under the field', async () => {
    server.saveReply = () =>
      Promise.reject(new ApiError(409, 'name_taken', 'A dataset with this name already exists.'));
    render(wrap(<SaveDatasetDialog artifact={output} onClose={() => undefined} />));
    fireEvent.click(screen.getByRole('button', { name: /Save Dataset/ }));
    expect(await screen.findByText('A dataset with this name already exists.')).toBeInTheDocument();
    expect(server.toasts).toEqual([]);
  });
});

describe('Save Python Script (3.15)', () => {
  it('keeps Save Script disabled until there is a name', async () => {
    const onSave = vi.fn(() => Promise.resolve());
    const onOpenChange = vi.fn();
    render(wrap(<SaveScriptDialog open onOpenChange={onOpenChange} onSave={onSave} />));
    const dialog = screen.getByRole('dialog', { name: 'Save Python Script' });
    const save = within(dialog).getByRole('button', { name: 'Save Script' });
    expect(save).toBeDisabled();
    expect(within(dialog).getByPlaceholderText('e.g. Daily Revenue Transformation')).toHaveFocus();
    expect(within(dialog).getByPlaceholderText('Optional notes or business context')).toBeInTheDocument();

    fireEvent.change(within(dialog).getByPlaceholderText('e.g. Daily Revenue Transformation'), {
      target: { value: '  Revenue by region ' }
    });
    expect(save).toBeEnabled();
    fireEvent.click(save);
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(onSave).toHaveBeenCalledWith('Revenue by region', null);
  });

  it('says when the name is taken', async () => {
    const onSave = vi.fn(() => Promise.reject(new ApiError(409, 'name_taken', NAME_TAKEN)));
    render(wrap(<SaveScriptDialog open onOpenChange={() => undefined} onSave={onSave} />));
    fireEvent.change(screen.getByPlaceholderText('e.g. Daily Revenue Transformation'), { target: { value: 'Taken' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Script' }));
    expect(await screen.findByText(NAME_TAKEN)).toBeInTheDocument();
  });
});

describe('Saved Python Scripts (3.16)', () => {
  const script = (id: number, name: string): IScript => ({
    id,
    name,
    description: 'Groups revenue',
    environment_id: 1,
    version: 2,
    inputs: [],
    created_by: 1,
    created_by_name: 'Kestrel Admin',
    updated_by_name: 'Kestrel Admin',
    updated_at: new Date(Date.now() - 5 * 60_000).toISOString()
  });

  it('shows the empty state', () => {
    render(
      wrap(
        <ScriptsDialog
          open
          onOpenChange={() => undefined}
          onOpen={() => undefined}
          canDelete
          onDeleted={() => undefined}
        />
      )
    );
    expect(screen.getByRole('dialog', { name: 'Saved Python Scripts' })).toBeInTheDocument();
    expect(screen.getByText('No saved scripts found.')).toBeInTheDocument();
    expect(screen.getByPlaceholderText('Search saved scripts...')).toHaveFocus();
  });

  it('lists, searches, opens a version and deletes', async () => {
    server.scripts = [script(1, 'Revenue by region'), script(2, 'Monthly growth')];
    const onOpen = vi.fn();
    const onDeleted = vi.fn();
    render(wrap(<ScriptsDialog open onOpenChange={() => undefined} onOpen={onOpen} canDelete onDeleted={onDeleted} />));
    expect(screen.getByText('Revenue by region')).toBeInTheDocument();
    expect(screen.getAllByText('v2 \u00b7 updated 5 minutes ago by Kestrel Admin')).toHaveLength(2);

    // The search goes to the server as `q` once typing stops.
    fireEvent.change(screen.getByPlaceholderText('Search saved scripts...'), { target: { value: 'monthly' } });
    await waitFor(() => expect(server.queries).toContain('monthly'));
    expect(screen.queryByText('Revenue by region')).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('Monthly growth'));
    expect(onOpen).toHaveBeenLastCalledWith(expect.objectContaining({ id: 2 }), null);

    fireEvent.click(screen.getByRole('button', { name: 'Versions of Monthly growth' }));
    const versions = await screen.findByRole('list', { name: 'Versions' });
    const rows = within(versions).getAllByRole('listitem');
    expect(rows[0]).toHaveTextContent('v2');
    fireEvent.click(within(rows[1]).getByRole('button', { name: 'Open' }));
    expect(onOpen).toHaveBeenLastCalledWith(expect.objectContaining({ id: 2 }), 1);
    fireEvent.click(screen.getByRole('button', { name: /All scripts/ }));

    fireEvent.click(screen.getByRole('button', { name: 'Delete Monthly growth' }));
    const confirm = await screen.findByRole('alertdialog');
    expect(confirm).toHaveTextContent('Delete Monthly growth?');
    expect(confirm).toHaveTextContent('Its versions are deleted too.');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(onDeleted).toHaveBeenCalledWith(2));
    expect(server.deleted).toEqual([2]);
  });
});
