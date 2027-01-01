/**
 * The "Public links" and "Embed" tabs (plan 06, 3.3 to 3.9): an empty state or one card per link (newest
 * first), "+ New public link" / "+ New embed", and for embeds the footnote about trusted sites.
 *
 * A card shows the name, chips, "Opened ..." and its address with a copy button; embeds add the <iframe>
 * code and, when they limit rows by viewer, the secret, server code samples and "Open as this viewer".
 * Its icons edit (the form in place), replace the address, turn it off or on, and delete.
 */
import { useQueryClient, UseQueryResult } from '@tanstack/react-query';
import { Code2, Globe, Pencil, Plus, Power, RotateCw, Trash2 } from 'lucide-react';
import { ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import { LinkForm } from './link-form';
import { AddressField, Chips, CodeBlock, CopyButton, Footnote } from './share-ui';
import {
  deleteLink,
  replaceLink,
  ShareLink,
  ShareLinkSaved,
  ShareOptions,
  sharingKeys,
  updateLink,
  useShareLinks
} from './sharing-api';
import { chipsOf, defaultName, LinkKind, opensLine } from './sharing-logic';
import { ViewerPanel } from './viewer-panel';
import { useLinkUsage } from '../usage/usage-api';
import { Sparkline } from '../usage/usage-charts';

/** Plan 13 3.16: the card's 30-day bars of opens per day, under the tooltip "Opens per day". */
function LinkSparkline({ linkId }: { linkId: number }): ReactElement | null {
  const usage = useLinkUsage(linkId);
  const series = usage.data?.series;
  if (!series) return null;
  const total = series.reduce((sum, d) => sum + d.opens, 0);
  return (
    <Tooltip label="Opens per day" side="bottom">
      <span className="inline-flex">
        <Sparkline
          values={series.map((d) => d.opens)}
          days={series.map((d) => d.day)}
          width={90}
          height={18}
          label={`Opens per day: ${total} in the last 30 days`}
        />
      </span>
    </Tooltip>
  );
}

const EMPTY: Record<LinkKind, { heading: string; body: string; icon: typeof Globe }> = {
  public: {
    heading: 'No public links yet',
    body: 'With a public link, anyone holding the address can view this board without an account.',
    icon: Globe
  },
  embed: {
    heading: 'Not embedded anywhere yet',
    body: 'Embedding places this board in a page on your own site or intranet. Only the sites you trust can show it.',
    icon: Code2
  }
};

const EMBED_FOOTNOTE =
  'Only trusted sites may show the board in a frame. The embed address is still like a public link, though: anyone with it can open it directly. Share it only where you intend to, and replace it if it leaks. An embed set to show each viewer only their own rows stays closed unless your server provides a token.';

export function LinksTab({
  kind,
  dashboardId,
  options,
  filters
}: {
  kind: LinkKind;
  dashboardId: number;
  options: UseQueryResult<ShareOptions>;
  filters: Record<string, unknown>;
}): ReactElement {
  const queryClient = useQueryClient();
  const links = useShareLinks(dashboardId);
  const [creating, setCreating] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  // The link just made: its card selects its address; a new embed secret is shown once.
  const [fresh, setFresh] = useState<{ id: number; secret: string | null } | null>(null);

  const mine = (links.data ?? []).filter((link) => link.kind === kind);
  const refresh = (): Promise<void> => queryClient.invalidateQueries({ queryKey: sharingKeys.links(dashboardId) });

  const saved = async (link: ShareLinkSaved, created: boolean): Promise<void> => {
    if (created) {
      toast.success(
        kind === 'public' ? 'Public link created: copy it to share' : 'Embed created: copy the code into your page'
      );
      setCreating(false);
    } else {
      toast.success('Changes saved');
      setEditingId(null);
    }
    if (created || link.secret) setFresh({ id: link.id, secret: link.secret ?? null });
    await refresh();
  };

  if (links.isPending || options.isPending) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-28" />
        <Skeleton className="h-9 w-40" />
      </div>
    );
  }
  if (links.isError || options.isError || !options.data) {
    return (
      <p role="alert" className="text-sm text-red-600">
        Couldn’t load the links. Close and open the dialog again.
      </p>
    );
  }

  const form = (link?: ShareLink): ReactElement => (
    <LinkForm
      kind={kind}
      dashboardId={dashboardId}
      options={options.data}
      filters={filters}
      link={link}
      onSaved={(result, created) => void saved(result, created)}
      onCancel={() => (link ? setEditingId(null) : setCreating(false))}
    />
  );
  const empty = EMPTY[kind];
  const Icon = empty.icon;

  return (
    <div className="space-y-3">
      {creating
        ? form()
        : mine.length === 0 && (
            <div className="rounded-lg border border-dashed border-gray-300 px-6 py-6 text-center">
              <Icon className="mx-auto h-6 w-6 text-gray-700" aria-hidden />
              <p className="mt-2 text-[0.9375rem] font-semibold text-gray-900">{empty.heading}</p>
              <p className="mx-auto mt-1 max-w-[25rem] text-xs text-gray-600">{empty.body}</p>
            </div>
          )}

      {mine.map((link) =>
        editingId === link.id ? (
          <div key={link.id}>{form(link)}</div>
        ) : (
          <LinkCard
            key={link.id}
            link={link}
            fresh={fresh?.id === link.id}
            freshSecret={fresh?.id === link.id ? fresh.secret : null}
            onEdit={() => {
              setCreating(false);
              setEditingId(link.id);
            }}
            onChanged={refresh}
          />
        )
      )}

      {!creating && (
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            setEditingId(null);
            setCreating(true);
          }}
        >
          <Plus className="h-4 w-4" aria-hidden />
          {kind === 'public' ? 'New public link' : 'New embed'}
        </Button>
      )}

      {kind === 'embed' && (
        <div className="pt-2">
          <Footnote>{EMBED_FOOTNOTE}</Footnote>
        </div>
      )}
    </div>
  );
}

