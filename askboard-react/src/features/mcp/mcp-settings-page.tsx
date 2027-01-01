/**
 * Settings > AI connectors (MCP), /app/settings/mcp (plan 09, 3.1 to 3.17), inside the settings frame.
 *
 * Top to bottom: the status banner (3.2: grey "off", highlight "on"; managers are pointed at Workspace policy), the
 * section select (3.3), then the chosen section's cards:
 *
 *   Setup                       connect-a-client steps for six clients (everyone)                 setup-section
 *   Personal keys and clients   the member's keys and signed-in apps (Connect AI Clients)          keys-section
 *   Workspace policy            the workspace's MCP policy (Manage AI Connectors)                  policy-section
 *   Who uses AI connectors      everyone's connections and the OAuth clients (Manage)              members-section
 *   Activity and changes        AI log and phase 08's AI changes card (Connect or Manage)     activity-section
 *
 * The section lives in `?section=` so it survives a reload and can be linked; a settings search result's anchor
 * (`#setting-mcp-...`) opens the section it is in. Leaving Workspace policy with unsaved edits asks first. When
 * Workspace features switched the AI Connectors (MCP) module off, phase 07's switched-off message shows instead.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Plug, PlugZap } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Select } from '../../shared/ui/controls';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { CantOpen } from '../shell/state-pages';
import ActivitySection from './activity-section';
import KeysSection from './keys-section';
import { getOverview, OVERVIEW_QUERY } from './mcp-api';
import { bannerText, McpSection, pickSection, SECTIONS, visibleSections } from './mcp-logic';
import MembersSection from './members-section';
import PolicySection from './policy-section';
import SetupSection from './setup-section';
import type { IMcpOverview } from './mcp-types';

function StatusBanner({ overview }: { overview: IMcpOverview }): ReactElement {
  const { title, text } = bannerText(overview.enabled, overview.can_manage);
  const Icon = overview.enabled ? PlugZap : Plug;
  return (
    <div
      role="status"
      className={clsx(
        'flex items-start gap-3 rounded-2xl border p-4',
        overview.enabled ? 'border-blue-200 bg-highlight/30' : 'border-gray-200 bg-white'
      )}
    >
      <Icon
        className={clsx('mt-0.5 h-5 w-5 flex-none', overview.enabled ? 'text-blue-700' : 'text-gray-500')}
        aria-hidden
      />
      <div className="min-w-0">
        <p className="text-[0.9375rem] font-semibold text-gray-900">{title}</p>
        <p className={clsx('mt-0.5 text-[0.8125rem]', overview.enabled ? 'text-gray-700' : 'text-gray-600')}>{text}</p>
      </div>
    </div>
  );
}

function PageSkeleton(): ReactElement {
  return (
    <div className="flex flex-col gap-4" aria-busy>
      <Skeleton className="h-16 w-full rounded-2xl" />
      <Skeleton className="h-11 w-full max-w-[35.5rem] rounded-xl" />
      <Skeleton className="h-60 w-full rounded-2xl" />
    </div>
  );
}

export default function McpSettingsPage(): ReactElement {
  const overview = useQuery({ queryKey: OVERVIEW_QUERY, queryFn: getOverview });
  const [params, setParams] = useSearchParams();
  const { hash } = useLocation();
  const [policyDirty, setPolicyDirty] = useState(false);
  const [asking, setAsking] = useState<McpSection | null>(null);

  if (overview.isPending) return <PageSkeleton />;
  if (overview.isError) {
    return (
      <p role="alert" className="rounded-2xl border border-gray-200 bg-white p-5 text-sm text-gray-700">
        {overview.error.message}
      </p>
    );
  }

  const data = overview.data;
  // Workspace features switched the module off (plan 07, 3.25): the switched-off message, not the sections.
  if (data.module_off) return <CantOpen page="AI connectors (MCP)" switchedOff />;

  const visible = visibleSections({ canConnect: data.can_connect, canManage: data.can_manage });
  const section = pickSection(params.get('section'), hash, visible);

  const open = (next: McpSection): void => {
    setAsking(null);
    setParams(
      (current) => {
        const updated = new URLSearchParams(current);
        updated.set('section', next);
        return updated;
      },
      { preventScrollReset: true }
    );
  };
  const choose = (next: McpSection): void => {
    if (next === section) return;
    if (section === 'policy' && policyDirty) setAsking(next);
    else open(next);
  };

  return (
    <div className="flex flex-col gap-4">
      <StatusBanner overview={data} />

      <div className="max-w-[35.5rem]">
        <Select
          aria-label="Section"
          value={section}
          options={SECTIONS.filter((item) => visible.includes(item.key)).map((item) => ({
            value: item.key,
            label: item.label
          }))}
          onChange={(value) => choose(value as McpSection)}
          className="rounded-xl font-semibold shadow-sm"
        />
      </div>

      {section === 'setup' && <SetupSection overview={data} />}
      {section === 'keys' && <KeysSection overview={data} />}
      {section === 'policy' && <PolicySection overview={data} onDirty={setPolicyDirty} />}
      {section === 'members' && <MembersSection />}
      {section === 'activity' && <ActivitySection />}

      <Dialog open={asking !== null} onOpenChange={(next) => !next && setAsking(null)}>
        <DialogContent title="Discard your unsaved policy changes?" width="max-w-[28rem]">
          <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
            <DialogClose asChild>
              <Button variant="outline">Keep editing</Button>
            </DialogClose>
            <Button variant="danger" onClick={() => asking && open(asking)}>
              Discard
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
