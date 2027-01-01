/**
 * The AI services card (plan 08, 3.1), the first card of Settings > Integrations: the sparkles icon, the
 * "NOT CONNECTED" or "CONNECTED" pill, the title and description, then a footer with the stored providers' names
 * (or "No services configured") and "Configure", which opens the dialog (3.2).
 */
import clsx from 'clsx';
import { ExternalLink, Sparkles } from 'lucide-react';
import { ReactElement } from 'react';
import type { IAiSettings } from '../insight-ai/insight-ai-types';
import { cardFooter, isConnected } from './ai-settings-logic';

export default function AiServicesCard({
  settings,
  onConfigure
}: {
  settings: IAiSettings | undefined;
  onConfigure: () => void;
}): ReactElement {
  const connected = isConnected(settings);
  return (
    <article id="setting-ai-services" className="flex min-w-0 flex-col rounded-xl border border-gray-200 bg-white p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="grid h-12 w-12 flex-none place-items-center rounded-xl bg-blue-800 text-highlight">
          <Sparkles className="h-6 w-6" aria-hidden />
        </span>
        <span
          className={clsx(
            'rounded-full border px-2 py-0.5 text-[0.65625rem] font-bold tracking-wide whitespace-nowrap uppercase',
            connected ? 'border-green-200 bg-green-100 text-green-800' : 'border-gray-200 bg-gray-50 text-gray-600'
          )}
        >
          {connected ? 'Connected' : 'Not connected'}
        </span>
      </div>
      <h3 className="mt-4 text-base font-bold text-gray-900">AI services</h3>
      <p className="mt-2 flex-1 text-sm leading-relaxed text-gray-500">
        Connect Claude, OpenAI, Gemini or Groq models.
      </p>
      <div className="mt-6 flex items-center justify-between gap-3 border-t border-gray-200 pt-4">
        <span className="min-w-0 truncate text-[0.8125rem] font-medium text-gray-600">{cardFooter(settings)}</span>
        <button
          type="button"
          onClick={onConfigure}
          className="inline-flex flex-none items-center gap-1 rounded text-sm font-bold text-blue-600 hover:text-blue-800"
        >
          Configure
          <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        </button>
      </div>
    </article>
  );
}
