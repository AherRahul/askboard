/**
 * New personal API key (plan 09, 3.8) and Copy your new key (3.9).
 *
 * New key: Name (focused on open), Expires after (the docs' 7, 30, 60, 90 days, none past the workspace's cap),
 * Access cards and the Toolsets grid starting at the workspace defaults, "Use workspace defaults", then a fixed
 * footer with "Confirm it's you", the summary ("Read · 1 toolset · 30 days"), Cancel and Create key. Create key
 * stays off until there is a name and a 6-digit code. Code errors show under the code box; a name or expiry error
 * under its field; anything else (connectors off, too many keys, a choice no longer allowed) above the form.
 *
 * Copy your new key: the key masked on screen with a copy button that copies the real key, the ready Claude Code
 * command masked the same way, and "I've copied it". The parent drops the key when this dialog closes.
 */
import { useMutation } from '@tanstack/react-query';
import { ReactElement, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, FormAlert } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import ConfirmCodeBox from './confirm-code-box';
import { createKey } from './mcp-api';
import {
  choiceSummary,
  CODE_ERRORS,
  daysText,
  defaultChoice,
  defaultExpiry,
  expiryOptions,
  inOrder,
  isFullCode,
  LEVEL_ORDER,
  maskCommand,
  maskSecret,
  maxDaysText,
  pickCards,
  toggled
} from './mcp-logic';
import { CardGrid, CodeBlock, CopyField } from './mcp-ui';
import type { IMcpKeyReply, IMcpMemberChoices } from './mcp-types';

export const NAME_MAX = 80;
const NO_NAME = 'Give the key a name.';

/** The field errors without one field (its value changed). */
function withoutField(fields: Record<string, string>, field: string): Record<string, string> {
  const next = { ...fields };
  delete next[field];
  return next;
}

