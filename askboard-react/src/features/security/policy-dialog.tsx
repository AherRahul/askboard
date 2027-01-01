/**
 * New rule / Edit rule, an access rule (plan 07, 3.12).
 *
 * A two-column grid (name, type, dataset, status), then "Applies to" (everyone, roles and members as removable
 * chips), then either the condition box (row rules: the textarea, the "Add a condition" builder, the variables
 * and the dataset's suggested conditions, checked against the server as the person types) or the columns box
 * (column rules: a checklist of the columns to hide), then "Test as a member", the description and the buttons.
 * The dialog scrolls inside; the buttons stay at the bottom.
 */
import { useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { Check, CheckCircle2, ChevronDown, Eye, KeyRound, Plus, Search, X } from 'lucide-react';
import { FormEvent, ReactElement, useMemo, useRef, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Checkbox, Select } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent, Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useDebounced } from '../../shared/utils/use-debounced';
import { DATASETS_KEY } from '../datasets/datasets-api';
import {
  appendCondition,
  buildCondition,
  conditionMessage,
  coverageHelp,
  coveredCount,
  insertAt,
  Operator,
  OPERATORS,
  PolicyType,
  previewSummary,
  STATUS_OPTIONS,
  TYPE_OPTIONS,
  valueCount,
  VARIABLES
} from './rls-logic';
import {
  createPolicy,
  Policy,
  PolicyIn,
  PolicyOptions,
  PolicyPreview,
  POLICIES_KEY,
  PolicyTarget,
  previewAsMember,
  updatePolicy,
  useConditionCheck,
  useDatasetColumns,
  usePolicyTemplates
} from './security-api';

export type PolicyDialogMode = { kind: 'create' } | { kind: 'edit'; policy: Policy };

const NAME_REQUIRED = 'Give the rule a name.';
const CONDITION_REQUIRED = 'Write a condition, or build one from a column.';
const COLUMNS_REQUIRED = 'Pick at least one column to hide.';
const NOBODY_WARNING = 'Saved. It covers nobody yet, so it has no effect.';
const HIDE_HELP =
  "People this rule covers won't see hidden columns anywhere: not in chart editors, previews, exports or AI answers.";

type Focus = 'condition' | 'value' | 'second';

