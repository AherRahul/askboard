/**
 * The fields of a SQL source (plan 11, 3.3 and 3.6): Source and Schema side by side, Variable name, SQL query.
 * Shared by the "Add a SQL DataFrame" card and the Edit DataFrame dialog.
 *
 * The schema follows the database: its default schema (phase 01's `meta.default_schema`) when the database
 * changes. With `prefill`, an untouched SQL box gets "SELECT * / FROM {first table} / LIMIT 1000".
 */
import clsx from 'clsx';
import { Database, Layers, Terminal } from 'lucide-react';
import { ReactElement, useEffect, useRef } from 'react';
import { Select } from '../../shared/ui/controls';
import { tableRef } from '../sqllab/sqllab-logic';
import { dialectOf, IConnection, useSchemas, useTables } from './pythonlab-api';
import { starterSql } from './pythonlab-logic';

export interface ISourceValue {
  connectionId: number | null;
  schema: string | null;
  alias: string;
  sql: string;
}

interface ISourceFieldsProps {
  idPrefix: string;
  value: ISourceValue;
  onChange: (patch: Partial<ISourceValue>) => void;
  connections: IConnection[];
  connectionsLoading: boolean;
  aliasPlaceholder: string;
  aliasError: string | null;
  /** A grey note under the Variable name (the rename warning in the edit dialog). */
  aliasNote?: string | null;
  sqlError: string | null;
  prefill?: boolean;
  disabled?: boolean;
}

const LABEL = 'mb-1.5 flex items-center gap-1.5 text-xs font-medium text-gray-700';
// Two fields share the narrow panel's width: tighter padding and 13px text so "No sources" reads whole.
const SELECT = '!h-9 !gap-1 !rounded-lg !px-2 !text-[0.8125rem]';

export default function SourceFields({
  idPrefix,
  value,
  onChange,
  connections,
  connectionsLoading,
  aliasPlaceholder,
  aliasError,
  aliasNote,
  sqlError,
  prefill = false,
  disabled = false
}: ISourceFieldsProps): ReactElement {
  const connection = connections.find((item) => item.id === value.connectionId) ?? null;
  const schemas = useSchemas(value.connectionId);
  const tables = useTables(value.connectionId, value.schema);

  // A database whose schemas arrived: its default schema (or the first) unless one of its own is chosen.
  useEffect(() => {
    const data = schemas.data;
    if (!data || data.names.length === 0) return;
    if (value.schema && data.names.includes(value.schema)) return;
    onChange({
      schema: data.defaultSchema && data.names.includes(data.defaultSchema) ? data.defaultSchema : data.names[0]
    });
    // only when the list or the chosen schema changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schemas.data, value.schema]);

  // An untouched SQL box follows the first table of the chosen schema.
  const lastPrefill = useRef<string | null>(null);
  useEffect(() => {
    if (!prefill || !connection || !value.schema || !tables.data?.length) return;
    if (value.sql.trim() !== '' && value.sql !== lastPrefill.current) return;
    const ref = tableRef(tables.data[0].name, value.schema, schemas.data?.defaultSchema ?? null, dialectOf(connection));
    const sql = starterSql(ref);
    lastPrefill.current = sql;
    if (sql !== value.sql) onChange({ sql });
    // only when the tables arrive or the source changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prefill, connection, value.schema, tables.data]);

  const schemaNames = schemas.data?.names ?? (value.schema ? [value.schema] : []);
  return (
    <div className="space-y-3.5">
      <div className="grid grid-cols-2 gap-2.5">
        <div className="min-w-0">
          <label htmlFor={`${idPrefix}-database`} className={LABEL}>
            <Database className="h-3.5 w-3.5" aria-hidden /> Source
          </label>
          <Select
            id={`${idPrefix}-database`}
            aria-label="Source"
            value={value.connectionId === null ? '' : String(value.connectionId)}
            options={connections.map((item) => ({ value: String(item.id), label: item.name }))}
            placeholder={connectionsLoading ? 'Loading...' : 'No sources'}
            onChange={(next) => onChange({ connectionId: Number(next), schema: null })}
            disabled={disabled || connections.length === 0}
            className={SELECT}
          />
        </div>
        <div className="min-w-0">
          <label htmlFor={`${idPrefix}-schema`} className={LABEL}>
            <Layers className="h-3.5 w-3.5" aria-hidden /> Schema
          </label>
          <Select
            id={`${idPrefix}-schema`}
            aria-label="Schema"
            value={value.schema ?? ''}
            options={schemaNames.map((name) => ({ value: name, label: name }))}
            placeholder={schemas.isPending && value.connectionId !== null ? 'Loading...' : '-'}
            onChange={(next) => onChange({ schema: next })}
            disabled={disabled || schemaNames.length === 0}
            className={SELECT}
          />
        </div>
      </div>
      {schemas.isError && (
        <p role="alert" className="text-xs text-red-600">
          {schemas.error instanceof Error ? schemas.error.message : "Couldn't read the schemas."}
        </p>
      )}

      <div>
        <label htmlFor={`${idPrefix}-alias`} className={LABEL}>
          Variable name
        </label>
        <input
          id={`${idPrefix}-alias`}
          type="text"
          value={value.alias}
          onChange={(event) => onChange({ alias: event.target.value })}
          placeholder={aliasPlaceholder}
          maxLength={100}
          autoComplete="off"
          spellCheck={false}
          disabled={disabled}
          aria-invalid={aliasError ? true : undefined}
          aria-describedby={aliasError || aliasNote ? `${idPrefix}-alias-note` : undefined}
          className={clsx(
            'h-9 w-full !rounded-lg border-transparent bg-gray-100 text-sm',
            aliasError && '!border-red-500'
          )}
        />
        {aliasError ? (
          <p id={`${idPrefix}-alias-note`} role="alert" className="mt-1.5 text-xs text-red-600">
            {aliasError}
          </p>
        ) : aliasNote ? (
          <p id={`${idPrefix}-alias-note`} className="mt-1.5 text-xs text-amber-700">
            {aliasNote}
          </p>
        ) : null}
      </div>

      <div>
        <label htmlFor={`${idPrefix}-sql`} className={LABEL}>
          <Terminal className="h-3.5 w-3.5" aria-hidden /> SQL query
        </label>
        <textarea
          id={`${idPrefix}-sql`}
          value={value.sql}
          onChange={(event) => onChange({ sql: event.target.value })}
          rows={5}
          spellCheck={false}
          disabled={disabled}
          aria-invalid={sqlError ? true : undefined}
          aria-describedby={sqlError ? `${idPrefix}-sql-error` : undefined}
          className={clsx(
            'min-h-[7.5rem] w-full resize-y !rounded-lg text-sm leading-relaxed',
            sqlError && '!border-red-500'
          )}
        />
        {sqlError && (
          <p
            id={`${idPrefix}-sql-error`}
            role="alert"
            className="mt-1.5 text-xs break-words whitespace-pre-wrap text-red-600"
          >
            {sqlError}
          </p>
        )}
      </div>
    </div>
  );
}