function NewKeyForm({
  member,
  onCreated
}: {
  member: IMcpMemberChoices;
  onCreated: (reply: IMcpKeyReply) => void;
}): ReactElement {
  const cap = member.pat_max_days;
  const start = defaultChoice(member.levels, member.toolsets, member.defaults);
  const toolsetOrder = member.toolsets.map((toolset) => toolset.key);

  const [name, setName] = useState('');
  const [nameTouched, setNameTouched] = useState(false);
  const [days, setDays] = useState(() => defaultExpiry(cap));
  const [access, setAccess] = useState<string[]>(start.access);
  const [toolsets, setToolsets] = useState<string[]>(start.toolsets);
  const [code, setCode] = useState('');
  const [codeError, setCodeError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});

  const create = useMutation({
    mutationFn: () =>
      createKey({
        name: name.trim(),
        expires_in_days: days,
        access: inOrder(access, LEVEL_ORDER),
        toolsets: inOrder(toolsets, toolsetOrder),
        code
      }),
    onSuccess: onCreated,
    onError: (error) => {
      if (error instanceof ApiError && CODE_ERRORS.has(error.code)) {
        setCodeError(error.message);
      } else if (error instanceof ApiError && Object.keys(error.fields).length > 0) {
        setFieldErrors(error.fields);
        if (!error.fields.name && !error.fields.expires_in_days) setFormError(error.message);
      } else {
        setFormError(error instanceof Error ? error.message : String(error));
      }
    }
  });

  const nameError = fieldErrors.name ?? (nameTouched && !name.trim() ? NO_NAME : undefined);
  const canCreate = Boolean(name.trim()) && isFullCode(code) && !create.isPending;

  const submit = (): void => {
    setFormError(null);
    setCodeError(null);
    setFieldErrors({});
    create.mutate();
  };

  return (
    <form
      className="flex min-h-0 flex-1 flex-col"
      onSubmit={(event) => {
        event.preventDefault();
        if (canCreate) submit();
      }}
    >
      <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-5 pb-4">
        <FormAlert>{formError}</FormAlert>
        <div>
          <FieldLabel htmlFor="mcp-key-name">Name</FieldLabel>
          <input
            id="mcp-key-name"
            autoFocus
            value={name}
            maxLength={NAME_MAX}
            aria-invalid={Boolean(nameError) || undefined}
            onChange={(event) => {
              setName(event.target.value);
              if (fieldErrors.name) setFieldErrors((current) => withoutField(current, 'name'));
            }}
            onBlur={() => setNameTouched(true)}
            className="h-11 w-full text-[0.9375rem]"
          />
          <FieldError>{nameError}</FieldError>
        </div>

        <div className="mt-4">
          <FieldLabel htmlFor="mcp-key-expiry">Expires after</FieldLabel>
          <Select
            id="mcp-key-expiry"
            value={String(days)}
            options={expiryOptions(cap).map((option) => ({ value: String(option), label: daysText(option) }))}
            onChange={(value) => setDays(Number(value))}
          />
          {fieldErrors.expires_in_days ? (
            <FieldError>{fieldErrors.expires_in_days}</FieldError>
          ) : (
            <FieldHelp>{maxDaysText(cap)}</FieldHelp>
          )}
        </div>

        <div className="mt-5">
          <CardGrid
            label="Access"
            layout="row"
            aside={
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  setAccess(start.access);
                  setToolsets(start.toolsets);
                }}
              >
                Use workspace defaults
              </Button>
            }
            cards={pickCards(member.levels, access, 'read')}
            onChange={(key, on) => setAccess((current) => toggled(current, key, on, LEVEL_ORDER))}
          />
        </div>

        <div className="mt-5">
          <CardGrid
            label="Toolsets"
            layout="two"
            cards={pickCards(member.toolsets, toolsets, 'core')}
            onChange={(key, on) => setToolsets((current) => toggled(current, key, on, toolsetOrder))}
          />
        </div>
      </div>

      <div className="flex-none border-t border-gray-200 px-6 pt-4 pb-5">
        <ConfirmCodeBox
          method={member.code_method}
          emailMasked={member.email_masked}
          // The email names the key: "Use this code to create the personal API key ...".
          purpose={{ purpose: 'api_key', name: name.trim() || undefined }}
          code={code}
          onCode={(next) => {
            setCode(next);
            setCodeError(null);
          }}
          error={codeError}
        />
        <p className="mt-3 text-[0.8125rem] text-gray-600" aria-live="polite">
          {choiceSummary(access, toolsets, daysText(days))}
        </p>
        <div className="mt-3 flex justify-end gap-2">
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" disabled={!canCreate} loading={create.isPending}>
            Create key
          </Button>
        </div>
      </div>
    </form>
  );
}

export function NewKeyDialog({
  open,
  member,
  onClose,
  onCreated
}: {
  open: boolean;
  member: IMcpMemberChoices;
  onClose: () => void;
  onCreated: (reply: IMcpKeyReply) => void;
}): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="New personal API key"
        description="For Claude Code, the Gemini CLI, scripts - any client that sends a bearer key."
        width="max-w-[37.5rem]"
      >
        {/* Mounted only while open, so every opening starts fresh. */}
        <NewKeyForm member={member} onCreated={onCreated} />
      </DialogContent>
    </Dialog>
  );
}

export function CopyKeyDialog({
  created,
  onClose
}: {
  created: Pick<IMcpKeyReply, 'key' | 'claude_code_command'> | null;
  onClose: () => void;
}): ReactElement {
  return (
    <Dialog open={created !== null} onOpenChange={(next) => !next && onClose()}>
      <DialogContent
        title="Copy your new key"
        description="This is the only time it is shown. Store it like a password - anyone holding it can act as you within its access and toolsets."
        width="max-w-[37.5rem]"
      >
        {created && (
          <div className="min-h-0 overflow-y-auto px-6 pt-4 pb-6">
            <CopyField
              value={created.key}
              shown={maskSecret(created.key)}
              copyLabel="Copy the key"
              ariaLabel="Your new key"
            />
            <p className="mt-4 mb-2 text-xs font-bold tracking-[0.08em] text-gray-500 uppercase">Claude Code</p>
            <CodeBlock
              code={created.claude_code_command}
              shown={maskCommand(created.claude_code_command, created.key)}
              copyLabel="Copy the Claude Code command"
            />
            <div className="mt-5 flex justify-end">
              <Button onClick={onClose}>I&apos;ve copied it</Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
