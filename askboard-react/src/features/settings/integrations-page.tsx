/**
 * Settings > Integrations, /app/settings/integrations (plan 10, 3.10 to 3.14; the AI card is plan 08's, 3.1 and 3.2).
 *
 * One big card, "Messaging and AI services": the summary line ("0 of 4 integrations connected for alerts and
 * digests.") with "Manage sources" at the right, then four cards: AI services,
 * WhatsApp Business, Slack Workspace and Email (SMTP). Each opens its dialog.
 *
 * The dialogs edit drafts held here: the AI one (PUT /ai/settings) and the channels' (WhatsApp, Slack and SMTP keys of
 * the workspace settings). The Unsaved changes bar appears while either differs from what is saved, Save stays
 * disabled while a field rule fails, and "Save changes" sends each changed part once: the channels' keys in one
 * PUT /workspace/settings. A failed save's field errors show under the fields when the dialog is opened again.
 * Secrets never come back from the server; a field left empty keeps the saved one.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Database, Mail, MessageCircle, Plug } from 'lucide-react';
import { ReactElement, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '../../shared/api/client';
import { Skeleton } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { AI_SETTINGS_QUERY, AI_STATUS_QUERY, getSettings, putSettings } from '../insight-ai/insight-ai-api';
import type { IAiSettings } from '../insight-ai/insight-ai-types';
import IntegrationCard, { CardBadge } from '../integrations/integration-card';
import { SlackDialog, SmtpDialog, WhatsappDialog } from '../integrations/integration-dialogs';
import { putIntegrationSettings, useWorkspacePlan, useWorkspaceSettings } from '../integrations/integrations-api';
import {
  cardFooter,
  ChannelCard,
  inPlan,
  integrationChanges,
  IntegrationDraft,
  IntegrationKey,
  integrationProblems,
  integrationsDirty,
  isCardConnected,
  SAVED_TOAST,
  savedFrom,
  summaryLine
} from '../integrations/integrations-logic';
import { useSession } from '../session/session';
import AiServicesCard from './ai-services-card';
import AiServicesDialog from './ai-services-dialog';
import {
  AiField,
  aiChanges,
  aiDraftChanged,
  aiDraftFrom,
  aiProblems,
  defaultAiSettings,
  IAiDraft,
  isConnected,
  serverProblem,
  switchAssistant
} from './ai-settings-logic';
import { SETTINGS_QUERY } from './governance-logic';
import SectionCard from './section-card';
import { useUnsavedBar } from './settings-frame';

const FIELDS: AiField[] = ['model', 'base_url', 'api_key_override'];

/** One object for every render: a new one each time would reset the draft in a loop. */
const FALLBACK_SETTINGS = defaultAiSettings();

type OpenDialog = 'ai' | ChannelCard | null;

/** The three channel cards, after the AI card. */
const CHANNEL_CARDS: {
  card: ChannelCard;
  id: string;
  title: string;
  description: string;
  icon: typeof Mail;
  tile: string;
}[] = [
  {
    card: 'whatsapp',
    id: 'setting-whatsapp',
    title: 'WhatsApp Business',
    description: 'Alerts, digests and automation messages, sent from your WhatsApp Business number.',
    icon: MessageCircle,
    tile: 'bg-highlight/45 text-blue-800'
  },
  {
    card: 'slack',
    id: 'setting-slack',
    title: 'Slack Workspace',
    description: 'Post boards and findings to your team in Slack channels.',
    icon: Plug,
    tile: 'bg-gray-100 text-gray-700'
  },
  {
    card: 'smtp',
    id: 'setting-smtp',
    title: 'Email (SMTP)',
    description: 'Send email through your own SMTP server, under your own name.',
    icon: Mail,
    tile: 'bg-highlight/45 text-blue-800'
  }
];

