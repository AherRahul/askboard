/**
 * The DATAFRAMES & SOURCES panel (plan 11, 3.2 to 3.6), on the left of the Python editor.
 *
 *   DATAFRAMES & SOURCES                   [1 staged]
 *   ┌ ✦ Start with a SQL query           ^ ┐   "Add a SQL DataFrame" once something is staged; folds
 *   │ Source [demo sales v] Schema [..v]   │
 *   │ Variable name [e.g. df, orders]      │
 *   │ >_ SQL query [SELECT * ...]          │
 *   │ [+ Stage DataFrame]                  │
 *   │   > Preview SQL results              │
 *   └──────────────────────────────────────┘
 *   ≡ Staged DataFrames            2 in Python
 *   [orders] shop db · public              > Run  wand  ×
 *
 * Staging is a record in the browser (4.2): the SQL is checked first (POST /sql/run, inline preview, 1 row) so a
 * bad query or a security rule shows now rather than at run time, then it is added to the list for every run.
 */
import clsx from 'clsx';
import { ChevronDown, ChevronUp, Database, Layers, Play, Plus, Sparkles, WandSparkles, X } from 'lucide-react';
import { FormEvent, ReactElement, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent, Tooltip } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import PreviewDialog, { IPreviewSource } from './preview-dialog';
import { IConnection, IPreview, previewSql } from './pythonlab-api';
import {
  aliasPlaceholder,
  aliasProblem,
  defaultAlias,
  IStagedFrame,
  MONO_STACK,
  ROW_LIMIT,
  sourceLine,
  stagedToast
} from './pythonlab-logic';
import SourceFields, { ISourceValue } from './source-fields';

interface ISourcesPanelProps {
  connections: IConnection[];
  connectionsLoading: boolean;
  connectionsError: unknown;
  staged: IStagedFrame[];
  onStage: (frame: IStagedFrame) => void;
  onReplace: (alias: string, frame: IStagedFrame) => void;
  onRemove: (alias: string) => void;
  collapsed: boolean;
  onCollapsed: (collapsed: boolean) => void;
  /** At most this many frames per run (limits.max_inputs). */
  maxInputs: number;
  canManageDatabases: boolean;
  /** `?connection=&schema=` from the address: the form starts there. */
  initialSource?: { connectionId: number; schema: string | null } | null;
}

const message = (error: unknown): string => (error instanceof Error ? error.message : String(error));

/** Check a source's SQL with a one-row inline preview; returns its columns (for autocomplete). */
async function checkSource(value: ISourceValue): Promise<string[]> {
  const check = await previewSql({
    connectionId: value.connectionId as number,
    schema: value.schema,
    sql: value.sql,
    fetchSize: 1
  });
  return check.columns;
}