export function PolicyDialog({
  mode,
  options,
  onClose
}: {
  mode: PolicyDialogMode;
  options: PolicyOptions;
  onClose: () => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const editing = mode.kind === 'edit' ? mode.policy : null;

  const [name, setName] = useState(editing?.name ?? '');
  const [policyType, setPolicyType] = useState<PolicyType>((editing?.policy_type as PolicyType) ?? 'rls');
  const [datasetId, setDatasetId] = useState<number>(editing?.dataset.id ?? options.datasets[0]?.id ?? 0);
  const [status, setStatus] = useState<'draft' | 'active'>(editing?.status === 'active' ? 'active' : 'draft');
  const [everyone, setEveryone] = useState(editing?.applies_to_everyone ?? false);
  const [targets, setTargets] = useState<PolicyTarget[]>(
    editing?.targets.map((target) => ({ type: target.type, id: target.id })) ?? []
  );
  const [condition, setCondition] = useState(editing?.condition ?? '');
  const [hidden, setHidden] = useState<string[]>(editing?.hidden_columns ?? []);
  const [description, setDescription] = useState(editing?.description ?? '');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  const columns = useDatasetColumns(datasetId);
  const templates = usePolicyTemplates(policyType === 'rls' ? datasetId : 0);
  const debounced = useDebounced(condition, 400);
  const check = useConditionCheck(datasetId, debounced, policyType === 'rls');

  const covered = coveredCount(everyone, targets, options.roles, options.members);
  const title = editing ? 'Edit rule' : 'New rule';

  /**
   * A setter that also clears the field's error from the last Save: the message is about the old value, and a
   * stale "Write a condition" would hide the live check of the one being typed.
   */
  const edits =
    <T,>(set: (value: T) => void, ...fieldNames: string[]) =>
    (value: T): void => {
      set(value);
      setErrors((current) =>
        fieldNames.some((field) => current[field])
          ? { ...current, ...Object.fromEntries(fieldNames.map((field) => [field, ''])) }
          : current
      );
    };

  const fields = (): PolicyIn => ({
    name: name.trim(),
    description: description.trim() || null,
    policy_type: policyType,
    dataset_id: datasetId || null,
    status,
    applies_to_everyone: everyone,
    targets,
    condition: policyType === 'rls' ? condition : null,
    hidden_columns: policyType === 'cls' ? hidden : null
  });

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!name.trim()) found.name = NAME_REQUIRED;
    if (policyType === 'rls' && !condition.trim()) found.condition = CONDITION_REQUIRED;
    if (policyType === 'cls' && hidden.length === 0) found.hidden_columns = COLUMNS_REQUIRED;
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    setSaving(true);
    try {
      const saved = editing ? await updatePolicy(editing.id, fields()) : await createPolicy(fields());
      toast.success(saved.status === 'active' && saved.covers_members === 0 ? NOBODY_WARNING : 'Rule saved.');
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: POLICIES_KEY }),
        queryClient.invalidateQueries({ queryKey: DATASETS_KEY })
      ]);
      onClose();
    } catch (caught) {
      setErrors(errorsFrom(caught, policyType));
    } finally {
      setSaving(false);
    }
  };

  const changeDataset = (value: string): void => {
    setDatasetId(Number(value));
    setHidden([]);
    setErrors((current) => ({ ...current, dataset_id: '', hidden_columns: '', condition: '' }));
  };

  const checkError =
    policyType === 'rls' && condition.trim() && check.data && !check.data.valid ? check.data.error : null;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        width="max-w-[48rem]"
        title={
          <span className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-blue-600" aria-hidden />
            {title}
          </span>
        }
      >
        <form onSubmit={(event) => void save(event)} className="flex min-h-0 flex-1 flex-col" noValidate>
          <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 pt-4 pb-2">
            <FormAlert>{errors.form}</FormAlert>
            <div className="grid gap-x-4 gap-y-5 sm:grid-cols-2">
              <div>
                <FieldLabel htmlFor="policy-name">Rule name</FieldLabel>
                <TextInput
                  id="policy-name"
                  autoFocus
                  value={name}
                  maxLength={120}
                  placeholder="e.g. Regional Sales Filter"
                  invalid={Boolean(errors.name)}
                  onChange={(event) => edits(setName, 'name')(event.target.value)}
                />
                <FieldError>{errors.name}</FieldError>
              </div>
              <div>
                <FieldLabel htmlFor="policy-type">Rule type</FieldLabel>
                <Select
                  id="policy-type"
                  value={policyType}
                  options={TYPE_OPTIONS}
                  onChange={(value) =>
                    edits(setPolicyType, 'condition', 'hidden_columns', 'policy_type')(value as PolicyType)
                  }
                />
              </div>
              <div>
                <FieldLabel htmlFor="policy-dataset">Target Dataset</FieldLabel>
                <Select
                  id="policy-dataset"
                  value={datasetId ? String(datasetId) : ''}
                  placeholder="Pick a dataset"
                  options={options.datasets.map((dataset) => ({ value: String(dataset.id), label: dataset.name }))}
                  onChange={changeDataset}
                />
                <FieldError>{errors.dataset_id}</FieldError>
              </div>
              <div>
                <FieldLabel htmlFor="policy-status">Status</FieldLabel>
                <Select
                  id="policy-status"
                  value={status}
                  options={STATUS_OPTIONS}
                  onChange={(value) => edits(setStatus, 'status', 'targets')(value as 'draft' | 'active')}
                />
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="policy-applies">Applies to</FieldLabel>
              <AppliesTo
                everyone={everyone}
                targets={targets}
                options={options}
                onEveryone={edits(setEveryone, 'targets')}
                onTargets={edits(setTargets, 'targets')}
              />
              {errors.targets ? (
                <FieldError>{errors.targets}</FieldError>
              ) : (
                <p className="mt-1.5 text-[0.8125rem] text-gray-500 italic">
                  {coverageHelp(everyone, targets.length, covered)}
                </p>
              )}
            </div>

            {policyType === 'rls' ? (
              <ConditionBox
                condition={condition}
                onCondition={edits(setCondition, 'condition')}
                columns={(columns.data ?? []).map((column) => column.column_name)}
                templates={templates.data ?? []}
                error={errors.condition || conditionMessage(checkError)}
                valid={Boolean(condition.trim() && check.data?.valid && debounced === condition)}
                checking={check.isFetching}
              />
            ) : (
              <ColumnsBox
                columns={(columns.data ?? []).map((column) => ({ name: column.column_name, type: column.data_type }))}
                loading={columns.isLoading}
                hidden={hidden}
                onHidden={edits(setHidden, 'hidden_columns')}
                error={errors.hidden_columns}
              />
            )}

            <TestAsMember policyId={editing?.id ?? null} fields={fields} options={options} />

            <div>
              <FieldLabel htmlFor="policy-description">Description (optional)</FieldLabel>
              <TextInput
                id="policy-description"
                value={description}
                maxLength={500}
                placeholder="Why this rule exists"
                invalid={Boolean(errors.description)}
                onChange={(event) => edits(setDescription, 'description')(event.target.value)}
              />
              <FieldError>{errors.description}</FieldError>
            </div>
          </div>
          <div className="flex justify-end gap-2 border-t border-gray-100 px-6 pt-4 pb-6">
            <Button type="button" variant="outline" onClick={onClose}>
              <X className="h-4 w-4" aria-hidden />
              Cancel
            </Button>
            <Button type="submit" loading={saving}>
              {!saving && <CheckCircle2 className="h-4 w-4" aria-hidden />}
              Save rule
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/**
 * The server's refusal as field errors: the plan's messages go under their fields, anything else on top. A
 * condition the parser refuses (or a column that isn't there) goes under the condition, or under the columns
 * list for a column rule.
 */