export default function IntegrationsPage(): ReactElement {
  const { can } = useSession();
  const canConfigure = can('insight_ai.configure');
  const canRead = canConfigure || can('insight_ai.use');
  const canManageOrg = can('organization.manage');
  const queryClient = useQueryClient();

  // ── AI services (plan 08) ──
  const settings = useQuery({ queryKey: AI_SETTINGS_QUERY, queryFn: getSettings, enabled: canRead, retry: false });
  // Without either right the card still shows, and its dialog opens read-only on the defaults.
  const source: IAiSettings | undefined =
    settings.data ?? (canRead && !settings.isError ? undefined : FALLBACK_SETTINGS);
  const saved = useMemo(() => (source ? aiDraftFrom(source) : null), [source]);
  const [draft, setDraft] = useState<IAiDraft | null>(null);
  const [serverFields, setServerFields] = useState<Record<string, string>>({});

  // The draft starts from the saved values and follows them until the person changes something.
  useEffect(() => {
    if (saved && (!draft || !aiDraftChanged(saved, draft))) setDraft(saved);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [saved]);

  // ── WhatsApp, Slack and Email (plan 10) ──
  const workspace = useWorkspaceSettings();
  const plan = useWorkspacePlan();
  const channelSaved = useMemo(() => savedFrom(workspace.data), [workspace.data]);
  const [channelDraft, setChannelDraft] = useState<IntegrationDraft | null>(null);
  const [channelFields, setChannelFields] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!workspace.data) return;
    if (!channelDraft || !integrationsDirty(channelSaved, channelDraft)) setChannelDraft(channelSaved.values);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [channelSaved]);

  const [open, setOpen] = useState<OpenDialog>(null);
  const [saving, setSaving] = useState(false);

  const aiRules = draft ? aiProblems(draft) : {};
  const channelRules = channelDraft ? integrationProblems(channelDraft) : {};
  const aiDirty = Boolean(canConfigure && saved && draft && aiDraftChanged(saved, draft));
  const channelDirty = Boolean(canManageOrg && channelDraft && integrationsDirty(channelSaved, channelDraft));
  const valid = Object.keys(aiRules).length === 0 && Object.keys(channelRules).length === 0;

  const saveAi = useMutation({
    mutationFn: (body: ReturnType<typeof aiChanges>) => putSettings(body as Record<string, unknown>),
    onSuccess: (reply) => {
      queryClient.setQueryData(AI_SETTINGS_QUERY, reply);
      setDraft(aiDraftFrom(reply));
      setServerFields({});
      void queryClient.invalidateQueries({ queryKey: AI_STATUS_QUERY });
    },
    onError: (error) => {
      if (error instanceof ApiError) setServerFields(error.fields);
    }
  });

  const saveChannels = useMutation({
    mutationFn: putIntegrationSettings,
    onSuccess: (rows) => {
      queryClient.setQueryData(SETTINGS_QUERY, rows);
      setChannelDraft(savedFrom(rows).values);
      setChannelFields({});
      // The alert dialog's channel list reads these keys.
      void queryClient.invalidateQueries({ queryKey: ['alerts', 'channels'] });
    },
    onError: (error) => {
      if (error instanceof ApiError) setChannelFields(error.fields);
    }
  });

  /** Sends each changed part once; the toast says which were saved. */
  const saveAll = async (): Promise<void> => {
    if (!valid || saving) return;
    setSaving(true);
    try {
      if (aiDirty && saved && draft) await saveAi.mutateAsync(aiChanges(saved, draft));
      if (channelDirty && channelDraft) await saveChannels.mutateAsync(integrationChanges(channelSaved, channelDraft));
      toast.success(channelDirty ? SAVED_TOAST : 'Settings saved');
    } catch (error) {
      toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  useUnsavedBar({
    dirty: aiDirty || channelDirty,
    saving,
    canSave: valid,
    onSave: () => void saveAll(),
    onDiscard: () => {
      setDraft(saved);
      setServerFields({});
      setChannelDraft(channelSaved.values);
      setChannelFields({});
    }
  });

  const aiProblemsShown: Partial<Record<AiField, string>> = {};
  for (const field of FIELDS) {
    const message = aiRules[field] ?? serverProblem(serverFields, field);
    if (message) aiProblemsShown[field] = message;
  }
  const channelProblems: Partial<Record<IntegrationKey, string>> = { ...channelRules };
  for (const [key, message] of Object.entries(channelFields)) {
    if (!(key in channelProblems)) channelProblems[key as IntegrationKey] = message;
  }

  const changeAi = (next: IAiDraft): void => {
    setDraft(next);
    if (Object.keys(serverFields).length > 0) setServerFields({});
  };
  const changeChannel = (key: IntegrationKey, value: string): void => {
    setChannelDraft((current) => (current ? { ...current, [key]: value } : current));
    if (key in channelFields) {
      setChannelFields((current) => {
        const next = { ...current };
        delete next[key];
        return next;
      });
    }
  };

  const features = plan.data?.features;
  const connectedCount =
    (isConnected(source) ? 1 : 0) +
    CHANNEL_CARDS.filter(({ card }) => workspace.data && isCardConnected(card, channelSaved)).length;
  const badgeOf = (card: ChannelCard): CardBadge =>
    !inPlan(card, features) ? 'not-in-plan' : isCardConnected(card, channelSaved) ? 'connected' : 'not-connected';
  const dialogProps = channelDraft
    ? {
        saved: channelSaved,
        draft: channelDraft,
        problems: channelProblems,
        canEdit: canManageOrg,
        onChange: changeChannel,
        onClose: () => setOpen(null)
      }
    : null;

  return (
    <SectionCard
      icon={Plug}
      title="Messaging and AI services"
      subtitle="Where alerts and digests are delivered, and which AI models Ask AI uses."
    >
      <div className="mb-5 flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        {workspace.data && draft ? (
          <p className="text-[0.9375rem] text-gray-700">{summaryLine(connectedCount)}</p>
        ) : (
          <Skeleton className="h-5 w-80" />
        )}
        <Link
          to="/app/databases"
          className="inline-flex items-center gap-1.5 text-sm font-bold text-blue-600 hover:text-blue-800"
        >
          <Database className="h-4 w-4" aria-hidden />
          Manage sources
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {draft ? (
          <AiServicesCard settings={source} onConfigure={() => setOpen('ai')} />
        ) : (
          <Skeleton className="h-[16.5rem] w-full rounded-xl" />
        )}
        {CHANNEL_CARDS.map(({ card, id, title, description, icon, tile }) => {
          if (!workspace.data) return <Skeleton key={card} className="h-[16.5rem] w-full rounded-xl" />;
          const footer = cardFooter(card, channelSaved);
          return (
            <IntegrationCard
              key={card}
              id={id}
              icon={icon}
              tile={tile}
              title={title}
              description={description}
              badge={badgeOf(card)}
              status={footer.status}
              action={footer.action}
              onAction={() => setOpen(card)}
            />
          );
        })}
      </div>

      {workspace.isError && (
        <p role="alert" className="mt-4 text-sm text-red-600">
          {workspace.error.message}
        </p>
      )}

      {draft && source && (
        <AiServicesDialog
          open={open === 'ai'}
          draft={draft}
          problems={aiProblemsShown}
          canEdit={canConfigure}
          onChange={changeAi}
          onSwitch={(on) => changeAi(switchAssistant(draft, source, on))}
          onClose={() => setOpen(null)}
        />
      )}
      {dialogProps && (
        <>
          <WhatsappDialog open={open === 'whatsapp'} {...dialogProps} />
          <SlackDialog open={open === 'slack'} {...dialogProps} />
          <SmtpDialog open={open === 'smtp'} {...dialogProps} />
        </>
      )}
    </SectionCard>
  );
}