type Confirming = 'replace' | 'delete' | null;

function LinkCard({
  link,
  fresh,
  freshSecret,
  onEdit,
  onChanged
}: {
  link: ShareLink;
  fresh: boolean;
  freshSecret: string | null;
  onEdit: () => void;
  onChanged: () => Promise<void>;
}): ReactElement {
  const [confirming, setConfirming] = useState<Confirming>(null);
  const [toggling, setToggling] = useState(false);
  const title = link.name || defaultName(link.kind as 'public' | 'embed');
  const isEmbed = link.kind === 'embed';

  const toggle = async (): Promise<void> => {
    setToggling(true);
    try {
      await updateLink(link.id, { is_enabled: !link.is_enabled });
      toast.success(link.is_enabled ? 'Link turned off' : 'Link turned on');
      await onChanged();
    } catch (caught) {
      toast.error(caught);
    } finally {
      setToggling(false);
    }
  };

  return (
    <article aria-label={title} className="rounded-lg border border-gray-200 bg-white p-4">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <h4 className="truncate text-sm font-semibold text-gray-900">{title}</h4>
          <Chips chips={chipsOf(link)} />
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
            <p className="text-xs text-gray-500">{opensLine(link)}</p>
            {link.count_opens && link.open_count > 0 && <LinkSparkline linkId={link.id} />}
          </div>
        </div>
        <div className="flex flex-none items-center gap-0.5">
          <CardIcon label="Edit" onClick={onEdit}>
            <Pencil className="h-4 w-4" aria-hidden />
          </CardIcon>
          <CardIcon label="Swap for a new link" onClick={() => setConfirming('replace')}>
            <RotateCw className="h-4 w-4" aria-hidden />
          </CardIcon>
          <CardIcon label={link.is_enabled ? 'Turn off' : 'Turn on'} busy={toggling} onClick={() => void toggle()}>
            <Power className={link.is_enabled ? 'h-4 w-4' : 'h-4 w-4 text-red-600'} aria-hidden />
          </CardIcon>
          <CardIcon label="Delete" onClick={() => setConfirming('delete')}>
            <Trash2 className="h-4 w-4" aria-hidden />
          </CardIcon>
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2">
        <AddressField value={link.url} label={isEmbed ? 'Embed address' : 'Public link address'} autoSelect={fresh} />
        <CopyButton
          text={link.url}
          label={isEmbed ? 'Copy address' : 'Copy link'}
          toastMessage={isEmbed ? 'Address copied' : 'Link copied'}
        />
      </div>
      {isEmbed && link.code && (
        <div className="mt-2 flex items-start gap-2">
          <CodeBlock value={link.code} label="Embed code" />
          <CopyButton text={link.code} label="Copy code" toastMessage="Code copied" />
        </div>
      )}
      {isEmbed && link.viewer_rows.enabled && <ViewerPanel link={link} freshSecret={freshSecret} />}

      {confirming === 'replace' && (
        <ConfirmDialog
          title="Replace this link?"
          body="You get a fresh address to share, and the old one stops working straight away."
          confirm="Replace link"
          danger={false}
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            try {
              await replaceLink(link.id);
              toast.success('Link replaced: share the new address');
              setConfirming(null);
              await onChanged();
            } catch (caught) {
              toast.error(caught);
            }
          }}
        />
      )}
      {confirming === 'delete' && (
        <ConfirmDialog
          title="Delete this link?"
          body="Its address stops working for good."
          confirm="Delete"
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            try {
              await deleteLink(link.id);
              toast.success('Link deleted');
              setConfirming(null);
              await onChanged();
            } catch (caught) {
              toast.error(caught);
            }
          }}
        />
      )}
    </article>
  );
}

function CardIcon({
  label,
  onClick,
  busy = false,
  children
}: {
  label: string;
  onClick: () => void;
  busy?: boolean;
  children: ReactNode;
}): ReactElement {
  return (
    <Tooltip label={label} side="top">
      <button
        type="button"
        aria-label={label}
        disabled={busy}
        onClick={onClick}
        className="grid h-8 w-8 place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900 disabled:opacity-50"
      >
        {children}
      </button>
    </Tooltip>
  );
}
