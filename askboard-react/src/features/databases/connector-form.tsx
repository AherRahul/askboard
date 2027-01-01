/**
 * The connector form (plan 01, 3.12 to 3.20): one frame for every type, its fields drawn from the type
 * registry. Create mode ends in "Connect"; edit mode ("Edit {name}") in "Save". Server types send JSON;
 * file types send the file as multipart, with an upload progress bar in the drop zone.
 *
 * Inside a dialog: a fixed header, one scroll area (fields, SSL row, ADVANCED, the test banner, an
 * error banner) and a fixed footer (Phase 00 modal contract).
 */
import clsx from 'clsx';
import { AlertTriangle, ArrowLeft, CircleAlert, CircleCheck, Construction } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useId, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select } from '../../shared/ui/controls';
import { FieldError, FieldLabel, PasswordInput } from '../../shared/ui/field';
import { DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { FieldNote, OAuthField } from '../app-connectors/app-fields';
import AdvancedSections from './advanced-sections';
import { IconTile } from './connection-visuals';
import {
  createConnection,
  ReplaceFileReply,
  replaceFile,
  testForm,
  testSaved,
  testUpload,
  updateConnection,
  uploadConnection
} from './databases-api';
import {
  checkAdvanced,
  ConnectionDetail,
  ConnectionType,
  emptyForm,
  extraBody,
  formBody,
  formFromDetail,
  IFormState,
  isFileType,
  isSecret,
  metadataBody,
  nameFromFile,
  requiredFilled,
  SectionKey,
  sectionOfError,
  secureExtraBody,
  TestResult,
  tlsModeLabel,
  TypeField,
  visibleFields,
  withoutKey
} from './databases-logic';
import DropZone from './drop-zone';

const LATER_NOTE = "This connector isn't available in this version.";
export const KEEP_SAVED = 'Leave blank to keep the saved one';
const SSL_LABEL = 'Encrypt the connection (SSL/TLS)';

/** Errors about the file itself show in the drop zone; everything else above the footer. */
const FILE_ERROR_CODES = new Set([
  'file_too_large',
  'file_type_mismatch',
  'wrong_extension',
  'file_unreadable',
  'file_empty',
  'upload_required'
]);

// ── Header and footer ───────────────────────────────────────────────────────────────────────────

export function FormHeader({ type, title }: { type: ConnectionType; title: string }): ReactElement {
  return (
    <div className="flex flex-none items-center gap-3 px-6 pt-6 pr-14 pb-4">
      <IconTile icon={type.icon} />
      <div className="min-w-0">
        <DialogTitle className="truncate text-lg font-bold text-gray-900">{title}</DialogTitle>
        <DialogDescription className="text-sm text-gray-500">{type.description}</DialogDescription>
      </div>
    </div>
  );
}

function ChangeDatabase({ onClick }: { onClick: () => void }): ReactElement {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex items-center gap-2 rounded-md px-2 py-1.5 text-sm font-semibold text-gray-800 hover:bg-gray-100"
    >
      <ArrowLeft className="h-4 w-4" aria-hidden />
      Change source
    </button>
  );
}

/**
 * A type the server marks `available: false`: the type's header and a note instead of fields (plan 4.14). Every
 * type in the registry is available today, so this shows only if one is switched off again.
 */
export function LaterConnector({
  type,
  onChangeDatabase
}: {
  type: ConnectionType;
  onChangeDatabase?: () => void;
}): ReactElement {
  return (
    <>
      <FormHeader type={type} title={type.label} />
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-4">
        <div className="flex items-center gap-3 rounded-xl border border-gray-200 bg-gray-100 px-4 py-5 text-sm text-gray-700">
          <Construction className="h-5 w-5 flex-none text-gray-500" aria-hidden />
          {LATER_NOTE}
        </div>
      </div>
      {onChangeDatabase && (
        <div className="flex flex-none items-center border-t border-gray-200 bg-white px-6 py-3">
          <ChangeDatabase onClick={onChangeDatabase} />
        </div>
      )}
    </>
  );
}