function errorsFrom(caught: unknown, policyType: PolicyType): Record<string, string> {
  if (!(caught instanceof ApiError)) return { form: caught instanceof Error ? caught.message : String(caught) };
  if (caught.code === 'validation_error') return { ...caught.fields };
  if (caught.code === 'invalid_condition' || caught.code === 'unknown_column') {
    const suggestion = typeof caught.details.suggestion === 'string' ? caught.details.suggestion : null;
    const message = conditionMessage({ message: caught.message, suggestion });
    return policyType === 'cls' ? { hidden_columns: message } : { condition: message };
  }
  if (caught.code === 'policy_name_taken') return { name: caught.message };
  return { form: caught.message };
}

// ── Applies to ──────────────────────────────────────────────────────────────────────────────────

function AppliesTo({
  everyone,
  targets,
  options,
  onEveryone,
  onTargets
}: {
  everyone: boolean;
  targets: PolicyTarget[];
  options: PolicyOptions;
  onEveryone: (on: boolean) => void;
  onTargets: (targets: PolicyTarget[]) => void;
}): ReactElement {
  const [query, setQuery] = useState('');
  const wanted = query.trim().toLowerCase();
  const has = (type: string, id: number): boolean => targets.some((t) => t.type === type && t.id === id);
  const toggle = (type: string, id: number): void =>
    onTargets(has(type, id) ? targets.filter((t) => !(t.type === type && t.id === id)) : [...targets, { type, id }]);

  const roles = options.roles.filter((role) => role.name.toLowerCase().includes(wanted));
  const members = options.members.filter((member) => `${member.name} ${member.email}`.toLowerCase().includes(wanted));
  const chips = [
    ...(everyone ? [{ key: 'everyone', label: 'Everyone', remove: () => onEveryone(false) }] : []),
    ...targets.map((target) => {
      const label =
        target.type === 'role'
          ? (options.roles.find((role) => role.id === target.id)?.name ?? 'Role')
          : (options.members.find((member) => member.id === target.id)?.name ?? 'Member');
      return { key: `${target.type}-${target.id}`, label, remove: () => toggle(target.type, target.id) };
    })
  ];

  return (
    <Popover>
      <div className="relative">
        <PopoverTrigger asChild>
          <button
            id="policy-applies"
            type="button"
            aria-label="Applies to"
            className="flex min-h-11 w-full items-center gap-2 rounded-md border border-gray-300 bg-white py-1.5 pr-9 pl-3 text-left text-[0.9375rem] shadow-xs focus:border-blue-600 focus:ring-3 focus:ring-blue-600/15 focus:outline-none"
          >
            {chips.length === 0 ? (
              <span className="text-gray-400">Add a role, a member or everyone...</span>
            ) : (
              <span className="flex flex-wrap gap-1.5">
                {chips.map((chip) => (
                  <span
                    key={chip.key}
                    className="inline-flex items-center gap-1 rounded-full bg-blue-50 py-0.5 pr-1 pl-2.5 text-sm font-medium text-blue-800"
                  >
                    {chip.label}
                    <span
                      role="button"
                      tabIndex={0}
                      aria-label={`Remove ${chip.label}`}
                      className="grid h-5 w-5 place-items-center rounded-full hover:bg-blue-100"
                      onClick={(event) => {
                        event.stopPropagation();
                        chip.remove();
                      }}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          event.stopPropagation();
                          chip.remove();
                        }
                      }}
                    >
                      <X className="h-3 w-3" aria-hidden />
                    </span>
                  </span>
                ))}
              </span>
            )}
          </button>
        </PopoverTrigger>
        <ChevronDown className="pointer-events-none absolute top-1/2 right-3 h-4 w-4 -translate-y-1/2 text-gray-500" />
      </div>
      <PopoverContent align="start" className="w-[var(--radix-popover-trigger-width)] p-2">
        <TextInput
          icon={Search}
          value={query}
          placeholder="Search roles and members..."
          aria-label="Search roles and members"
          className="!h-9 text-sm"
          onChange={(event) => setQuery(event.target.value)}
        />
        <div
          className="mt-2 max-h-72 overflow-y-auto"
          role="listbox"
          aria-label="Roles and members"
          aria-multiselectable
        >
          {(!wanted || 'everyone'.includes(wanted)) && (
            <Option selected={everyone} onClick={() => onEveryone(!everyone)} label="Everyone" />
          )}
          {roles.length > 0 && <GroupLabel>Roles</GroupLabel>}
          {roles.map((role) => (
            <Option
              key={`role-${role.id}`}
              selected={has('role', role.id)}
              onClick={() => toggle('role', role.id)}
              label={role.name}
              aside={`${role.members} ${role.members === 1 ? 'member' : 'members'}`}
            />
          ))}
          {members.length > 0 && <GroupLabel>Members</GroupLabel>}
          {members.map((member) => (
            <Option
              key={`user-${member.id}`}
              selected={has('user', member.id)}
              onClick={() => toggle('user', member.id)}
              label={member.name}
              aside={member.email}
            />
          ))}
          {wanted && roles.length === 0 && members.length === 0 && !'everyone'.includes(wanted) && (
            <p className="px-2.5 py-3 text-sm text-gray-500">No role or member matches.</p>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}

function GroupLabel({ children }: { children: string }): ReactElement {
  return <p className="px-2.5 pt-3 pb-1 text-xs font-semibold tracking-wide text-gray-500 uppercase">{children}</p>;
}

function Option({
  selected,
  onClick,
  label,
  aside
}: {
  selected: boolean;
  onClick: () => void;
  label: string;
  aside?: string;
}): ReactElement {
  return (
    <button
      type="button"
      role="option"
      aria-selected={selected}
      onClick={onClick}
      className={clsx(
        'flex w-full min-w-0 items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm hover:bg-gray-100',
        selected ? 'font-semibold text-gray-900' : 'text-gray-800'
      )}
    >
      <span
        aria-hidden
        className={clsx(
          'grid h-4 w-4 flex-none place-items-center rounded-[0.25rem] border',
          selected ? 'border-blue-600 bg-blue-600 text-white' : 'border-gray-400 bg-white'
        )}
      >
        {selected && <Check className="h-3 w-3" strokeWidth={3} />}
      </span>
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {aside && <span className="min-w-0 truncate text-xs text-gray-500">{aside}</span>}
    </button>
  );
}

// ── The condition box (row rules) ───────────────────────────────────────────────────────────────

function ConditionBox({
  condition,
  onCondition,
  columns,
  templates,
  error,
  valid,
  checking
}: {
  condition: string;
  onCondition: (text: string) => void;
  columns: string[];
  templates: { label: string; condition: string }[];
  error: string;
  valid: boolean;
  checking: boolean;
}): ReactElement {
  const area = useRef<HTMLTextAreaElement>(null);
  const valueInput = useRef<HTMLInputElement>(null);
  const secondInput = useRef<HTMLInputElement>(null);
  const lastFocus = useRef<Focus>('condition');
  const [column, setColumn] = useState('');
  const [operator, setOperator] = useState<Operator>('=');
  const [value, setValue] = useState('');
  const [second, setSecond] = useState('');

  const piece = buildCondition(column, operator, value, second);
  const count = valueCount(operator);
  const columnOptions = useMemo(() => columns.map((name) => ({ value: name, label: name })), [columns]);

  /** A variable goes in at the cursor: the value box when it was the last one used, otherwise the condition. */
  const insertVariable = (variable: string): void => {
    const target =
      lastFocus.current === 'value' && count > 0
        ? { input: valueInput.current, text: value, set: setValue }
        : lastFocus.current === 'second' && count === 2
          ? { input: secondInput.current, text: second, set: setSecond }
          : { input: area.current, text: condition, set: onCondition };
    const element = target.input;
    const start = element?.selectionStart ?? target.text.length;
    const end = element?.selectionEnd ?? target.text.length;
    const next = insertAt(target.text, start, end, variable);
    target.set(next.text);
    window.requestAnimationFrame(() => {
      element?.focus();
      element?.setSelectionRange(next.cursor, next.cursor);
    });
  };

  const add = (): void => {
    if (!piece) return;
    onCondition(appendCondition(condition, piece));
    setValue('');
    setSecond('');
  };

  return (
    <section className="rounded-xl border border-gray-200 bg-gray-50/60 p-4">
      <h3 className="text-sm font-bold text-gray-900">Which rows to show</h3>
      {templates.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-gray-600">
          <span>Suggestions:</span>
          {templates.map((template) => (
            <button
              key={template.condition}
              type="button"
              title={template.label}
              onClick={() => onCondition(template.condition)}
              className="max-w-full truncate rounded border border-gray-200 bg-white px-2 py-0.5 font-mono text-[0.75rem] text-gray-700 hover:border-blue-300 hover:text-blue-700"
            >
              {template.condition}
            </button>
          ))}
        </div>
      )}
      <textarea
        ref={area}
        aria-label="Condition"
        value={condition}
        rows={4}
        spellCheck={false}
        placeholder="region = 'East'"
        aria-invalid={Boolean(error) || undefined}
        onFocus={() => (lastFocus.current = 'condition')}
        onChange={(event) => onCondition(event.target.value)}
        className={clsx(
          'mt-3 block w-full resize-y !bg-gray-100/70 font-mono text-sm leading-relaxed',
          error && '!border-red-500'
        )}
      />
      <div className="mt-1.5 min-h-5" aria-live="polite">
        {error ? (
          <FieldError>{error}</FieldError>
        ) : checking && condition.trim() ? (
          <p className="flex items-center gap-1.5 text-[0.8125rem] text-gray-500">
            <Spinner className="h-3.5 w-3.5" /> Checking...
          </p>
        ) : valid ? (
          <FieldHelp good>This condition can be applied.</FieldHelp>
        ) : null}
      </div>

      <p className="mt-3 text-xs font-bold text-gray-700">Add a condition: column</p>
      <div className="mt-1.5 grid gap-2 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1.3fr)_auto]">
        <Select
          aria-label="Column"
          value={column}
          placeholder="Column"
          options={columnOptions}
          onChange={setColumn}
          className="!h-10"
        />
        <Select
          aria-label="Operator"
          value={operator}
          options={OPERATORS.map((op) => ({ value: op, label: op }))}
          onChange={(next) => setOperator(next as Operator)}
          className="!h-10"
        />
        {count === 0 ? (
          <span />
        ) : (
          <div className={clsx('grid gap-2', count === 2 && 'grid-cols-2')}>
            <input
              ref={valueInput}
              aria-label="Value"
              value={value}
              placeholder={operator === 'IN' || operator === 'NOT IN' ? 'value, value' : 'value'}
              onFocus={() => (lastFocus.current = 'value')}
              onChange={(event) => setValue(event.target.value)}
              className="h-10 w-full text-sm"
            />
            {count === 2 && (
              <input
                ref={secondInput}
                aria-label="Second value"
                value={second}
                placeholder="and"
                onFocus={() => (lastFocus.current = 'second')}
                onChange={(event) => setSecond(event.target.value)}
                className="h-10 w-full text-sm"
              />
            )}
          </div>
        )}
        <Button variant="ghost" className="!h-10 border border-gray-200 bg-white" disabled={!piece} onClick={add}>
          <Plus className="h-4 w-4" aria-hidden />
          Add
        </Button>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-gray-600">
        <span>Variables:</span>
        {VARIABLES.map((variable) => (
          <button
            key={variable}
            type="button"
            // Keep the cursor where it was: the click must not take the focus first.
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => insertVariable(variable)}
            className="rounded border border-gray-200 bg-white px-1.5 py-0.5 font-mono text-[0.75rem] text-gray-700 hover:border-blue-300 hover:text-blue-700"
          >
            {variable}
          </button>
        ))}
      </div>
    </section>
  );
}

