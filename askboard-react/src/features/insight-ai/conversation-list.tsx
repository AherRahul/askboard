/**
 * The conversation list (plan 08, 3.14): "New chat", then the member's own conversations, newest first, 50 at a
 * time with more on scroll. The open one is a white card with a border. Hover or focus shows the pencil (rename
 * in place: Enter or leaving the field saves, Esc cancels, empty keeps the old title) and the bin (delete, after
 * a confirm). A shared chat has a small people icon after its title.
 */
import { InfiniteData, useMutation, useQueryClient } from '@tanstack/react-query';
import clsx from 'clsx';
import { MessageSquarePlus, Pencil, Trash2, Users } from 'lucide-react';
import { KeyboardEvent, ReactElement, UIEvent, useState } from 'react';
import { Link } from 'react-router-dom';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { ConfirmDialog } from '../dashboards/editor-dialogs';
import {
  conversationQuery,
  CONVERSATIONS_QUERY,
  deleteConversation,
  IConversationPage,
  patchConversation
} from './insight-ai-api';
import type { IAiConversation } from './insight-ai-types';
import { MAX_TITLE, patchListCache, useConversationList } from './use-conversations';

function Item({
  conversation,
  selected,
  onDelete
}: {
  conversation: IAiConversation;
  selected: boolean;
  onDelete: (conversation: IAiConversation) => void;
}): ReactElement {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(conversation.title);

  const rename = useMutation({
    mutationFn: (title: string) => patchConversation(conversation.id, { title }),
    onSuccess: (next) => {
      queryClient.setQueryData<InfiniteData<IConversationPage>>(CONVERSATIONS_QUERY, (data) =>
        patchListCache(data, next)
      );
      void queryClient.invalidateQueries({ queryKey: conversationQuery(conversation.id) });
    },
    onError: (error) => toast.error(error)
  });

  const finish = (save: boolean): void => {
    setEditing(false);
    const title = draft.trim().slice(0, MAX_TITLE);
    if (save && title && title !== conversation.title) rename.mutate(title);
    else setDraft(conversation.title);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Enter') finish(true);
    if (event.key === 'Escape') {
      event.stopPropagation();
      finish(false);
    }
  };

  if (editing) {
    return (
      <li>
        <input
          autoFocus
          value={draft}
          maxLength={MAX_TITLE}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={onKeyDown}
          onBlur={() => finish(true)}
          aria-label="Conversation title"
          className="h-9 w-full rounded-lg border border-blue-600 bg-white px-2.5 text-sm"
        />
      </li>
    );
  }

  return (
    <li
      className={clsx(
        'group relative flex min-w-0 items-center rounded-lg border',
        selected ? 'border-gray-200 bg-white shadow-xs' : 'border-transparent hover:bg-gray-100'
      )}
    >
      <Link
        to={`/app/insight-ai/${conversation.id}`}
        aria-current={selected ? 'page' : undefined}
        className="flex min-w-0 flex-1 items-center gap-1.5 py-2 pr-2 pl-2.5 text-sm text-gray-800"
      >
        <span className="truncate">{conversation.title}</span>
        {conversation.is_shared && <Users className="h-3.5 w-3.5 flex-none text-gray-500" aria-label="Shared" />}
      </Link>
      <span className="hidden flex-none items-center gap-0.5 pr-1 group-focus-within:flex group-hover:flex">
        <button
          type="button"
          onClick={() => {
            setDraft(conversation.title);
            setEditing(true);
          }}
          aria-label={`Rename ${conversation.title}`}
          className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-200 hover:text-gray-900"
        >
          <Pencil className="h-3.5 w-3.5" aria-hidden />
        </button>
        <button
          type="button"
          onClick={() => onDelete(conversation)}
          aria-label={`Delete ${conversation.title}`}
          className="grid h-7 w-7 place-items-center rounded-md text-gray-500 hover:bg-gray-200 hover:text-red-700"
        >
          <Trash2 className="h-3.5 w-3.5" aria-hidden />
        </button>
      </span>
    </li>
  );
}

export default function ConversationList({
  selectedId,
  onNewChat,
  onDeleted,
  creating,
  newChatOff = false
}: {
  selectedId: number | null;
  onNewChat: () => void;
  /** After a delete; the page moves off a conversation that is gone. */
  onDeleted: (id: number) => void;
  creating: boolean;
  /** No new chats (Ask AI has no model yet); the list itself still opens. */
  newChatOff?: boolean;
}): ReactElement {
  const queryClient = useQueryClient();
  const list = useConversationList();
  const [deleting, setDeleting] = useState<IAiConversation | null>(null);
  const items = list.data?.pages.flatMap((page) => page.data) ?? [];

  const onScroll = (event: UIEvent<HTMLDivElement>): void => {
    const element = event.currentTarget;
    if (
      element.scrollHeight - element.scrollTop - element.clientHeight < 120 &&
      list.hasNextPage &&
      !list.isFetchingNextPage
    ) {
      void list.fetchNextPage();
    }
  };

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex-none p-3">
        <button
          type="button"
          onClick={onNewChat}
          disabled={creating || newChatOff}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-gray-300 bg-white text-sm font-semibold text-gray-900 hover:bg-gray-50 disabled:opacity-60"
        >
          {creating ? <Spinner className="h-4 w-4" /> : <MessageSquarePlus className="h-4 w-4" aria-hidden />}
          New chat
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto px-3 pb-3" onScroll={onScroll}>
        {list.isPending ? (
          <div className="grid place-items-center py-6">
            <Spinner className="h-4 w-4 text-gray-500" />
          </div>
        ) : items.length === 0 ? (
          <p className="px-1 text-sm text-gray-500">No conversations yet.</p>
        ) : (
          <ul className="space-y-0.5" aria-label="Conversations">
            {items.map((conversation) => (
              <Item
                key={conversation.id}
                conversation={conversation}
                selected={conversation.id === selectedId}
                onDelete={setDeleting}
              />
            ))}
          </ul>
        )}
        {list.isFetchingNextPage && (
          <div className="grid place-items-center py-3">
            <Spinner className="h-4 w-4 text-gray-500" />
          </div>
        )}
      </div>

      {deleting && (
        <ConfirmDialog
          title="Delete this conversation?"
          body="It's removed for good, including what it showed."
          confirm="Delete"
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            try {
              await deleteConversation(deleting.id);
              const id = deleting.id;
              setDeleting(null);
              queryClient.removeQueries({ queryKey: conversationQuery(id) });
              await queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY });
              onDeleted(id);
            } catch (error) {
              toast.error(error);
            }
          }}
        />
      )}
    </div>
  );
}
