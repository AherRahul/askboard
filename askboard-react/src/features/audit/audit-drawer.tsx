/**
 * One audit entry in a side drawer (plan 07, 3.14): the row's fields, then "Before" and "After" as
 * pretty JSON with the keys that changed highlighted. Secret values arrive masked ("••••••"); passwords, codes and
 * tokens never enter the log at all (4.10).
 */
import * as DialogPrimitive from '@radix-ui/react-dialog';
import clsx from 'clsx';
import { X } from 'lucide-react';
import { ReactElement, ReactNode } from 'react';
import { actorLabel, AuditEvent, changedKeys, entityLabel, formatTime, jsonLines } from './audit-logic';

function Field({
  label,
  children,
  mono = false
}: {
  label: string;
  children: ReactNode;
  mono?: boolean;
}): ReactElement {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-semibold tracking-wide text-gray-500 uppercase">{label}</dt>
      <dd className={clsx('mt-0.5 text-sm break-words text-gray-900', mono && 'font-mono text-[0.8125rem]')}>
        {children}
      </dd>
    </div>
  );
}

function Snapshot({
  title,
  value,
  changed
}: {
  title: string;
  value: Record<string, unknown> | null | undefined;
  changed: Set<string>;
}): ReactElement {
  const lines = jsonLines(value, changed);
  return (
    <section className="min-w-0">
      <h3 className="text-xs font-semibold tracking-wide text-gray-500 uppercase">{title}</h3>
      {lines.length === 0 ? (
        <p className="mt-1.5 rounded-lg border border-dashed border-gray-300 px-3 py-2.5 text-sm text-gray-500">
          {value === null || value === undefined ? 'Nothing (null)' : 'Empty'}
        </p>
      ) : (
        <pre className="mt-1.5 overflow-x-auto rounded-lg border border-gray-200 bg-gray-50 py-2 font-mono text-xs leading-relaxed text-gray-800">
          {'{\n'}
          {lines.map((line) => (
            <span
              key={line.key}
              data-changed={line.changed || undefined}
              className={clsx('block px-3', line.changed && 'bg-highlight/40 text-highlight-ink')}
            >
              {`  ${line.text.replace(/\n/g, '\n  ')}`}
            </span>
          ))}
          {'}'}
        </pre>
      )}
    </section>
  );
}

export default function AuditDrawer({
  event,
  onClose
}: {
  event: AuditEvent | null;
  onClose: () => void;
}): ReactElement {
  const changed = event ? changedKeys(event.before, event.after) : new Set<string>();
  return (
    <DialogPrimitive.Root open={event !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-scrim/30" />
        <DialogPrimitive.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 right-0 z-50 flex w-full max-w-[36rem] flex-col border-l border-gray-200 bg-white shadow-xl focus:outline-none"
        >
          {event && (
            <>
              <header className="flex flex-none items-start justify-between gap-3 border-b border-gray-200 px-6 py-4">
                <div className="min-w-0">
                  <DialogPrimitive.Title className="text-lg font-bold text-gray-900">
                    <span className="rounded-md bg-gray-100 px-2 py-0.5 font-mono text-sm font-bold">
                      {event.action}
                    </span>{' '}
                    <span className="font-mono text-base font-semibold text-gray-700">{entityLabel(event)}</span>
                  </DialogPrimitive.Title>
                  <p className="mt-1 text-sm text-gray-500">{formatTime(event.created_at)}</p>
                </div>
                <DialogPrimitive.Close
                  aria-label="Close"
                  className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-500 hover:bg-gray-100 hover:text-gray-900"
                >
                  <X className="h-4 w-4" />
                </DialogPrimitive.Close>
              </header>
              <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
                <dl className="grid grid-cols-2 gap-4">
                  <Field label="Actor">{actorLabel(event)}</Field>
                  <Field label="Actor type">{event.actor_type}</Field>
                  <Field label="IP" mono>
                    {event.ip_hash || '-'}
                  </Field>
                  <Field label="Entry" mono>
                    #{event.id}
                  </Field>
                  <div className="col-span-2">
                    <Field label="User agent">{event.user_agent || '-'}</Field>
                  </div>
                </dl>
                <div className="mt-6 flex flex-col gap-5">
                  <Snapshot title="Before" value={event.before} changed={changed} />
                  <Snapshot title="After" value={event.after} changed={changed} />
                </div>
              </div>
            </>
          )}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
