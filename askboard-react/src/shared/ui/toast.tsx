/**
 * Toasts (plan 00, 3.23): a white card at the bottom right with a round icon and the message, gone
 * after about 5 s. Error toasts end with "Request ID: <id>" so people can quote it to support.
 *
 *   toast.success('Settings saved');
 *   toast.error(error);   // an ApiError, or any message
 *   toast.action('Create a visual chart from your new dataset?', { label: 'Create Chart', onClick });
 *
 * An action toast (plan 03, 3.13) has no icon and no close button: a dark button, about 10 s.
 */
import clsx from 'clsx';
import { CheckCircle2, X, XCircle } from 'lucide-react';
import { ReactElement, useSyncExternalStore } from 'react';
import { ApiError } from '../api/client';

interface IToastAction {
  label: string;
  onClick: () => void;
}

interface IToast {
  id: number;
  kind: 'success' | 'error' | 'action';
  message: string;
  requestId: string | null;
  action?: IToastAction;
}

const TOAST_MS = 5000;
const ACTION_MS = 10_000;

// ── A tiny store outside React, so any code can raise a toast ───────────────────────────────────

let toasts: IToast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function publish(next: IToast[]): void {
  toasts = next;
  listeners.forEach((listener) => listener());
}

function dismiss(id: number): void {
  publish(toasts.filter((item) => item.id !== id));
}

function push(kind: IToast['kind'], message: string, requestId: string | null = null, action?: IToastAction): void {
  const id = nextId++;
  publish([...toasts, { id, kind, message, requestId, action }].slice(-4));
  window.setTimeout(() => dismiss(id), kind === 'action' ? ACTION_MS : TOAST_MS);
}

export const toast = {
  success(message: string): void {
    push('success', message);
  },
  error(error: unknown): void {
    if (error instanceof ApiError) push('error', error.message, error.requestId);
    else push('error', error instanceof Error ? error.message : String(error));
  },
  action(message: string, action: IToastAction): void {
    push('action', message, null, action);
  }
};

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// ── The stack on screen ─────────────────────────────────────────────────────────────────────────

export function Toaster(): ReactElement {
  const items = useSyncExternalStore(subscribe, () => toasts);
  return (
    <div
      aria-live="polite"
      className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(23.75rem,calc(100vw-2rem))] flex-col gap-2"
    >
      {items.map((item) =>
        item.kind === 'action' && item.action ? (
          <div
            key={item.id}
            role="status"
            className="pointer-events-auto flex items-center gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3 shadow-lg"
          >
            <p className="min-w-0 flex-1 text-sm text-gray-900">{item.message}</p>
            <button
              type="button"
              onClick={() => {
                dismiss(item.id);
                item.action?.onClick();
              }}
              className="h-8 flex-none rounded-md bg-gray-900 px-3 text-xs font-semibold text-white hover:bg-gray-700"
            >
              {item.action.label}
            </button>
          </div>
        ) : (
          <div
            key={item.id}
            role={item.kind === 'error' ? 'alert' : 'status'}
            className="pointer-events-auto flex items-start gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3 shadow-lg"
          >
            {item.kind === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-5 w-5 flex-none text-green-500" aria-hidden />
            ) : (
              <XCircle className="mt-0.5 h-5 w-5 flex-none text-red-600" aria-hidden />
            )}
            <p className={clsx('min-w-0 flex-1 text-sm text-gray-900')}>
              {item.message}
              {item.requestId && (
                <span className="mt-0.5 block font-mono text-xs break-all text-gray-500">
                  Request ID: {item.requestId}
                </span>
              )}
            </p>
            <button
              type="button"
              aria-label="Dismiss"
              onClick={() => dismiss(item.id)}
              className="text-gray-400 hover:text-gray-700"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        )
      )}
    </div>
  );
}
