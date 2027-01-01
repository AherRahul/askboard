/**
 * Activity and changes (plan 09, 3.17): a small AI log card with "Open AI log" (for members who can open
 * it: Manage AI Connectors or Read Audit trail), then phase 08's AI changes card with Mine and Everyone's and undo.
 */
import { Activity, ArrowRight } from 'lucide-react';
import { ReactElement } from 'react';
import { Link } from 'react-router-dom';
import AiChangesCard from '../insight-ai/ai-changes-card';
import { useSession } from '../session/session';
import { HeaderIcon } from './mcp-ui';

export default function ActivitySection(): ReactElement {
  const { can } = useSession();
  const canOpenActivity = can('mcp.manage') || can('audit_logs.read');
  return (
    <div id="setting-mcp-activity" className="flex flex-col gap-4">
      {canOpenActivity && (
        <section className="rounded-2xl border border-gray-200 bg-white p-5 sm:p-6">
          <header className="flex flex-wrap items-center gap-3">
            <HeaderIcon>
              <Activity className="h-5 w-5" aria-hidden />
            </HeaderIcon>
            <div className="min-w-0 flex-1 basis-[15rem]">
              <h2 className="text-base font-bold text-gray-900">AI log</h2>
              <p className="mt-0.5 text-[0.8125rem] text-gray-500">
                Each call made here by Ask AI or a connected AI client, refused ones included.
              </p>
            </div>
            <Link
              to="/app/ai-activity"
              className="inline-flex h-8 flex-none items-center gap-1.5 rounded-md border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-900 hover:bg-gray-50"
            >
              Open AI log
              <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          </header>
        </section>
      )}
      <AiChangesCard />
    </div>
  );
}