// ── The columns box (column rules) ──────────────────────────────────────────────────────────────

function ColumnsBox({
  columns,
  loading,
  hidden,
  onHidden,
  error
}: {
  columns: { name: string; type: string }[];
  loading: boolean;
  hidden: string[];
  onHidden: (names: string[]) => void;
  error?: string;
}): ReactElement {
  const [query, setQuery] = useState('');
  // A column this rule already hides may be hidden from the editor too: keep it on the list, ticked.
  const all = [
    ...columns,
    ...hidden.filter((name) => !columns.some((c) => c.name === name)).map((name) => ({ name, type: '' }))
  ];
  const shown = all.filter((column) => column.name.toLowerCase().includes(query.trim().toLowerCase()));
  const toggle = (name: string, on: boolean): void =>
    onHidden(on ? [...hidden, name] : hidden.filter((item) => item !== name));

  return (
    <section className="rounded-xl border border-gray-200 bg-gray-50/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-gray-900">Columns to hide</h3>
        <span className="text-xs text-gray-500">{hidden.length} selected</span>
      </div>
      <div className="mt-3">
        <TextInput
          icon={Search}
          value={query}
          placeholder="Search columns..."
          aria-label="Search columns"
          className="!h-9 text-sm"
          onChange={(event) => setQuery(event.target.value)}
        />
      </div>
      <ul
        aria-label="Columns to hide"
        className="mt-2 max-h-56 divide-y divide-gray-100 overflow-y-auto rounded-md border border-gray-200 bg-white"
      >
        {loading ? (
          <li className="flex justify-center py-4">
            <Spinner className="h-5 w-5" />
          </li>
        ) : shown.length === 0 ? (
          <li className="px-3 py-3 text-sm text-gray-500">No column matches.</li>
        ) : (
          shown.map((column) => (
            <li key={column.name} className="flex items-center justify-between gap-3 px-3 py-2">
              <Checkbox checked={hidden.includes(column.name)} onChange={(on) => toggle(column.name, on)}>
                <span className="font-mono text-[0.8125rem] text-gray-800">{column.name}</span>
              </Checkbox>
              {column.type && <span className="text-xs text-gray-500">{column.type}</span>}
            </li>
          ))
        )}
      </ul>
      {error ? <FieldError>{error}</FieldError> : <FieldHelp>{HIDE_HELP}</FieldHelp>}
    </section>
  );
}

