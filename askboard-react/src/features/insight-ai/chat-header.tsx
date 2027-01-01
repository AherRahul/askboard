/**
 * The conversation header (plan 08, 3.5 and 3.11 to 3.13): the sparkles and the title on one line, then at the
 * right "Knows N tables" (the Knows popover), the scope select ("All sources" or one connection) and "Share" /
 * "Make private". Only the chat's creator gets the scope and Share controls; a first visit with no chat shows the
 * title alone.
 */
import { InfiniteData, useMutation, useQueryClient } from '@tanstack/react-query';
import { BookOpen, Lock, MessagesSquare, Sparkles, Users } from 'lucide-react';
import { ReactElement } from 'react';
import { Select } from '../../shared/ui/controls';
import { Popover, PopoverContent, PopoverTrigger } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { useConnections } from '../databases/databases-api';
import DocumentsSelect from '../documents/documents-select';
import { copyText } from '../sharing/clipboard';
import { useSession } from '../session/session';
import {
  conversationQuery,
  CONVERSATIONS_QUERY,
  IConversationPage,
  knowsQuery,
  patchConversation
} from './insight-ai-api';
import { knowsLabel } from './insight-ai-logic';
import type { IAiConversation, IConversationDetail, IKnows } from './insight-ai-types';
import { patchListCache, useKnows } from './use-conversations';

const ALL = 'all';

