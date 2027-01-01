/**
 * An embed that limits rows by viewer, on its card (plan 06, 3.8): the embed secret (show, copy, generate a
 * new one), server code that signs a viewer token (Node.js, Python, PHP) with the embed's columns filled
 * in, the address with the token after `#`, the renewal sample, and "Open as this viewer".
 */
import clsx from 'clsx';
import { ExternalLink, KeyRound } from 'lucide-react';
import { ReactElement, useEffect, useId, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { copyText } from './clipboard';
import { CodeBlock, CopyButton } from './share-ui';
import { fetchSecret, previewViewer, rotateSecret, ShareLink } from './sharing-api';
import { codeSample, renewalSample, SAMPLE_LANGUAGES, SampleLanguage, viewerIframe } from './sharing-logic';

const MASK = '•'.repeat(24);

export function ViewerPanel({ link, freshSecret }: { link: ShareLink; freshSecret: string | null }): ReactElement {
  const id = useId();
  const columns = link.viewer_rows.columns ?? [];
  const [secret, setSecret] = useState<string | null>(freshSecret);
  const [shown, setShown] = useState(Boolean(freshSecret));
  const [loading, setLoading] = useState(false);
  const [rotating, setRotating] = useState(false);
  const [language, setLanguage] = useState<SampleLanguage>('node');
  const [values, setValues] = useState<Record<string, string>>({});
  const [opening, setOpening] = useState(false);

  useEffect(() => {
    if (freshSecret) {
      setSecret(freshSecret);
      setShown(true);
    }
  }, [freshSecret]);

  /** The secret, asked for the first time it is needed. */
  const load = async (): Promise<string | null> => {
    if (secret) return secret;
    setLoading(true);
    try {
      const reply = await fetchSecret(link.id);
      setSecret(reply.secret);
      return reply.secret;
    } catch (caught) {
      toast.error(caught);
      return null;
    } finally {
      setLoading(false);
    }
  };

  const openAsViewer = async (): Promise<void> => {
    // Open the tab first (inside the click), then point it at the signed address: no popup blocker.
    const tab = window.open('about:blank', '_blank');
    setOpening(true);
    try {
      const rows = Object.fromEntries(columns.map((column) => [column, (values[column] ?? '').trim()]));
      const { url } = await previewViewer(link.id, rows);
      if (tab) {
        tab.opener = null;
        tab.location.href = url;
      } else window.open(url, '_blank', 'noopener');
    } catch (caught) {
      tab?.close();
      toast.error(caught);
    } finally {
      setOpening(false);
    }
  };

  const sample = codeSample(language, columns);

  return (
    <section aria-label="Limit each viewer to their own rows" className="mt-4 space-y-4 border-t border-gray-100 pt-4">
      <div>
        <h5 className="flex items-center gap-2 text-sm font-semibold text-gray-900">
          <KeyRound className="h-4 w-4" aria-hidden />
          Embed secret
        </h5>
        <p className="mt-1 text-xs text-gray-500">
          Keep it on your server alongside your other secrets (for example in DATAVIZ_EMBED_SECRET), never in a web
          page or a mobile app.
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <input
            readOnly
            aria-label="Embed secret"
            value={shown && secret ? secret : MASK}
            onFocus={(event) => event.currentTarget.select()}
            className="h-9 min-w-0 flex-1 font-mono text-[0.8125rem] text-gray-800"
          />
          <Button
            variant="outline"
            size="sm"
            className="h-9"
            loading={loading}
            onClick={() => {
              if (shown) setShown(false);
              else void load().then((value) => value && setShown(true));
            }}
          >
            {shown ? 'Hide' : 'Show'}
          </Button>
          <Button
            variant="outline"
            size="sm"
            className="h-9"
            onClick={() => void load().then((value) => (value ? copyText(value, 'Secret copied') : false))}
          >
            Copy
          </Button>
          <Button variant="ghost" size="sm" className="h-9" onClick={() => setRotating(true)}>
            Generate a new secret
          </Button>
        </div>
      </div>

      <div>
        <div className="flex items-center justify-between gap-2">
          <div role="tablist" aria-label="Server code" className="flex gap-1">
            {SAMPLE_LANGUAGES.map((choice) => (
              <button
                key={choice.value}
                type="button"
                role="tab"
                aria-selected={language === choice.value}
                onClick={() => setLanguage(choice.value)}
                className={clsx(
                  'rounded-md px-2.5 py-1 text-xs font-semibold',
                  language === choice.value ? 'bg-gray-900 text-white' : 'text-gray-600 hover:bg-gray-100'
                )}
              >
                {choice.label}
              </button>
            ))}
          </div>
          <CopyButton text={sample} label="Copy" toastMessage="Code copied" />
        </div>
        <pre className="mt-2 overflow-x-auto rounded-md bg-gray-900 px-3 py-2.5 font-mono text-xs leading-relaxed text-gray-100">
          {sample}
        </pre>
        <p className="mt-3 text-xs text-gray-600">
          Put the token after # in the address, so it never reaches a server log:
        </p>
        <div className="mt-1.5 flex items-start gap-2">
          <CodeBlock value={viewerIframe(link.url)} label="Embed code with a viewer token" rows={2} />
          <CopyButton text={viewerIframe(link.url)} label="Copy code" toastMessage="Code copied" />
        </div>
        <details className="mt-3 text-xs text-gray-600">
          <summary className="cursor-pointer font-medium text-gray-800">
            When a page stays open past the token&apos;s lifetime
          </summary>
          <pre className="mt-2 overflow-x-auto rounded-md bg-gray-900 px-3 py-2.5 font-mono text-xs leading-relaxed text-gray-100">
            {renewalSample(link.url)}
          </pre>
        </details>
      </div>

      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void openAsViewer();
        }}
      >
        {columns.map((column) => (
          <label key={column} htmlFor={`${id}-${column}`} className="min-w-[10rem] flex-1">
            <span className="mb-1 block text-xs font-medium text-gray-700">{column} value</span>
            <input
              id={`${id}-${column}`}
              value={values[column] ?? ''}
              placeholder="42"
              onChange={(event) => setValues((current) => ({ ...current, [column]: event.target.value }))}
              className="h-9 w-full text-sm"
            />
          </label>
        ))}
        <Button
          type="submit"
          variant="outline"
          size="sm"
          className="h-9"
          loading={opening}
          disabled={columns.some((column) => !(values[column] ?? '').trim())}
        >
          <ExternalLink className="h-4 w-4" aria-hidden />
          Open as this viewer
        </Button>
      </form>

      {rotating && (
        <ConfirmDialog
          title="Generate a new secret?"
          body="Tokens signed with the old secret stop working at once."
          confirm="Generate a new secret"
          onClose={() => setRotating(false)}
          onConfirm={async () => {
            try {
              const reply = await rotateSecret(link.id);
              setSecret(reply.secret);
              setShown(true);
              setRotating(false);
              toast.success('New secret made: update it on your server');
            } catch (caught) {
              toast.error(caught);
            }
          }}
        />
      )}
    </section>
  );
}
