/**
 * The form that makes or edits a public link (plan 06, 3.4) or an embed (3.7, with per-viewer rows 3.8).
 *
 * Public link: name, role, the amber warning, "Filters on the link" (editable, locked to the values set on
 * the dashboard now, or fixed), password, expiry and the PDF switch. Embed: trusted sites, name, expiry,
 * role, the warning, "Filters can't be changed" and "Limit each viewer to their own rows" with
 * its column. The server checks everything again; its message lands under the field it is about.
 */
import { ReactElement, useId, useMemo, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert, PasswordInput, TextInput } from '../../shared/ui/field';
import { Radio, Warning } from './share-ui';
import {
  createLink,
  ShareLink,
  ShareLinkIn,
  ShareLinkPatch,
  ShareLinkSaved,
  ShareOptions,
  updateLink
} from './sharing-api';
import {
  defaultName,
  ExpiresIn,
  expiryChoices,
  fieldError,
  FiltersMode,
  FormField,
  formatWhen,
  LinkKind,
  missingWarning,
  ROLE_RULES_WARNING,
  setFilterValues
} from './sharing-logic';

const KEEP = 'keep';
const SITES_HELP =
  'The site’s address only, like https://www.example.com. Use https://*.example.com for every subdomain. A browser will show the board on these sites and no others.';
const WARNING: Record<LinkKind, string> = {
  public:
    'Anyone with the link sees what this role sees, without signing in. Pick the role with the least access that still shows what you mean to share.',
  embed:
    'Anyone who sees the embedded page sees what this role sees, without signing in. Pick the role with the least access that still shows what you mean to share.'
};

