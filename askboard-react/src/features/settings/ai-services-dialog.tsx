/**
 * "Set up AI services" (plan 08, 3.2): a centred dialog about 560 px wide that edits the Integrations page's
 * draft. Nothing is saved here: every change waits for the page's "Save changes" bar, and
 * "Close", the X and Esc only close the dialog.
 *
 * Top to bottom: the provider whose key is shown, that provider's key, then the "Ask AI assistant" box. With
 * the assistant on, the box shows Provider, Model, the Anthropic workspace ID (Anthropic only), the Base URL
 * (OpenAI-compatible only), the API key override, Raw SQL access and How answers are produced.
 */
import { Sparkles } from 'lucide-react';
import { ReactElement, ReactNode, useId } from 'react';
import { Button } from '../../shared/ui/button';
import { Select, Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, PasswordInput, TextInput } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import {
  AiField,
  ANSWER_MODE_OPTIONS,
  ASSISTANT_PROVIDERS,
  IAiDraft,
  KEY_PROVIDERS,
  keyProvider,
  modelPlaceholder,
  RAW_SQL_HELP,
  RAW_SQL_OPTIONS,
  typedKey
} from './ai-settings-logic';

/** A label, its control and the line under it (the error, else the help). */
function Field({
  label,
  error,
  help,
  children
}: {
  label: string;
  error?: string;
  help?: ReactNode;
  children: (props: { id: string; describedBy?: string; invalid: boolean }) => ReactNode;
}): ReactElement {
  const id = useId();
  const describedBy = error ? `${id}-error` : help ? `${id}-help` : undefined;
  return (
    <div className="min-w-0">
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {children({ id, describedBy, invalid: Boolean(error) })}
      {error ? (
        <FieldError id={`${id}-error`}>{error}</FieldError>
      ) : help ? (
        <FieldHelp id={`${id}-help`}>{help}</FieldHelp>
      ) : null}
    </div>
  );
}

