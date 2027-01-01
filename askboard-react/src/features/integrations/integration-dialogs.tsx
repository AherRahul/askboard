/**
 * The channel dialogs of Settings > Integrations (plan 10, 3.11 to 3.13): "Configure WhatsApp Business",
 * "Configure Slack Webhook" and "Configure Email (SMTP)".
 *
 * Each edits the page's draft: nothing is saved here, every change waits for the page's "Save changes" bar, and
 * "Close", the X and Esc only close the dialog. A saved secret shows as a mask and stays as it is
 * while its field is left empty. The test button at the left sends the dialog's values to the server and shows the
 * result in green or red under the fields.
 */
import { useMutation } from '@tanstack/react-query';
import clsx from 'clsx';
import { LucideIcon, Mail, MessageCircle, Plug } from 'lucide-react';
import { ReactElement, ReactNode, useEffect, useId, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Switch } from '../../shared/ui/controls';
import { FieldError, FieldHelp, FieldLabel, PasswordInput, TextInput } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from '../../shared/ui/overlays';
import { testIntegration } from './integrations-api';
import {
  canTestSlack,
  canTestWhatsapp,
  ChannelCard,
  IIntegrationSaved,
  IntegrationDraft,
  IntegrationKey,
  slackTestBody,
  SMTP_NO_HOST,
  smtpTestBody,
  STAGED_NOTE,
  testLine,
  whatsappTestBody
} from './integrations-logic';

const MASK = '••••••••';

export interface IChannelDialogProps {
  open: boolean;
  saved: IIntegrationSaved;
  draft: IntegrationDraft;
  /** The field rules' messages and the last save's field errors, by key. */
  problems: Partial<Record<IntegrationKey, string>>;
  canEdit: boolean;
  onChange: (key: IntegrationKey, value: string) => void;
  onClose: () => void;
}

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

/** The green or red line a test leaves under the fields. */
function ResultLine({ result }: { result: { ok: boolean; text: string } | null }): ReactElement | null {
  if (!result) return null;
  return (
    <p role="status" className={clsx('text-[0.8125rem] font-medium', result.ok ? 'text-green-600' : 'text-red-600')}>
      {result.text}
    </p>
  );
}

/** The frame the three dialogs share: tile and title, the fields, the test button and Close, the footnote. */
function ChannelDialog({
  open,
  onClose,
  icon: Icon,
  tile,
  title,
  description,
  width,
  canEdit,
  test,
  children
}: {
  open: boolean;
  onClose: () => void;
  icon: LucideIcon;
  tile: string;
  title: string;
  description: string;
  width: string;
  canEdit: boolean;
  test: ReactNode;
  children: ReactNode;
}): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent bare title={title} width={width}>
        <div className="flex-none px-6 pt-6 pr-14">
          <div className="flex items-center gap-3">
            <span className={clsx('grid h-9 w-9 flex-none place-items-center rounded-lg', tile)}>
              <Icon className="h-4.5 w-4.5" aria-hidden />
            </span>
            <DialogTitle className="text-lg font-bold text-gray-900">{title}</DialogTitle>
          </div>
          <DialogDescription className="sr-only">{description}</DialogDescription>
        </div>
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 pt-5 pb-2">
          {!canEdit && (
            <p className="rounded-md bg-gray-50 px-3 py-2 text-[0.8125rem] text-gray-600">
              You need Manage Organization Settings to change this.
            </p>
          )}
          {children}
        </div>
        <div className="flex-none px-6 pt-4 pb-5">
          <div className="flex items-center justify-between gap-3">
            {test}
            <DialogClose asChild>
              <Button variant="outline">Close</Button>
            </DialogClose>
          </div>
          <p className="mt-4 text-center text-xs leading-relaxed text-gray-500">{STAGED_NOTE}</p>
        </div>
      </DialogContent>
    </Dialog>
  );
}

/** The test button and its result; the result is cleared each time the dialog opens. */
function useChannelTest(card: ChannelCard, open: boolean) {
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => {
    if (open) setResult(null);
  }, [open]);
  const run = useMutation({
    mutationFn: (body: object) => testIntegration(card, body),
    onSuccess: (reply) => setResult(testLine(card, reply)),
    onError: (error) => setResult({ ok: false, text: error instanceof Error ? error.message : String(error) })
  });
  return { result, setResult, run };
}