export function LinkForm({
  kind,
  dashboardId,
  options,
  filters,
  link,
  onSaved,
  onCancel
}: {
  kind: LinkKind;
  dashboardId: number;
  options: ShareOptions;
  /** The filter values set on the board now. */
  filters: Record<string, unknown>;
  /** Editing this link (else a new one). */
  link?: ShareLink;
  onSaved: (saved: ShareLinkSaved, created: boolean) => void;
  onCancel: () => void;
}): ReactElement {
  const id = useId();
  const setValues = useMemo(() => setFilterValues(filters), [filters]);
  const canLock = Object.keys(setValues).length > 0 || link?.filters_mode === 'locked';
  const firstRole = options.roles.find((r) => r.can_open);

  const [name, setName] = useState(link?.name ?? '');
  const [roleId, setRoleId] = useState(String(link?.role?.id ?? options.default_role_id ?? firstRole?.id ?? ''));
  const [mode, setMode] = useState<FiltersMode>((link?.filters_mode as FiltersMode | undefined) ?? 'editable');
  const [password, setPassword] = useState('');
  const [dropPassword, setDropPassword] = useState(false);
  const [expires, setExpires] = useState<string>(link?.expires_at ? KEEP : 'never');
  const [download, setDownload] = useState(link?.allow_download ?? false);
  const [sites, setSites] = useState((link?.trusted_origins ?? []).join('\n'));
  const [viewerOn, setViewerOn] = useState(link?.viewer_rows.enabled ?? false);
  const [column, setColumn] = useState(link?.viewer_rows.columns?.[0] ?? '');
  const [errors, setErrors] = useState<Partial<Record<FormField, string>>>({});
  const [saving, setSaving] = useState(false);

  const role = options.roles.find((r) => String(r.id) === roleId);
  const columns = options.viewer.columns;
  const chosenColumn = columns.find((c) => c.name === column);
  const siteLines = sites.split('\n').map((line) => line.trim());
  const hasSite = siteLines.some(Boolean);

  const expiryOptions = [
    ...(link?.expires_at ? [{ value: KEEP, label: `Unchanged (${formatWhen(link.expires_at)})` }] : []),
    ...expiryChoices(options.max_expiry_days).map((choice) => ({ value: choice.value, label: choice.label }))
  ];
  const roleOptions = options.roles.map((r) => ({
    value: String(r.id),
    label: r.can_open ? r.name : `${r.name} (can’t open boards)`,
    disabled: !r.can_open
  }));

  const body = (): ShareLinkIn | ShareLinkPatch => {
    const common = {
      name: name.trim() || null,
      role_id: Number(roleId),
      filters_mode: mode
    };
    const expiry = expires === KEEP ? {} : { expires_in: expires as ExpiresIn };
    if (kind === 'public') {
      // Locked values: the ones set now; editing a locked link with nothing set keeps its stored values.
      const state = mode === 'locked' && Object.keys(setValues).length > 0 ? { filter_state: setValues } : {};
      const secret = password ? { password } : dropPassword ? { password: null } : {};
      return { ...common, ...state, ...secret, ...expiry, allow_download: download };
    }
    return {
      ...common,
      ...expiry,
      allow_download: false,
      trusted_origins: siteLines.filter(Boolean),
      viewer_rows: { enabled: viewerOn, columns: viewerOn && column ? [column] : [] }
    };
  };

  const save = async (): Promise<void> => {
    setErrors({});
    if (kind === 'embed' && viewerOn && !column) {
      setErrors({ viewer: 'Choose the column that limits each viewer’s rows.' });
      return;
    }
    setSaving(true);
    try {
      const saved = link
        ? await updateLink(link.id, body() as ShareLinkPatch)
        : await createLink(dashboardId, { ...(body() as Omit<ShareLinkIn, 'kind'>), kind });
      onSaved(saved, !link);
    } catch (caught) {
      const { field, message } = fieldError(caught);
      setErrors({ [field]: message });
    } finally {
      setSaving(false);
    }
  };

  const nameField = (
    <div>
      <FieldLabel htmlFor={`${id}-name`}>Name (only you see it)</FieldLabel>
      <TextInput
        id={`${id}-name`}
        value={name}
        maxLength={80}
        placeholder={defaultName(kind)}
        onChange={(event) => setName(event.target.value)}
        className="!h-10 text-sm"
      />
    </div>
  );
  const roleField = (
    <div>
      <FieldLabel htmlFor={`${id}-role`}>Visitors see data as this role</FieldLabel>
      <Select id={`${id}-role`} value={roleId} options={roleOptions} onChange={setRoleId} className="!h-10 text-sm" />
      <FieldError>{errors.role}</FieldError>
    </div>
  );
  const expiresField = (
    <div>
      <FieldLabel htmlFor={`${id}-expires`}>Expires</FieldLabel>
      <Select
        id={`${id}-expires`}
        value={expires}
        options={expiryOptions}
        onChange={setExpires}
        className="!h-10 text-sm"
      />
      <FieldError>{errors.expires}</FieldError>
    </div>
  );

  return (
    <form
      className="space-y-4 rounded-lg border border-gray-200 bg-white p-4"
      aria-label={link ? `Edit ${link.name || defaultName(kind)}` : kind === 'public' ? 'New public link' : 'New embed'}
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <FormAlert>{errors.form}</FormAlert>

      {kind === 'embed' && (
        <div>
          <FieldLabel htmlFor={`${id}-sites`}>Trusted sites: where it may be shown (one per line)</FieldLabel>
          <textarea
            id={`${id}-sites`}
            rows={3}
            value={sites}
            spellCheck={false}
            placeholder={'https://www.example.com\nhttps://*.example.org'}
            aria-invalid={Boolean(errors.sites) || undefined}
            onChange={(event) => setSites(event.target.value)}
            className="w-full resize-y font-mono text-sm"
          />
          {errors.sites ? <FieldError>{errors.sites}</FieldError> : <FieldHelp>{SITES_HELP}</FieldHelp>}
        </div>
      )}

      {kind === 'public' ? (
        <div className="grid gap-4 sm:grid-cols-2">
          {nameField}
          {roleField}
        </div>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2">
            {nameField}
            {expiresField}
          </div>
          {roleField}
        </>
      )}

      <Warning>{WARNING[kind]}</Warning>

      {kind === 'public' ? (
        <>
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium text-gray-900">Filters on the link</legend>
            <div className="space-y-2">
              <Radio
                name={`${id}-mode`}
                value="editable"
                checked={mode === 'editable'}
                onChange={() => setMode('editable')}
              >
                Filters stay editable
              </Radio>
              <Radio
                name={`${id}-mode`}
                value="locked"
                checked={mode === 'locked'}
                disabled={!canLock}
                hint={canLock ? undefined : 'Set some filters on the board first.'}
                onChange={() => setMode('locked')}
              >
                Lock the filters I&apos;ve set
              </Radio>
              <Radio name={`${id}-mode`} value="fixed" checked={mode === 'fixed'} onChange={() => setMode('fixed')}>
                Filters can&apos;t be changed
              </Radio>
            </div>
            <FieldError>{errors.filters}</FieldError>
          </fieldset>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel htmlFor={`${id}-password`}>Password (optional)</FieldLabel>
              <PasswordInput
                id={`${id}-password`}
                value={password}
                autoComplete="new-password"
                placeholder={link?.has_password && !dropPassword ? 'Unchanged' : undefined}
                invalid={Boolean(errors.password)}
                onChange={(event) => {
                  setPassword(event.target.value);
                  if (event.target.value) setDropPassword(false);
                }}
                className="!h-10 text-sm"
              />
              <FieldError>{errors.password}</FieldError>
              {link?.has_password && !password && (
                <label className="mt-1.5 flex items-center gap-2 text-xs text-gray-600">
                  <input
                    type="checkbox"
                    checked={dropPassword}
                    onChange={(event) => setDropPassword(event.target.checked)}
                    className="accent-blue-600"
                  />
                  Remove the password
                </label>
              )}
            </div>
            {expiresField}
          </div>
          <SwitchRow label="Let visitors download a PDF" checked={download} onChange={setDownload} />
        </>
      ) : (
        <>
          <SwitchRow
            label="Filters can't be changed"
            checked={mode === 'fixed'}
            onChange={(on) => setMode(on ? 'fixed' : 'editable')}
          />
          <SwitchRow label="Limit each viewer to their own rows" checked={viewerOn} onChange={setViewerOn} />
          {viewerOn && (
            <div className="space-y-3 rounded-md border border-gray-200 bg-gray-50 p-3">
              <div>
                <FieldLabel htmlFor={`${id}-column`}>Limit rows by</FieldLabel>
                <Select
                  id={`${id}-column`}
                  value={column}
                  placeholder="Choose a column"
                  options={columns.map((c) => ({
                    value: c.name,
                    label: `${c.name} (in ${c.charts} of ${options.viewer.chart_count} charts)`
                  }))}
                  onChange={setColumn}
                  className="!h-10 text-sm"
                />
                {errors.viewer ? (
                  <FieldError>{errors.viewer}</FieldError>
                ) : (
                  <FieldHelp>
                    Your server signs a token for each viewer with their value of this column. Charts and filter lists
                    then show only that viewer&apos;s rows.
                  </FieldHelp>
                )}
              </div>
              {missingWarning(chosenColumn) && <Warning>{missingWarning(chosenColumn)}</Warning>}
              {role && role.row_rules.length > 0 && <Warning>{ROLE_RULES_WARNING}</Warning>}
            </div>
          )}
        </>
      )}

      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" loading={saving} disabled={kind === 'embed' && !hasSite}>
          {link ? 'Save changes' : kind === 'public' ? 'Create link' : 'Create embed'}
        </Button>
      </div>
    </form>
  );
}

function SwitchRow({
  label,
  checked,
  onChange
}: {
  label: string;
  checked: boolean;
  onChange: (on: boolean) => void;
}): ReactElement {
  return (
    <div className="flex items-center justify-between gap-4">
      <span className="text-sm text-gray-800">{label}</span>
      <Switch checked={checked} onChange={onChange} label={label} />
    </div>
  );
}
