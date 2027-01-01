/**
 * ADVANCED in every connector form (plan 01, 3.13 to 3.16): four cards, all closed at first, one open
 * at a time. SQL editor and Performance fill `metadata_json`; Security holds SECURE EXTRA (stored
 * encrypted) and two flags; Other fills `extra_json`.
 */
import clsx from 'clsx';
import { ChevronDown, ChevronUp } from 'lucide-react';
import { ReactElement, ReactNode, useId } from 'react';
import { Checkbox } from '../../shared/ui/controls';
import { FieldError } from '../../shared/ui/field';
import { IFormState, IMetadataState, MetadataFlag, MetadataSeconds, SectionKey } from './databases-logic';

const SECTIONS: { key: SectionKey; title: string; subtitle: string }[] = [
  { key: 'sqllab', title: 'SQL editor', subtitle: 'How this source works in the SQL editor.' },
  { key: 'performance', title: 'Performance', subtitle: 'Caching and how queries run.' },
  { key: 'security', title: 'Security', subtitle: 'Protected extra configuration.' },
  { key: 'other', title: 'Other', subtitle: 'Driver parameters and version.' }
];

// ── Pieces ──────────────────────────────────────────────────────────────────────────────────────

function Option({
  flag,
  label,
  help,
  form,
  onMetadata,
  indent = false
}: {
  flag: MetadataFlag;
  label: string;
  help: string;
  form: IFormState;
  onMetadata: (patch: Partial<IMetadataState>) => void;
  indent?: boolean;
}): ReactElement {
  const id = useId();
  return (
    <div className={clsx(indent && 'pl-7')}>
      <Checkbox id={id} round checked={form.metadata[flag]} onChange={(checked) => onMetadata({ [flag]: checked })}>
        <span className="block font-semibold text-gray-900">{label}</span>
        <span className="block text-[0.8125rem] text-gray-500">{help}</span>
      </Checkbox>
    </div>
  );
}

function UpperLabel({ htmlFor, children }: { htmlFor: string; children: ReactNode }): ReactElement {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 block text-xs font-bold tracking-[0.06em] text-gray-600 uppercase">
      {children}
    </label>
  );
}

function Help({ children }: { children: ReactNode }): ReactElement {
  return <p className="mt-1.5 text-[0.8125rem] text-gray-500">{children}</p>;
}

function Seconds({
  name,
  label,
  help,
  form,
  errors,
  onMetadata
}: {
  name: MetadataSeconds;
  label: string;
  help: string;
  form: IFormState;
  errors: Record<string, string>;
  onMetadata: (patch: Partial<IMetadataState>) => void;
}): ReactElement {
  const id = useId();
  const error = errors[`metadata_json.${name}`];
  return (
    <div>
      <UpperLabel htmlFor={id}>{label}</UpperLabel>
      <input
        id={id}
        inputMode="numeric"
        placeholder="Seconds"
        value={form.metadata[name]}
        onChange={(event) => onMetadata({ [name]: event.target.value })}
        aria-invalid={Boolean(error) || undefined}
        className={clsx('h-10 w-full text-sm', error && '!border-red-500')}
      />
      {error ? <FieldError>{error}</FieldError> : <Help>{help}</Help>}
    </div>
  );
}

function JsonArea({
  label,
  help,
  value,
  error,
  onChange
}: {
  label: string;
  help: string;
  value: string;
  error?: string;
  onChange: (value: string) => void;
}): ReactElement {
  const id = useId();
  return (
    <div>
      <UpperLabel htmlFor={id}>{label}</UpperLabel>
      <textarea
        id={id}
        rows={4}
        spellCheck={false}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={Boolean(error) || undefined}
        className={clsx('w-full resize-y font-mono text-[0.8125rem]', error && '!border-red-500')}
      />
      {error ? <FieldError>{error}</FieldError> : <Help>{help}</Help>}
    </div>
  );
}

// ── The sections ────────────────────────────────────────────────────────────────────────────────

interface IAdvancedProps {
  form: IFormState;
  errors: Record<string, string>;
  open: SectionKey | null;
  onOpen: (section: SectionKey | null) => void;
  onChange: (patch: Partial<IFormState>) => void;
}