// ── Test as a member ────────────────────────────────────────────────────────────────────────────

function TestAsMember({
  policyId,
  fields,
  options
}: {
  policyId: number | null;
  fields: () => PolicyIn;
  options: PolicyOptions;
}): ReactElement {
  const [userId, setUserId] = useState('');
  const [busy, setBusy] = useState(false);
  const [reply, setReply] = useState<PolicyPreview | null>(null);
  const [problem, setProblem] = useState('');

  const show = async (): Promise<void> => {
    setBusy(true);
    setProblem('');
    try {
      setReply(await previewAsMember({ user_id: Number(userId), policy_id: policyId, policy: fields() }));
    } catch (caught) {
      setReply(null);
      if (caught instanceof ApiError) {
        const fieldMessages = Object.values(caught.fields);
        const suggestion = typeof caught.details.suggestion === 'string' ? caught.details.suggestion : null;
        setProblem(fieldMessages[0] ?? conditionMessage({ message: caught.message, suggestion }));
      } else setProblem(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="rounded-xl border border-gray-200 bg-gray-50/60 p-4">
      <h3 className="flex items-center gap-2 text-sm font-bold text-gray-900">
        <Eye className="h-4 w-4 text-gray-600" aria-hidden />
        Test as a member
      </h3>
      <div className="mt-3 flex flex-col gap-2 sm:flex-row">
        <div className="min-w-0 flex-1">
          <Select
            aria-label="Member to test as"
            value={userId}
            placeholder="Pick a member..."
            options={options.members.map((member) => ({
              value: String(member.id),
              label: `${member.name} (${member.email})`
            }))}
            onChange={setUserId}
          />
        </div>
        <Button variant="outline" size="lg" disabled={!userId} loading={busy} onClick={() => void show()}>
          Show what they&apos;d see
        </Button>
      </div>
      {problem && (
        <p role="alert" className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {problem}
        </p>
      )}
      {reply && !problem && <PreviewTable reply={reply} />}
    </section>
  );
}

function PreviewTable({ reply }: { reply: PolicyPreview }): ReactElement {
  return (
    <div className="mt-3">
      <p className="text-[0.8125rem] text-gray-700">
        {previewSummary(reply)}
        {reply.sees_nothing && <span className="ml-2 font-semibold text-red-600">Sees nothing</span>}
      </p>
      {reply.hidden_columns.length > 0 && (
        <p className="mt-1 text-xs text-gray-500">
          Hidden: <span className="font-mono">{reply.hidden_columns.join(', ')}</span>
        </p>
      )}
      <div className="mt-2 max-h-64 overflow-auto rounded-md border border-gray-200 bg-white">
        {reply.rows.length === 0 ? (
          <p className="px-3 py-4 text-center text-sm text-gray-500">No rows: they would see an empty result.</p>
        ) : (
          <table className="min-w-full text-left text-[0.8125rem]">
            <thead className="sticky top-0 bg-gray-50 text-xs text-gray-600">
              <tr>
                {reply.columns.map((column) => (
                  <th key={column.name} className="px-3 py-2 font-semibold whitespace-nowrap">
                    {column.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {reply.rows.map((row, index) => (
                <tr key={index}>
                  {row.map((cell, column) => (
                    <td
                      key={column}
                      className="max-w-[16rem] truncate px-3 py-1.5 font-mono whitespace-nowrap text-gray-800"
                    >
                      {cell === null ? <span className="text-gray-400">null</span> : String(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