/** The help under a secret field once one is saved. */
function keepHelp(saved: boolean, what: string): string | undefined {
  return saved ? `Leave as is to keep the current ${what}.` : undefined;
}

// ── WhatsApp Business (3.11) ────────────────────────────────────────────────────────────────────

export function WhatsappDialog({
  open,
  saved,
  draft,
  problems,
  canEdit,
  onChange,
  onClose
}: IChannelDialogProps): ReactElement {
  const { result, run } = useChannelTest('whatsapp', open);
  const tokenSaved = Boolean(saved.secretsSet['whatsapp.access_token']);
  const disabled = !canEdit;
  return (
    <ChannelDialog
      open={open}
      onClose={onClose}
      icon={MessageCircle}
      tile="bg-highlight/45 text-blue-800"
      title="Configure WhatsApp Business"
      description="The WhatsApp Business number alerts and digests are sent from."
      width="max-w-[40rem]"
      canEdit={canEdit}
      test={
        <Button
          variant="outline"
          onClick={() => run.mutate(whatsappTestBody(draft))}
          loading={run.isPending}
          disabled={!canTestWhatsapp(saved, draft)}
        >
          Test connection
        </Button>
      }
    >
      <p className="text-[0.9375rem] leading-relaxed text-gray-600">
        Find these on your app&apos;s WhatsApp → API Setup page in Meta for Developers. Use the access token of a system
        user, as temporary tokens expire after 24 hours.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Phone number ID" error={problems['whatsapp.phone_number_id']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              autoFocus
              value={draft['whatsapp.phone_number_id']}
              onChange={(event) => onChange('whatsapp.phone_number_id', event.target.value)}
              placeholder="106540352242922"
              inputMode="numeric"
              autoComplete="off"
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={20}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="Access token" error={problems['whatsapp.access_token']} help={keepHelp(tokenSaved, 'token')}>
          {({ id, describedBy, invalid }) => (
            <PasswordInput
              id={id}
              value={draft['whatsapp.access_token']}
              onChange={(event) => onChange('whatsapp.access_token', event.target.value)}
              placeholder={tokenSaved ? MASK : 'EAAa...'}
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="Message template (optional)" error={problems['whatsapp.template_name']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              value={draft['whatsapp.template_name']}
              onChange={(event) => onChange('whatsapp.template_name', event.target.value)}
              placeholder="askboard_alert"
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={512}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="Template language" error={problems['whatsapp.template_language']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              value={draft['whatsapp.template_language']}
              onChange={(event) => onChange('whatsapp.template_language', event.target.value)}
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={10}
              disabled={disabled}
            />
          )}
        </Field>
      </div>
      <p className="text-[0.8125rem] leading-relaxed text-gray-500">
        With no template, WhatsApp delivers only to people who have written to your business number in the past 24
        hours. To reach anyone, use an approved template whose body has one variable, {'{{1}}'}.
      </p>
      <ResultLine result={result} />
    </ChannelDialog>
  );
}

// ── Slack (3.12) ────────────────────────────────────────────────────────────────────────────────

export function SlackDialog({
  open,
  saved,
  draft,
  problems,
  canEdit,
  onChange,
  onClose
}: IChannelDialogProps): ReactElement {
  const { result, run } = useChannelTest('slack', open);
  const urlSaved = Boolean(saved.secretsSet['slack.webhook_url']);
  const tokenSaved = Boolean(saved.secretsSet['slack.bot_token']);
  const disabled = !canEdit;
  return (
    <ChannelDialog
      open={open}
      onClose={onClose}
      icon={Plug}
      tile="bg-gray-100 text-gray-700"
      title="Configure Slack Webhook"
      description="The Slack webhook (and optional bot token) alerts and digests are posted with."
      width="max-w-[30rem]"
      canEdit={canEdit}
      test={
        <Button
          variant="outline"
          onClick={() => run.mutate(slackTestBody(draft))}
          loading={run.isPending}
          disabled={!canTestSlack(saved, draft)}
        >
          Send Test Message
        </Button>
      }
    >
      <Field label="Slack Webhook URL" error={problems['slack.webhook_url']} help={keepHelp(urlSaved, 'webhook URL')}>
        {({ id, describedBy, invalid }) => (
          <TextInput
            id={id}
            autoFocus
            type="url"
            value={draft['slack.webhook_url']}
            onChange={(event) => onChange('slack.webhook_url', event.target.value)}
            placeholder={urlSaved ? MASK : 'https://hooks.slack.com/services/...'}
            autoComplete="off"
            spellCheck={false}
            invalid={invalid}
            aria-describedby={describedBy}
            maxLength={500}
            disabled={disabled}
          />
        )}
      </Field>
      <Field
        label="Bot token (optional)"
        error={problems['slack.bot_token']}
        help={
          keepHelp(tokenSaved, 'bot token') ??
          'Lets alerts post to the channels and people you list. A webhook alone always posts to the channel it was made for.'
        }
      >
        {({ id, describedBy, invalid }) => (
          <PasswordInput
            id={id}
            value={draft['slack.bot_token']}
            onChange={(event) => onChange('slack.bot_token', event.target.value)}
            placeholder={tokenSaved ? MASK : 'xoxb-...'}
            autoComplete="off"
            spellCheck={false}
            invalid={invalid}
            aria-describedby={describedBy}
            maxLength={300}
            disabled={disabled}
          />
        )}
      </Field>
      <ResultLine result={result} />
    </ChannelDialog>
  );
}

// ── Email (SMTP) (3.13) ─────────────────────────────────────────────────────────────────────────

export function SmtpDialog({
  open,
  saved,
  draft,
  problems,
  canEdit,
  onChange,
  onClose
}: IChannelDialogProps): ReactElement {
  const { result, setResult, run } = useChannelTest('smtp', open);
  const passwordSaved = Boolean(saved.secretsSet['smtp.password']);
  const disabled = !canEdit;
  const test = (): void => {
    if (!draft['smtp.host'].trim()) setResult({ ok: false, text: SMTP_NO_HOST });
    else run.mutate(smtpTestBody(draft));
  };
  return (
    <ChannelDialog
      open={open}
      onClose={onClose}
      icon={Mail}
      tile="bg-highlight/45 text-blue-800"
      title="Configure Email (SMTP)"
      description="The workspace's own mail server for alerts and digests."
      width="max-w-[40rem]"
      canEdit={canEdit}
      test={
        <Button variant="outline" onClick={test} loading={run.isPending}>
          Test SMTP
        </Button>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="SMTP Host" error={problems['smtp.host']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              autoFocus
              value={draft['smtp.host']}
              onChange={(event) => onChange('smtp.host', event.target.value)}
              placeholder="smtp.company.com"
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={253}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="SMTP Port" error={problems['smtp.port']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              type="number"
              min={1}
              max={65535}
              value={draft['smtp.port']}
              onChange={(event) => onChange('smtp.port', event.target.value)}
              invalid={invalid}
              aria-describedby={describedBy}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="SMTP User" error={problems['smtp.user']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              value={draft['smtp.user']}
              onChange={(event) => onChange('smtp.user', event.target.value)}
              placeholder="alerts@company.com"
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={254}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="SMTP From" error={problems['smtp.from']}>
          {({ id, describedBy, invalid }) => (
            <TextInput
              id={id}
              type="email"
              value={draft['smtp.from']}
              onChange={(event) => onChange('smtp.from', event.target.value)}
              placeholder="alerts@company.com"
              autoComplete="off"
              spellCheck={false}
              invalid={invalid}
              aria-describedby={describedBy}
              maxLength={254}
              disabled={disabled}
            />
          )}
        </Field>
        <Field label="SMTP Password" error={problems['smtp.password']} help={keepHelp(passwordSaved, 'password')}>
          {({ id, describedBy, invalid }) => (
            <PasswordInput
              id={id}
              value={draft['smtp.password']}
              onChange={(event) => onChange('smtp.password', event.target.value)}
              placeholder={passwordSaved ? MASK : '********'}
              autoComplete="new-password"
              invalid={invalid}
              aria-describedby={describedBy}
              disabled={disabled}
            />
          )}
        </Field>
        <div className="flex min-h-[4.25rem] items-start justify-between gap-3 self-end rounded-md border border-gray-200 px-4 py-3 sm:min-h-[4.75rem]">
          <span className="text-sm font-bold text-gray-900">SMTP TLS</span>
          <Switch
            checked={draft['smtp.tls'] !== 'false'}
            onChange={(on) => onChange('smtp.tls', on ? 'true' : 'false')}
            disabled={disabled}
            label="SMTP TLS"
          />
        </div>
      </div>
      <ResultLine result={result} />
    </ChannelDialog>
  );
}
