/**
 * The share dialog (plan 06, 3.1): `Share “{name}”`, "Link to this view" with "Copy link", then three tabs:
 * People (3.2), Public links (3.3 to 3.5) and Embed (3.6 to 3.9).
 *
 * Opened from the board view's toolbar (with the current tab and filters in the address, so "Lock the
 * filters I've set" has values) and from a card on the Boards page (no filters). It loads access, the
 * links and the share options when it opens. Tabs a workspace has switched off are hidden.
 */
import clsx from 'clsx';
import { Code2, Globe, Link2, Users } from 'lucide-react';
import { ReactElement, useState } from 'react';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { LinksTab } from './links-tab';
import { PeopleTab } from './people-tab';
import { AddressField, CopyButton } from './share-ui';
import { useShareOptions } from './sharing-api';

export interface IShareTarget {
  id: number;
  name: string;
  slug: string;
}

type TabKey = 'people' | 'public' | 'embed';

const TABS: { key: TabKey; label: string; icon: typeof Users }[] = [
  { key: 'people', label: 'People', icon: Users },
  { key: 'public', label: 'Public links', icon: Globe },
  { key: 'embed', label: 'Embed', icon: Code2 }
];

export function ShareDialog({
  target,
  viewUrl,
  filters = {},
  onClose
}: {
  target: IShareTarget;
  /** The address "Link to this view" copies (the view page passes its own, with ?tab= and ?f=). */
  viewUrl?: string;
  /** The filter values set on the board now ("Lock the filters I've set"). */
  filters?: Record<string, unknown>;
  onClose: () => void;
}): ReactElement {
  const [tab, setTab] = useState<TabKey>('people');
  const options = useShareOptions(target.id);
  const features = options.data?.features ?? { public: true, embed: true };
  const shown = TABS.filter((t) => t.key === 'people' || features[t.key] !== false);
  const address = viewUrl ?? `${window.location.origin}/app/dashboards/${target.slug}`;

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        title={`Share “${target.name}”`}
        description="Share a link with colleagues, grant access, create a public link or put the board on your site."
        width="max-w-[41.875rem]"
        // Focus the dialog itself on open: the first field is the address, which selects all on focus.
        onOpenAutoFocus={(event) => {
          event.preventDefault();
          (event.currentTarget as HTMLElement | null)?.focus();
        }}
      >
        <div className="min-h-0 flex-1 overflow-y-auto px-6 pt-4 pb-6">
          <section aria-labelledby="share-view-link">
            <h3 id="share-view-link" className="flex items-center gap-2 text-sm font-semibold text-gray-900">
              <Link2 className="h-4 w-4" aria-hidden />
              Link to this view
            </h3>
            <p className="mt-1 text-xs text-gray-500">
              Takes workspace members who have access straight to this tab of the board.
            </p>
            <div className="mt-2 flex items-center gap-2">
              <AddressField value={address} label="Link to this view" />
              <CopyButton text={address} label="Copy link" />
            </div>
          </section>

          <div
            role="tablist"
            aria-label="Ways to share"
            className="mt-5 grid grid-cols-3 gap-1 rounded-lg bg-gray-100 p-1"
          >
            {shown.map(({ key, label, icon: Icon }) => (
              <button
                key={key}
                type="button"
                role="tab"
                id={`share-tab-${key}`}
                aria-selected={tab === key}
                aria-controls={`share-panel-${key}`}
                onClick={() => setTab(key)}
                className={clsx(
                  'flex h-8 items-center justify-center gap-2 rounded-md text-sm transition-colors',
                  tab === key ? 'bg-white font-semibold text-gray-900 shadow-sm' : 'text-gray-600 hover:text-gray-900'
                )}
              >
                <Icon className="h-4 w-4" aria-hidden />
                {label}
              </button>
            ))}
          </div>

          <div role="tabpanel" id={`share-panel-${tab}`} aria-labelledby={`share-tab-${tab}`} className="mt-4">
            {tab === 'people' ? (
              <PeopleTab dashboardId={target.id} />
            ) : (
              <LinksTab key={tab} kind={tab} dashboardId={target.id} options={options} filters={filters} />
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