function KnowsPopover({ knows }: { knows: IKnows }): ReactElement {
  const rows: [string, string][] = [
    ['Described', `${knows.described.toLocaleString('en-US')} of ${knows.total_tables.toLocaleString('en-US')}`],
    ['Columns', knows.columns.toLocaleString('en-US')],
    ['Datasets', knows.datasets.toLocaleString('en-US')],
    ['Verified answers', knows.verified_answers.toLocaleString('en-US')]
  ];
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="inline-flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm text-gray-600 hover:bg-gray-100 hover:text-gray-900"
        >
          <BookOpen className="h-4 w-4" aria-hidden />
          {knowsLabel(knows.described, knows.datasets)}
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-80 p-4">
        <p className="text-sm font-bold text-gray-900">What this chat already knows</p>
        <p className="mt-1 text-xs leading-relaxed text-gray-500">
          Read once when the conversation started, so questions do not spend a round trip rediscovering your schema.
        </p>
        <dl className="mt-3 space-y-1.5 text-[0.8125rem]">
          {rows.map(([label, value]) => (
            <div key={label} className="flex justify-between gap-3">
              <dt className="text-gray-600">{label}</dt>
              <dd className="font-semibold text-gray-900">{value}</dd>
            </div>
          ))}
        </dl>
        {knows.databases.length > 0 && (
          <dl className="mt-3 space-y-1.5 border-t border-gray-200 pt-3 text-[0.8125rem]">
            {knows.databases.map((database) => (
              <div key={database.connection_id} className="flex justify-between gap-3">
                <dt className="min-w-0 truncate text-gray-600">{database.name}</dt>
                <dd className="font-semibold text-gray-900">
                  {database.described}/{database.total}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </PopoverContent>
    </Popover>
  );
}

export default function ChatHeader({
  conversation,
  title,
  streaming,
  onOpenList
}: {
  conversation: IAiConversation | null;
  /** What the header shows: the question at once while the first answer runs (3.7). */
  title: string;
  streaming: boolean;
  /** Phones: open the conversation list. */
  onOpenList: () => void;
}): ReactElement {
  const { me, can } = useSession();
  const queryClient = useQueryClient();
  const isCreator = conversation !== null && (conversation.is_mine ?? conversation.created_by?.id === me.user.id);
  const knows = useKnows(conversation);
  const connections = useConnections(conversation !== null && isCreator && can('databases.read'));

  const patch = useMutation({
    mutationFn: (body: { is_shared?: boolean; scope_connection_id?: number | null; document_ids?: number[] }) =>
      patchConversation(conversation!.id, body),
    onSuccess: (next, body) => {
      queryClient.setQueryData<IConversationDetail>(conversationQuery(next.id), (detail) =>
        detail ? { ...detail, conversation: { ...detail.conversation, ...next } } : detail
      );
      queryClient.setQueryData<InfiniteData<IConversationPage>>(CONVERSATIONS_QUERY, (data) =>
        patchListCache(data, next)
      );
      if ('scope_connection_id' in body) void queryClient.invalidateQueries({ queryKey: knowsQuery(next.id) });
      if (body.is_shared === true) {
        void copyText(`${window.location.origin}/app/insight-ai/${next.id}`).then((copied) =>
          toast.success(
            copied
              ? 'Shared. Everyone in the workspace can read this chat. Link copied.'
              : 'Shared. Everyone in the workspace can read this chat.'
          )
        );
      }
      if (body.is_shared === false) toast.success('This chat is private again.');
    },
    onError: (error) => toast.error(error)
  });

  const scopeOptions = [
    { value: ALL, label: 'All sources' },
    ...(connections.data ?? []).map((connection) => ({ value: String(connection.id), label: connection.name }))
  ];
  // A scope the member can no longer list still shows by its id until changed.
  const scope = conversation?.scope_connection_id != null ? String(conversation.scope_connection_id) : ALL;
  if (scope !== ALL && !scopeOptions.some((option) => option.value === scope)) {
    scopeOptions.push({ value: scope, label: `Database ${scope}` });
  }

  return (
    <header className="flex min-h-14 flex-none flex-wrap items-center gap-x-3 gap-y-2 border-b border-gray-200 px-4 py-2 sm:px-6">
      <button
        type="button"
        onClick={onOpenList}
        aria-label="Conversations"
        className="grid h-9 w-9 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 md:hidden"
      >
        <MessagesSquare className="h-5 w-5" aria-hidden />
      </button>
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <Sparkles className="h-5 w-5 flex-none text-blue-600" aria-hidden />
        <h1 className="min-w-0 truncate text-xl leading-tight font-extrabold text-gray-900 sm:text-[1.625rem]">
          {title}
        </h1>
      </div>
      {conversation && (
        <div className="flex flex-none flex-wrap items-center gap-1.5">
          {knows.data && <KnowsPopover knows={knows.data} />}
          {isCreator && (
            <>
              {/* Plan 13, 3.12: shows only when there are documents to choose; saved on the chat at once. */}
              <DocumentsSelect
                chosen={conversation.document_ids ?? []}
                disabled={streaming || patch.isPending}
                onChange={(documentIds) => patch.mutate({ document_ids: documentIds })}
              />
              {/* A sized box: the select fills its parent, and a group that sizes to its content can't then keep
                  all three controls on one row. */}
              <div className="w-40 flex-none sm:w-48">
                <Select
                  aria-label="Scope"
                  value={scope}
                  options={scopeOptions}
                  disabled={streaming || patch.isPending}
                  onChange={(value) => patch.mutate({ scope_connection_id: value === ALL ? null : Number(value) })}
                  className="h-9 text-sm"
                />
              </div>
              <button
                type="button"
                onClick={() => patch.mutate({ is_shared: !conversation.is_shared })}
                disabled={patch.isPending}
                className="inline-flex h-9 items-center gap-1.5 rounded-md px-2.5 text-sm text-gray-600 hover:bg-gray-100 hover:text-gray-900 disabled:opacity-60"
              >
                {conversation.is_shared ? (
                  <Lock className="h-4 w-4" aria-hidden />
                ) : (
                  <Users className="h-4 w-4" aria-hidden />
                )}
                {/* Icon only on phones, so the three controls fit one row; screen readers still hear the label. */}
                <span className="sr-only sm:not-sr-only">{conversation.is_shared ? 'Make private' : 'Share'}</span>
              </button>
            </>
          )}
        </div>
      )}
    </header>
  );
}