export default function SourcesPanel({
  connections,
  connectionsLoading,
  connectionsError,
  staged,
  onStage,
  onReplace,
  onRemove,
  collapsed,
  onCollapsed,
  maxInputs,
  canManageDatabases,
  initialSource = null
}: ISourcesPanelProps): ReactElement {
  const names = useMemo(() => staged.map((frame) => frame.alias), [staged]);
  const [value, setValue] = useState<ISourceValue>({
    connectionId: initialSource?.connectionId ?? null,
    schema: initialSource?.schema ?? null,
    alias: '',
    sql: ''
  });
  const [aliasError, setAliasError] = useState<string | null>(null);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [staging, setStaging] = useState(false);
  const [preview, setPreview] = useState<{ source: IPreviewSource; stageable: boolean } | null>(null);
  const [editing, setEditing] = useState<IStagedFrame | null>(null);

  // The first database is chosen on load, so the form is ready to use; one that's gone is replaced by the first.
  useEffect(() => {
    if (connections.length === 0) return;
    if (value.connectionId === null || !connections.some((item) => item.id === value.connectionId)) {
      setValue((current) => ({ ...current, connectionId: connections[0].id, schema: null }));
    }
  }, [connections, value.connectionId]);

  const change = (patch: Partial<ISourceValue>): void => {
    setValue((current) => ({ ...current, ...patch }));
    if ('alias' in patch) setAliasError(null);
    if ('sql' in patch || 'connectionId' in patch || 'schema' in patch) setSqlError(null);
  };

  const connection = connections.find((item) => item.id === value.connectionId) ?? null;
  const aliasFor = (typed: string): string => typed.trim() || defaultAlias(names);
  const canStage = connection !== null && value.sql.trim() !== '' && !staging;

  /** Stage the form's source. `checked`: the preview already ran it, so no second check is needed. */
  const stage = async (checked: IPreview | null = null): Promise<boolean> => {
    if (!connection || !value.sql.trim() || staging) return false;
    const alias = aliasFor(value.alias);
    const problem = aliasProblem(alias, names);
    if (problem) {
      setAliasError(problem);
      return false;
    }
    if (staged.length >= maxInputs) {
      setSqlError(`A run can read at most ${maxInputs} DataFrames. Remove one to stage another.`);
      return false;
    }
    setStaging(true);
    setSqlError(null);
    try {
      const columns = checked ? checked.columns : await checkSource(value);
      onStage({
        alias,
        type: 'sql',
        connection_id: connection.id,
        connection_name: connection.name,
        schema: value.schema,
        sql: value.sql,
        row_limit: ROW_LIMIT,
        ...(columns.length ? { columns } : {})
      });
      toast.success(stagedToast(alias));
      // The name is cleared for the next frame; the SQL stays, as the next one often starts from it.
      setValue((current) => ({ ...current, alias: '' }));
      return true;
    } catch (error) {
      setSqlError(message(error));
      return false;
    } finally {
      setStaging(false);
    }
  };

  const submit = (event: FormEvent): void => {
    event.preventDefault();
    void stage();
  };

  const openPreview = (): void => {
    if (!connection || !value.sql.trim()) return;
    setPreview({
      stageable: true,
      source: {
        alias: aliasFor(value.alias),
        connectionId: connection.id,
        connectionName: connection.name,
        schema: value.schema,
        sql: value.sql
      }
    });
  };

  const remove = (alias: string): void => {
    onRemove(alias);
    toast.success(`Removed ${alias}`);
  };

  return (
    <div className="flex flex-col gap-4 p-4">
      <div className="flex items-center justify-between gap-2 pt-1">
        <h2 className="font-sans text-sm font-bold tracking-wide text-gray-900 uppercase">DataFrames &amp; Sources</h2>
        {staged.length > 0 && (
          <span className="rounded-full bg-blue-50 px-2 py-0.5 text-[0.6875rem] font-semibold text-blue-600">
            {staged.length} staged
          </span>
        )}
      </div>

      <section aria-label="Add a SQL DataFrame" className="rounded-xl border border-gray-200 bg-white shadow-xs">
        <div className={clsx('flex items-center gap-2 px-3.5 py-3', !collapsed && 'border-b border-gray-100')}>
          <Sparkles className="h-4 w-4 flex-none text-blue-600" aria-hidden />
          <h3 className="min-w-0 flex-1 truncate font-sans text-[0.8125rem] font-semibold tracking-normal text-gray-900">
            {staged.length === 0 ? 'Start with a SQL query' : 'Add a SQL DataFrame'}
          </h3>
          <button
            type="button"
            onClick={() => onCollapsed(!collapsed)}
            aria-expanded={!collapsed}
            aria-label={collapsed ? 'Show the SQL source form' : 'Hide the SQL source form'}
            className="grid h-7 w-7 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
          >
            {collapsed ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
          </button>
        </div>
        {!collapsed && (
          <form onSubmit={submit} className="space-y-3.5 px-3.5 pt-3.5 pb-3">
            {Boolean(connectionsError) && (
              <p role="alert" className="text-xs text-red-600">
                {message(connectionsError)}
              </p>
            )}
            <SourceFields
              idPrefix="pylab-source"
              value={value}
              onChange={change}
              connections={connections}
              connectionsLoading={connectionsLoading}
              aliasPlaceholder={aliasPlaceholder(names)}
              aliasError={aliasError}
              sqlError={sqlError}
              prefill
            />
            {!connectionsLoading && !connectionsError && connections.length === 0 && (
              <p className="text-xs text-gray-500">
                No sources yet.{' '}
                {canManageDatabases ? (
                  <Link to="/app/databases" className="font-semibold text-blue-600 hover:underline">
                    Add one in Sources.
                  </Link>
                ) : (
                  'Ask an admin to add one.'
                )}
              </p>
            )}
            <Button type="submit" block disabled={!canStage} loading={staging} className="h-9 rounded-lg">
              {!staging && <Plus className="h-4 w-4" />}
              {staging ? 'Staging...' : 'Stage DataFrame'}
            </Button>
            <button
              type="button"
              onClick={openPreview}
              disabled={!connection || !value.sql.trim()}
              className="flex h-8 w-full items-center justify-center gap-2 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-50 hover:text-gray-900 disabled:cursor-not-allowed disabled:text-gray-400 disabled:hover:bg-transparent"
            >
              <Play className="h-3.5 w-3.5" aria-hidden /> Preview SQL results
            </button>
          </form>
        )}
      </section>

      <section aria-label="Staged DataFrames">
        <div className="mb-2 flex items-center gap-2 px-0.5">
          <Layers className="h-4 w-4 flex-none text-blue-600" aria-hidden />
          <h3 className="min-w-0 flex-1 font-sans text-[0.8125rem] font-semibold tracking-normal text-gray-900">
            Staged DataFrames
          </h3>
          <span className="text-xs text-gray-500">{staged.length} in Python</span>
        </div>
        {staged.length === 0 ? (
          <div className="flex flex-col items-center rounded-xl border border-dashed border-gray-300 px-5 py-5 text-center">
            <Database className="h-5 w-5 text-gray-600" aria-hidden />
            <p className="mt-2 text-[0.8125rem] font-semibold text-gray-900">No DataFrames staged</p>
            <p className="mt-1 text-xs leading-relaxed text-gray-500">
              Type a query above, then choose <strong className="font-semibold text-gray-700">Stage DataFrame</strong>{' '}
              to use it in Python.
            </p>
          </div>
        ) : (
          <ul className="space-y-2">
            {staged.map((frame) => (
              <StagedItem
                key={frame.alias}
                frame={frame}
                onRun={() =>
                  setPreview({
                    stageable: false,
                    source: {
                      alias: frame.alias,
                      connectionId: frame.connection_id,
                      connectionName: frame.connection_name,
                      schema: frame.schema,
                      sql: frame.sql
                    }
                  })
                }
                onEdit={() => setEditing(frame)}
                onRemove={() => remove(frame.alias)}
              />
            ))}
          </ul>
        )}
      </section>

      <PreviewDialog
        source={preview?.source ?? null}
        onClose={() => setPreview(null)}
        staging={staging}
        onStage={
          preview?.stageable
            ? (result) => {
                void stage(result).then(() => setPreview(null));
              }
            : undefined
        }
      />

      <EditDialog
        frame={editing}
        staged={staged}
        connections={connections}
        connectionsLoading={connectionsLoading}
        onClose={() => setEditing(null)}
        onSave={(frame) => {
          if (editing) onReplace(editing.alias, frame);
          setEditing(null);
        }}
      />
    </div>
  );
}

function StagedItem({
  frame,
  onRun,
  onEdit,
  onRemove
}: {
  frame: IStagedFrame;
  onRun: () => void;
  onEdit: () => void;
  onRemove: () => void;
}): ReactElement {
  return (
    <li
      aria-label={frame.alias}
      className="flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white py-2.5 pr-2 pl-3 shadow-xs"
    >
      <span
        aria-hidden
        style={{ fontFamily: MONO_STACK }}
        className="grid h-7 w-7 flex-none place-items-center rounded-full bg-blue-50 text-[0.6875rem] font-semibold text-blue-600"
      >
        df
      </span>
      <div className="min-w-0 flex-1" title={frame.sql}>
        <p className="truncate text-[0.8125rem] font-semibold text-gray-900">{frame.alias}</p>
        <p className="truncate text-[0.6875rem] text-gray-500">{sourceLine(frame)}</p>
      </div>
      <button
        type="button"
        onClick={onRun}
        aria-label={`Run ${frame.alias}`}
        className="flex h-8 flex-none items-center gap-1.5 rounded-md px-2 text-[0.8125rem] font-medium text-gray-800 hover:bg-gray-100"
      >
        <Play className="h-3.5 w-3.5" aria-hidden /> Run
      </button>
      <Tooltip label="Edit" side="top">
        <button
          type="button"
          onClick={onEdit}
          aria-label={`Edit ${frame.alias}`}
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-700 hover:bg-gray-100"
        >
          <WandSparkles className="h-4 w-4" />
        </button>
      </Tooltip>
      <Tooltip label="Remove" side="top">
        <button
          type="button"
          onClick={onRemove}
          aria-label={`Remove ${frame.alias}`}
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-700 hover:bg-gray-100 hover:text-red-600"
        >
          <X className="h-4 w-4" />
        </button>
      </Tooltip>
    </li>
  );
}

/** Edit DataFrame (3.6): the same fields filled in; saving checks the SQL again. */
function EditDialog({
  frame,
  staged,
  connections,
  connectionsLoading,
  onClose,
  onSave
}: {
  frame: IStagedFrame | null;
  staged: IStagedFrame[];
  connections: IConnection[];
  connectionsLoading: boolean;
  onClose: () => void;
  onSave: (frame: IStagedFrame) => void;
}): ReactElement {
  const [value, setValue] = useState<ISourceValue>({ connectionId: null, schema: null, alias: '', sql: '' });
  const [aliasError, setAliasError] = useState<string | null>(null);
  const [sqlError, setSqlError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!frame) return;
    setValue({ connectionId: frame.connection_id, schema: frame.schema, alias: frame.alias, sql: frame.sql });
    setAliasError(null);
    setSqlError(null);
  }, [frame]);

  const change = (patch: Partial<ISourceValue>): void => {
    setValue((current) => ({ ...current, ...patch }));
    if ('alias' in patch) setAliasError(null);
    if ('sql' in patch || 'connectionId' in patch) setSqlError(null);
  };

  const names = staged.map((item) => item.alias);
  const alias = value.alias.trim();
  const renamed = frame !== null && alias !== '' && alias !== frame.alias;
  const connection = connections.find((item) => item.id === value.connectionId) ?? null;

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!frame || !connection || !value.sql.trim() || saving) return;
    const name = alias || frame.alias;
    const problem = aliasProblem(name, names, frame.alias);
    if (problem) {
      setAliasError(problem);
      return;
    }
    setSaving(true);
    try {
      const columns = await checkSource(value);
      onSave({
        alias: name,
        type: 'sql',
        connection_id: connection.id,
        connection_name: connection.name,
        schema: value.schema,
        sql: value.sql,
        row_limit: frame.row_limit,
        ...(columns.length ? { columns } : {})
      });
      toast.success(stagedToast(name));
    } catch (error) {
      setSqlError(message(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={frame !== null} onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent title="Edit DataFrame" width="max-w-[30rem]">
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 overflow-y-auto px-6 pt-4 pb-2">
            <SourceFields
              idPrefix="pylab-edit"
              value={value}
              onChange={change}
              connections={connections}
              connectionsLoading={connectionsLoading}
              aliasPlaceholder={frame?.alias ?? ''}
              aliasError={aliasError}
              aliasNote={renamed ? `Scripts that use ${frame?.alias} will need the new name.` : null}
              sqlError={sqlError}
            />
          </div>
          <div className="flex flex-none justify-end gap-2 px-6 pt-4 pb-6">
            <Button variant="outline" onClick={onClose} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" loading={saving} disabled={!connection || !value.sql.trim()}>
              Save
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