// ── Type fields ─────────────────────────────────────────────────────────────────────────────────

const WIDTH: Record<string, string> = { full: 'sm:col-span-6', half: 'sm:col-span-3', third: 'sm:col-span-2' };

function TypeFieldInput({
  field,
  dbType,
  value,
  error,
  savedSecret,
  onChange
}: {
  field: TypeField;
  dbType: string;
  value: string;
  error?: string;
  savedSecret: boolean;
  onChange: (value: string) => void;
}): ReactElement {
  const id = useId();
  // Phase 13 app connectors: the "Your own account" sign-in and the open-link caution (plan 13, 3.13).
  if (field.kind === 'note') return <FieldNote field={field} />;
  if (field.kind === 'oauth') {
    return <OAuthField id={id} dbType={dbType} field={field} value={value} error={error} onChange={onChange} />;
  }
  const describedBy = error ? `${id}-error` : field.help ? `${id}-help` : undefined;
  const common = { id, 'aria-invalid': Boolean(error) || undefined, 'aria-describedby': describedBy };
  const placeholder = isSecret(field) && savedSecret ? KEEP_SAVED : (field.placeholder ?? undefined);
  let control: ReactNode;
  if (field.kind === 'select') {
    control = (
      <Select
        id={id}
        value={value}
        options={field.options ?? []}
        onChange={onChange}
        aria-label={field.label}
        className="!h-10 !text-sm"
      />
    );
  } else if (field.kind === 'secret_text') {
    control = (
      <textarea
        {...common}
        rows={field.rows ?? 5}
        spellCheck={false}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={clsx('w-full resize-y font-mono text-[0.8125rem]', error && '!border-red-500')}
      />
    );
  } else if (field.kind === 'secret') {
    control = (
      <PasswordInput
        {...common}
        autoComplete="new-password"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        invalid={Boolean(error)}
        className="!h-10 !text-sm"
      />
    );
  } else {
    control = (
      <input
        {...common}
        type="text"
        inputMode={field.kind === 'port' ? 'numeric' : field.kind === 'number' ? 'decimal' : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={clsx('h-10 w-full text-sm', error && '!border-red-500')}
      />
    );
  }
  return (
    <div className={clsx('col-span-6', WIDTH[field.width] ?? WIDTH.full)}>
      <FieldLabel htmlFor={id}>{field.label}</FieldLabel>
      {control}
      {error ? (
        <FieldError id={`${id}-error`}>{error}</FieldError>
      ) : field.help ? (
        <p id={`${id}-help`} className="mt-1.5 text-[0.78125rem] leading-snug text-gray-500">
          {field.help}
        </p>
      ) : null}
    </div>
  );
}

// ── Banners ─────────────────────────────────────────────────────────────────────────────────────

export function TestBanner({ result }: { result: TestResult }): ReactElement {
  const Icon = result.ok ? CircleCheck : CircleAlert;
  return (
    <div
      role="status"
      className={clsx(
        'flex items-start gap-2.5 rounded-lg border px-3.5 py-3 text-[0.8125rem] leading-snug',
        result.ok ? 'border-green-200 bg-green-100/70 text-green-800' : 'border-red-200 bg-red-100/70 text-red-700'
      )}
    >
      <Icon className="mt-px h-4 w-4 flex-none" aria-hidden />
      <span>{result.message}</span>
    </div>
  );
}

function ColumnChangesWarning({ reply }: { reply: ReplaceFileReply }): ReactElement {
  const changes = reply.column_changes;
  const typeChanged = changes.type_changed.map((item) => `${item.name} (${item.from} to ${item.to})`);
  return (
    <div
      role="status"
      className="rounded-lg border border-amber-600/40 bg-amber-600/10 px-3.5 py-3 text-[0.8125rem] text-amber-700"
    >
      <p className="flex items-center gap-2 font-bold">
        <AlertTriangle className="h-4 w-4 flex-none" aria-hidden />
        The new file&apos;s columns differ from the old one.
      </p>
      <ul className="mt-1.5 list-disc space-y-0.5 pl-9">
        {changes.added.length > 0 && <li>Added: {changes.added.join(', ')}</li>}
        {changes.removed.length > 0 && <li>Removed: {changes.removed.join(', ')}</li>}
        {typeChanged.length > 0 && <li>Type changed: {typeChanged.join(', ')}</li>}
      </ul>
      <p className="mt-1.5">
        {reply.connection.datasets_count > 0
          ? `Check the ${reply.connection.datasets_count === 1 ? 'dataset' : `${reply.connection.datasets_count} datasets`} on this connection: charts using a removed column stop working.`
          : 'No datasets use this connection yet.'}
      </p>
    </div>
  );
}

// ── The form ────────────────────────────────────────────────────────────────────────────────────

export interface IConnectorFormProps {
  type: ConnectionType;
  /** Present in edit mode. */
  detail?: ConnectionDetail;
  /** Create mode: back to the picker. */
  onChangeDatabase?: () => void;
  /** Saved: close the dialog and raise this toast. */
  onDone: (toastMessage: string) => void;
  /** A test of a saved connection changed its status: refresh the list. */
  onTested?: () => void;
  onDirtyChange: (dirty: boolean) => void;
}

export default function ConnectorForm({
  type,
  detail,
  onChangeDatabase,
  onDone,
  onTested,
  onDirtyChange
}: IConnectorFormProps): ReactElement {
  const editing = Boolean(detail);
  const isFile = isFileType(type);
  const initial = useMemo(() => (detail ? formFromDetail(type, detail) : emptyForm(type)), [type, detail]);
  const [form, setForm] = useState<IFormState>(initial);
  const [file, setFile] = useState<File | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [fileError, setFileError] = useState<string | undefined>();
  const [formError, setFormError] = useState<string | null>(null);
  const [openSection, setOpenSection] = useState<SectionKey | null>(null);
  const [result, setResult] = useState<TestResult | null>(null);
  const [testToken, setTestToken] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);
  const [replaced, setReplaced] = useState<ReplaceFileReply | null>(null);
  const bannerRef = useRef<HTMLDivElement>(null);
  const nameId = useId();

  const dirty = file !== null || JSON.stringify(form) !== JSON.stringify(initial);
  useEffect(() => onDirtyChange(dirty && !replaced), [dirty, replaced, onDirtyChange]);

  // Bring the test result or an error into view, since the body scrolls under the fixed footer and could hide it.
  useEffect(() => {
    if (result || formError) bannerRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [result, formError]);

  const savedSecrets = detail?.secrets_set ?? [];
  const canSubmit = requiredFilled(type, form, {
    secretsSet: savedSecrets,
    hasFile: Boolean(file) || Boolean(detail?.file_name)
  });
  const busy = testing || saving;

  /** Any change to how to connect makes the last test stale. */
  const update = (patch: Partial<IFormState>, connectionChanged = true): void => {
    setForm((current) => ({ ...current, ...patch }));
    if (connectionChanged) {
      setResult(null);
      setTestToken(null);
    }
  };

  const setValue = (name: string, value: string): void => {
    update({ values: { ...form.values, [name]: value } });
    setErrors((current) => withoutKey(current, name));
  };

  const chooseFile = (chosen: File | null): void => {
    setFile(chosen);
    setFileError(undefined);
    setResult(null);
    if (chosen && !form.name.trim()) update({ name: nameFromFile(chosen.name) }, false);
  };

  /** Field errors under their fields (opening the ADVANCED card that holds one); the rest in a banner. */
  const showError = (error: unknown): void => {
    if (!(error instanceof ApiError)) {
      setFormError(error instanceof Error ? error.message : String(error));
      return;
    }
    if (FILE_ERROR_CODES.has(error.code)) {
      setFileError(error.message);
      return;
    }
    if (error.code === 'engine_param_not_allowed') {
      setErrors({ 'extra_json.engine_params': error.message });
      setOpenSection('other');
      return;
    }
    const fields = error.fields;
    if (Object.keys(fields).length > 0) {
      setErrors(fields);
      const section = Object.keys(fields).map(sectionOfError).find(Boolean);
      if (section) setOpenSection(section);
      const known = new Set(['name', ...type.fields.map((field) => field.name), 'tls_mode']);
      const unplaced = Object.entries(fields).filter(([key]) => !known.has(key) && !sectionOfError(key));
      setFormError(unplaced.length ? unplaced.map(([, message]) => message).join(' ') : null);
      return;
    }
    setFormError(error.message);
  };

  /** The browser's own checks of ADVANCED; false (and the section opened) when one fails. */
  const advancedOk = (): boolean => {
    const found = checkAdvanced(form);
    if (Object.keys(found).length === 0) return true;
    setErrors(found);
    const section = Object.keys(found).map(sectionOfError).find(Boolean);
    if (section) setOpenSection(section);
    return false;
  };

  const clearMessages = (): void => {
    setErrors({});
    setFormError(null);
    setFileError(undefined);
  };

  const runTest = async (): Promise<void> => {
    clearMessages();
    setResult(null);
    setTesting(true);
    try {
      let reply: TestResult;
      if (isFile) {
        if (file) reply = await testUpload(type, file);
        else reply = await testSaved(detail!.id);
        if (!file) onTested?.();
      } else {
        reply = await testForm({ ...formBody(type, form), ...(detail ? { connection_id: detail.id } : {}) });
        setTestToken(reply.ok ? reply.test_token : null);
      }
      setResult(reply);
    } catch (error) {
      showError(error);
    } finally {
      setTesting(false);
    }
  };

  const submit = async (): Promise<void> => {
    clearMessages();
    if (!advancedOk()) return;
    setSaving(true);
    try {
      if (isFile) await submitFile();
      else await submitServer();
    } catch (error) {
      showError(error);
    } finally {
      setSaving(false);
      setProgress(null);
    }
  };

  const submitServer = async (): Promise<void> => {
    const body = { ...formBody(type, form), ...(testToken ? { test_token: testToken } : {}) };
    if (detail) {
      await updateConnection(detail.id, body);
      onDone('Source updated');
    } else {
      await createConnection(body);
      onDone('Source connected');
    }
  };

  const submitFile = async (): Promise<void> => {
    const metadata = metadataBody(form.metadata);
    const extra = extraBody(form);
    const secureExtra = secureExtraBody(form);
    if (!detail) {
      setProgress(0);
      await uploadConnection({ name: form.name.trim(), type, file: file!, metadata, extra, secureExtra }, setProgress);
      onDone('Source connected');
      return;
    }
    // Edit: the name and settings first (a taken name stops here, before the data changes), then the file.
    await updateConnection(detail.id, {
      name: form.name.trim(),
      db_type: type.db_type,
      metadata_json: metadata,
      extra_json: extra,
      ...(secureExtra ? { secure_extra: secureExtra } : {})
    });
    if (!file) {
      onDone('Source updated');
      return;
    }
    setProgress(0);
    const reply = await replaceFile(detail.id, file, setProgress);
    const changes = reply.column_changes;
    if (changes.added.length || changes.removed.length || changes.type_changed.length) {
      // Saved, but worth reading before the dialog closes.
      setReplaced(reply);
      setFile(null);
      onTested?.();
      return;
    }
    onDone('Source updated');
  };

  if (!type.available) return <LaterConnector type={type} onChangeDatabase={onChangeDatabase} />;

  return (
    <>
      <FormHeader type={type} title={detail ? `Edit ${detail.name}` : type.label} />
      <form
        className="flex min-h-0 flex-1 flex-col"
        onSubmit={(event) => {
          event.preventDefault();
          if (canSubmit && !busy && !replaced) void submit();
        }}
        noValidate
      >
        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 pt-1 pb-5">
          <div>
            <FieldLabel htmlFor={nameId}>Name</FieldLabel>
            <input
              id={nameId}
              type="text"
              autoFocus
              maxLength={255}
              placeholder="Production DB"
              value={form.name}
              onChange={(event) => {
                update({ name: event.target.value }, false);
                setErrors((current) => withoutKey(current, 'name'));
              }}
              aria-invalid={Boolean(errors.name) || undefined}
              className={clsx('h-10 w-full text-sm', errors.name && '!border-red-500')}
            />
            <FieldError>{errors.name}</FieldError>
          </div>

          {isFile ? (
            <DropZone
              type={type}
              file={file}
              savedFileName={detail?.file_name}
              onFile={chooseFile}
              error={fileError}
              progress={progress}
              disabled={busy}
            />
          ) : (
            <>
              <div className="grid grid-cols-6 gap-x-3 gap-y-4">
                {visibleFields(type, form.values).map((field) => (
                  <TypeFieldInput
                    key={field.name}
                    field={field}
                    dbType={type.db_type}
                    value={form.values[field.name] ?? ''}
                    error={errors[field.name]}
                    savedSecret={savedSecrets.includes(field.name)}
                    onChange={(value) => setValue(field.name, value)}
                  />
                ))}
              </div>
              {type.setup && <p className="-mt-1 text-[0.78125rem] leading-snug text-gray-500">{type.setup}</p>}
              {type.shows_tls && (
                <SslRow type={type} form={form} error={errors.tls_mode} onChange={(patch) => update(patch)} />
              )}
            </>
          )}

          <AdvancedSections
            form={form}
            errors={errors}
            open={openSection}
            onOpen={setOpenSection}
            onChange={(patch) => {
              const touchesConnection = 'engineParams' in patch || 'secureExtra' in patch;
              update(patch, touchesConnection);
              setErrors({});
            }}
          />

          <div ref={bannerRef} className="space-y-3 empty:hidden">
            {result && <TestBanner result={result} />}
            {replaced && <ColumnChangesWarning reply={replaced} />}
            {formError && (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-100/70 px-3.5 py-3 text-[0.8125rem] text-red-700"
              >
                <CircleAlert className="mt-px h-4 w-4 flex-none" aria-hidden />
                <span>{formError}</span>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-none flex-wrap items-center justify-between gap-3 border-t border-gray-200 bg-white px-6 py-3">
          <div>{!editing && onChangeDatabase && <ChangeDatabase onClick={onChangeDatabase} />}</div>
          <div className="ml-auto flex items-center gap-2">
            {replaced ? (
              <Button type="button" onClick={() => onDone('Source updated')}>
                Done
              </Button>
            ) : (
              <>
                <Button
                  type="button"
                  variant="outline"
                  loading={testing}
                  disabled={!canSubmit || saving}
                  onClick={() => void runTest()}
                  className={clsx(testing && '!border-blue-200 !bg-blue-50')}
                >
                  Test connection
                </Button>
                <Button type="submit" loading={saving} disabled={!canSubmit || testing}>
                  {editing ? 'Save' : 'Connect'}
                </Button>
              </>
            )}
          </div>
        </div>
      </form>
    </>
  );
}

function SslRow({
  type,
  form,
  error,
  onChange
}: {
  type: ConnectionType;
  form: IFormState;
  error?: string;
  onChange: (patch: Partial<IFormState>) => void;
}): ReactElement {
  const id = useId();
  return (
    <div className="rounded-xl border border-gray-200 bg-white px-4 py-3">
      <Checkbox id={id} round checked={form.tls} onChange={(tls) => onChange({ tls })}>
        <span className="font-medium text-gray-900">{SSL_LABEL}</span>
      </Checkbox>
      {form.tls && type.tls_modes.length > 0 && (
        <div className="mt-3 max-w-xs pl-7">
          <FieldLabel htmlFor={`${id}-mode`}>SSL mode</FieldLabel>
          <Select
            id={`${id}-mode`}
            value={form.tlsMode}
            options={type.tls_modes.map((mode) => ({ value: mode, label: tlsModeLabel(mode) }))}
            onChange={(tlsMode) => onChange({ tlsMode })}
            className="!h-10 !text-sm"
          />
          <FieldError>{error}</FieldError>
        </div>
      )}
    </div>
  );
}
