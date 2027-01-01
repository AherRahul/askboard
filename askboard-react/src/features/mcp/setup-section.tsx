/**
 * Setup: "Connect an AI client" (plan 09, 3.4 to 3.6). One card: the MCP SERVER URL field with its copy button and
 * helper line, the six client tabs (an ARIA tablist: arrow keys, Home and End move between tabs) with each tab's
 * steps and its code block, and "Workspace defaults" with one chip per default toolset (not buttons).
 *
 * A member without Connect AI Clients sees the address and the defaults, but a grey note instead of the tabs.
 */
import clsx from 'clsx';
import { BookOpen } from 'lucide-react';
import { KeyboardEvent, ReactElement, useRef, useState } from 'react';
import { NO_CONNECT_RIGHT, nextTab, serverUrl, SETUP_TABS, SetupTab, setupSteps, type ISegment } from './mcp-logic';
import { CodeBlock, CopyField, HeaderIcon } from './mcp-ui';
import type { IMcpOverview } from './mcp-types';

function Segment({ part }: { part: ISegment }): ReactElement {
  if (part.style === 'bold') return <strong className="font-semibold text-gray-900">{part.text}</strong>;
  if (part.style === 'code') return <code className="font-mono text-[0.8125rem] text-gray-800">{part.text}</code>;
  return <>{part.text}</>;
}

function TabBar({ tab, onTab }: { tab: SetupTab; onTab: (tab: SetupTab) => void }): ReactElement {
  const refs = useRef<Partial<Record<SetupTab, HTMLButtonElement | null>>>({});
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    const next = nextTab(tab, event.key);
    if (!next) return;
    event.preventDefault();
    onTab(next);
    refs.current[next]?.focus();
  };
  return (
    <div
      role="tablist"
      aria-label="AI clients"
      onKeyDown={onKeyDown}
      className="no-scrollbar flex gap-1 overflow-x-auto rounded-xl bg-gray-100 p-1"
    >
      {SETUP_TABS.map(({ key, label }) => {
        const active = key === tab;
        return (
          <button
            key={key}
            ref={(element) => {
              refs.current[key] = element;
            }}
            type="button"
            role="tab"
            id={`mcp-tab-${key}`}
            aria-selected={active}
            aria-controls="mcp-tab-panel"
            tabIndex={active ? 0 : -1}
            onClick={() => onTab(key)}
            className={clsx(
              'flex-none rounded-lg px-3.5 py-1.5 text-[0.9375rem] whitespace-nowrap transition-colors',
              active ? 'bg-white font-medium text-gray-900 shadow-sm' : 'text-gray-600 hover:text-gray-900'
            )}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

export default function SetupSection({ overview }: { overview: IMcpOverview }): ReactElement {
  const [tab, setTab] = useState<SetupTab>('claude-code');
  const url = serverUrl(overview.mcp_url, window.location.origin);
  const defaults = overview.toolsets.filter((toolset) => toolset.default);
  const steps = setupSteps(tab, url);

  return (
    <section className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
      <header className="flex items-start gap-3">
        <HeaderIcon>
          <BookOpen className="h-5 w-5" aria-hidden />
        </HeaderIcon>
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-bold text-gray-900">Connect an AI client</h2>
          <p className="mt-0.5 text-[0.8125rem] text-gray-500">
            A connected client can only do what you can: your permissions, data scopes and row/column security apply.
          </p>
        </div>
      </header>

      <div id="setting-mcp-url" className="mt-5">
        <label
          htmlFor="mcp-server-url"
          className="mb-2 block text-xs font-bold tracking-[0.08em] text-gray-500 uppercase"
        >
          MCP server URL
        </label>
        <CopyField id="mcp-server-url" value={url} copyLabel="Copy server URL" />
        <p className="mt-1.5 text-xs text-gray-500">
          This address belongs to your workspace. An AI client connected through it can reach this workspace and no
          other.
        </p>
      </div>

      {overview.can_connect ? (
        <div className="mt-5">
          <TabBar tab={tab} onTab={setTab} />
          <div id="mcp-tab-panel" role="tabpanel" aria-labelledby={`mcp-tab-${tab}`} className="mt-4">
            <ol className="flex list-decimal flex-col gap-3 pl-5 text-[0.9375rem] text-gray-800 marker:text-gray-700">
              {steps.map((step, index) => (
                <li key={`${tab}-${index}`} className="pl-1">
                  {step.parts.map((part, at) => (
                    <Segment key={at} part={part} />
                  ))}
                  {step.code && (
                    <div className="mt-3 -ml-6">
                      <CodeBlock code={step.code} />
                    </div>
                  )}
                </li>
              ))}
            </ol>
          </div>
        </div>
      ) : (
        <p className="mt-5 rounded-xl bg-gray-50 px-4 py-3 text-sm text-gray-600">{NO_CONNECT_RIGHT}</p>
      )}

      <div className="mt-5 flex flex-wrap items-center gap-2">
        <span className="mr-1 text-[0.8125rem] text-gray-500">Workspace defaults</span>
        {defaults.map((toolset) => (
          <span
            key={toolset.key}
            className="rounded-full border border-gray-200 px-2.5 py-1 text-[0.8125rem] leading-none text-gray-700"
          >
            {toolset.title}
          </span>
        ))}
      </div>
    </section>
  );
}