export default function AdvancedSections({ form, errors, open, onOpen, onChange }: IAdvancedProps): ReactElement {
  const onMetadata = (patch: Partial<IMetadataState>): void => onChange({ metadata: { ...form.metadata, ...patch } });

  const body: Record<SectionKey, ReactNode> = {
    sqllab: (
      <div className="space-y-3.5">
        <Option
          flag="expose_in_sqllab"
          label="Available in the SQL editor"
          help="Shows up in the source picker there."
          form={form}
          onMetadata={onMetadata}
        />
        {form.metadata.expose_in_sqllab && (
          <>
            <Option
              indent
              flag="allow_ctas"
              label="Allow CREATE TABLE AS"
              help="CTAS statements may run."
              form={form}
              onMetadata={onMetadata}
            />
            <Option
              indent
              flag="allow_cvas"
              label="Allow CREATE VIEW AS"
              help="CVAS statements may run."
              form={form}
              onMetadata={onMetadata}
            />
            <Option
              indent
              flag="allow_ddl_dml"
              label="Allow DDL and DML"
              help="Queries may modify data or change the schema."
              form={form}
              onMetadata={onMetadata}
            />
          </>
        )}
        <Option
          flag="enable_query_cost_estimation"
          label="Estimate query cost"
          help="If the database allows it."
          form={form}
          onMetadata={onMetadata}
        />
        <Option
          flag="allow_explore"
          label="Allow exploring its datasets"
          help="Members can build charts on its datasets."
          form={form}
          onMetadata={onMetadata}
        />
        <Option
          flag="disable_sql_lab_preview_queries"
          label="No automatic data previews"
          help="The SQL editor won't fetch sample rows unless you ask."
          form={form}
          onMetadata={onMetadata}
        />
        <Option
          flag="enable_schema_row_expansion"
          label="Expand rows in schemas"
          help="Shows more detail for rows and schemas."
          form={form}
          onMetadata={onMetadata}
        />
      </div>
    ),
    performance: (
      <div className="space-y-4">
        <Seconds
          name="chart_cache_timeout"
          label="Chart cache timeout"
          help="How many seconds a chart's result stays cached. 0 keeps it forever; -1 turns caching off."
          form={form}
          errors={errors}
          onMetadata={onMetadata}
        />
        <Seconds
          name="schema_cache_timeout"
          label="Schema cache timeout"
          help="How many seconds the list of schemas stays cached. Leave empty to keep it forever."
          form={form}
          errors={errors}
          onMetadata={onMetadata}
        />
        <Seconds
          name="table_cache_timeout"
          label="Table cache timeout"
          help="How many seconds the list of tables stays cached. Leave empty to keep it forever."
          form={form}
          errors={errors}
          onMetadata={onMetadata}
        />
        <Option
          flag="asynchronous_query_execution"
          label="Run queries asynchronously"
          help="Uses background workers if you have them."
          form={form}
          onMetadata={onMetadata}
        />
        <Option
          flag="cancel_query_on_window_unload"
          label="Stop queries when the tab closes"
          help="If the database allows it."
          form={form}
          onMetadata={onMetadata}
        />
      </div>
    ),
    security: (
      <div className="space-y-4">
        <JsonArea
          label="Secure extra"
          help="More connection settings in JSON, for drivers such as Hive, Presto, BigQuery or SQLAlchemy."
          value={form.secureExtra}
          error={errors.secure_extra}
          onChange={(secureExtra) => onChange({ secureExtra })}
        />
        <Option
          flag="impersonate_user"
          label="Impersonate the signed-in member"
          help="Only on Google Sheets, Hive, Drill, Presto or Trino."
          form={form}
          onMetadata={onMetadata}
        />
        <Option
          flag="allow_file_upload"
          label="Accept file uploads"
          help="If the database allows it."
          form={form}
          onMetadata={onMetadata}
        />
      </div>
    ),
    other: (
      <div className="space-y-4">
        <JsonArea
          label="Metadata parameters"
          help="Passed to SQLAlchemy MetaData as keyword arguments."
          value={form.metadataParams}
          error={errors['extra_json.metadata_params']}
          onChange={(metadataParams) => onChange({ metadataParams })}
        />
        <JsonArea
          label="Engine parameters"
          help="Passed to SQLAlchemy create_engine as keyword arguments."
          value={form.engineParams}
          error={errors['extra_json.engine_params']}
          onChange={(engineParams) => onChange({ engineParams })}
        />
        <VersionField value={form.version} onChange={(version) => onChange({ version })} />
      </div>
    )
  };

  return (
    <section aria-label="Advanced">
      <p className="mb-2 text-xs font-bold tracking-[0.06em] text-gray-500 uppercase">Advanced</p>
      <div className="space-y-2.5">
        {SECTIONS.map((section) => {
          const isOpen = open === section.key;
          const Chevron = isOpen ? ChevronUp : ChevronDown;
          return (
            <div key={section.key} className="overflow-hidden rounded-xl border border-gray-200 bg-white">
              <button
                type="button"
                aria-expanded={isOpen}
                onClick={() => onOpen(isOpen ? null : section.key)}
                className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left hover:bg-gray-50"
              >
                <span className="min-w-0">
                  <span className="block text-sm font-bold text-gray-900">{section.title}</span>
                  <span className="block text-[0.8125rem] text-gray-500">{section.subtitle}</span>
                </span>
                <Chevron className="h-4 w-4 flex-none text-gray-500" aria-hidden />
              </button>
              {isOpen && <div className="border-t border-gray-200 px-4 py-4">{body[section.key]}</div>}
            </div>
          );
        })}
      </div>
    </section>
  );
}

function VersionField({ value, onChange }: { value: string; onChange: (value: string) => void }): ReactElement {
  const id = useId();
  return (
    <div>
      <UpperLabel htmlFor={id}>Version</UpperLabel>
      <input
        id={id}
        placeholder="Optional"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-10 w-full text-sm"
      />
      <Help>The engine&apos;s version, if it matters.</Help>
    </div>
  );
}