export default function AiServicesDialog({
  open,
  draft,
  problems,
  canEdit,
  onChange,
  onSwitch,
  onClose
}: {
  open: boolean;
  draft: IAiDraft;
  /** The field rules' messages and the last save's field errors. */
  problems: Partial<Record<AiField, string>>;
  canEdit: boolean;
  onChange: (next: IAiDraft) => void;
  onSwitch: (on: boolean) => void;
  onClose: () => void;
}): ReactElement {
  const provider = keyProvider(draft.selected_provider);
  const disabled = !canEdit;
  const set = <K extends keyof IAiDraft>(key: K, value: IAiDraft[K]): void => onChange({ ...draft, [key]: value });

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent bare title="Set up AI services" width="max-w-[35rem]">
        <div className="flex-none px-6 pt-6 pr-14">
          <div className="flex items-center gap-3">
            <span className="grid h-9 w-9 flex-none place-items-center rounded-lg bg-highlight/45 text-blue-800">
              <Sparkles className="h-4.5 w-4.5" aria-hidden />
            </span>
            <DialogTitle className="text-lg font-bold text-gray-900">Set up AI services</DialogTitle>
          </div>
          <DialogDescription className="sr-only">
            Provider keys and the Ask AI assistant. Use Save changes at the bottom of the page to keep changes.
          </DialogDescription>
        </div>

        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-6 pt-5 pb-2">
          {!canEdit && (
            <p className="rounded-md bg-gray-50 px-3 py-2 text-[0.8125rem] text-gray-600">
              You need Configure Ask AI to change this.
            </p>
          )}

          <Field label="Select AI Provider">
            {({ id }) => (
              <Select
                id={id}
                value={draft.selected_provider}
                options={KEY_PROVIDERS.map(({ value, label }) => ({ value, label }))}
                onChange={(value) => set('selected_provider', value)}
                disabled={disabled}
              />
            )}
          </Field>

          <Field label={provider.keyLabel}>
            {({ id }) => (
              <PasswordInput
                key={provider.value}
                id={id}
                value={draft.keys[provider.value] ?? ''}
                placeholder={provider.placeholder}
                autoComplete="off"
                spellCheck={false}
                onChange={(event) =>
                  set('keys', {
                    ...draft.keys,
                    [provider.value]: typedKey(draft.keys[provider.value] ?? '', event.target.value)
                  })
                }
                disabled={disabled}
              />
            )}
          </Field>

          <div className="rounded-lg border border-gray-200 bg-gray-50/60 p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-sm font-bold text-gray-900">Ask AI assistant</p>
                <p className="mt-0.5 text-[0.8125rem] text-gray-500">
                  Lets people ask about their data in everyday words.
                </p>
              </div>
              <Switch checked={draft.enabled} onChange={onSwitch} disabled={disabled} label="Ask AI assistant" />
            </div>

            {draft.enabled && (
              <div className="mt-4 space-y-4 border-t border-gray-200 pt-4">
                <Field label="Provider">
                  {({ id }) => (
                    <Select
                      id={id}
                      value={draft.provider}
                      options={ASSISTANT_PROVIDERS}
                      onChange={(value) => set('provider', value)}
                      disabled={disabled}
                    />
                  )}
                </Field>

                <Field label="Model" error={problems.model}>
                  {({ id, describedBy, invalid }) => (
                    <TextInput
                      id={id}
                      value={draft.model}
                      placeholder={modelPlaceholder(draft.provider)}
                      onChange={(event) => set('model', event.target.value)}
                      invalid={invalid}
                      aria-describedby={describedBy}
                      maxLength={100}
                      spellCheck={false}
                      disabled={disabled}
                    />
                  )}
                </Field>

                {draft.provider === 'anthropic' && (
                  <Field
                    label="Anthropic workspace ID"
                    help="Needed only when your key belongs to a whole organization."
                  >
                    {({ id, describedBy }) => (
                      <TextInput
                        id={id}
                        value={draft.anthropic_workspace_id}
                        onChange={(event) => set('anthropic_workspace_id', event.target.value)}
                        aria-describedby={describedBy}
                        maxLength={100}
                        spellCheck={false}
                        disabled={disabled}
                      />
                    )}
                  </Field>
                )}

                {draft.provider === 'openai_compatible' && (
                  <Field label="Base URL" error={problems.base_url}>
                    {({ id, describedBy, invalid }) => (
                      <TextInput
                        id={id}
                        value={draft.base_url}
                        placeholder="https://api.groq.com/openai/v1"
                        onChange={(event) => set('base_url', event.target.value)}
                        invalid={invalid}
                        aria-describedby={describedBy}
                        maxLength={300}
                        spellCheck={false}
                        disabled={disabled}
                      />
                    )}
                  </Field>
                )}

                <Field label="API key override" error={problems.api_key_override}>
                  {({ id, describedBy, invalid }) => (
                    <PasswordInput
                      id={id}
                      value={draft.api_key_override}
                      placeholder="Optional - defaults to the provider key above"
                      autoComplete="off"
                      spellCheck={false}
                      onChange={(event) =>
                        set('api_key_override', typedKey(draft.api_key_override, event.target.value))
                      }
                      invalid={invalid}
                      aria-describedby={describedBy}
                      disabled={disabled}
                    />
                  )}
                </Field>

                <Field label="Raw SQL access" help={RAW_SQL_HELP}>
                  {({ id }) => (
                    <Select
                      id={id}
                      value={draft.raw_sql}
                      options={RAW_SQL_OPTIONS}
                      onChange={(value) => set('raw_sql', value)}
                      disabled={disabled}
                    />
                  )}
                </Field>

                <Field label="How answers are produced">
                  {({ id }) => (
                    <Select
                      id={id}
                      value={draft.answer_mode}
                      options={ANSWER_MODE_OPTIONS}
                      onChange={(value) => set('answer_mode', value)}
                      disabled={disabled}
                    />
                  )}
                </Field>
              </div>
            )}
          </div>
        </div>

        <div className="flex-none px-6 pt-4 pb-5">
          <div className="flex justify-end">
            <DialogClose asChild>
              <Button variant="outline">Close</Button>
            </DialogClose>
          </div>
          <p className="mt-4 text-center text-xs leading-relaxed text-gray-500">
            Nothing is saved yet. Use Save changes at the bottom of the page to keep these changes.
          </p>
        </div>
      </DialogContent>
    </Dialog>
  );
}
