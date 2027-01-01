/**
 * Ask AI (plan 08, 3.3 to 3.15): /app/insight-ai and /app/insight-ai/:conversationId, one route so the page
 * stays mounted while a first question moves it to the new chat's address.
 *
 *   No model configured (3.3)   the same two columns, so past conversations still open and read; a notice says
 *                               why nothing new can be asked, the composer and New chat are off, and with no
 *                               conversation open the right side is the dashed card pointing to Settings
 *   Two columns (3.4)           the conversation list at the left; the header, the thread (or the empty state
 *                               with four suggestions) and the composer at the right
 *   Asking (3.7)                the question at once at the right, then steps, "Thinking..." and the text as it
 *                               streams; the stored message replaces the live one when it ends
 *
 * A shared chat opened by someone else is read-only: no composer, no Share or scope (3.13).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, Sparkles, TriangleAlert } from 'lucide-react';
import { ReactElement, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { Spinner } from '../../shared/ui/spinner';
import { toast } from '../../shared/ui/toast';
import { useSession } from '../session/session';
import { CantOpen } from '../shell/state-pages';
import Answer from './answer';
import { liveAnswer, pendingQuestion, storedAnswer } from './blocks-logic';
import ChatHeader from './chat-header';
import Composer from './composer';
import ConversationList from './conversation-list';
import {
  AI_STATUS_QUERY,
  conversationQuery,
  CONVERSATIONS_QUERY,
  createConversation,
  getConversation,
  getStatus
} from './insight-ai-api';
import { readyChip } from './insight-ai-logic';
import type { IAiConversation, IAiMessage, IConversationDetail } from './insight-ai-types';
import { useAnswerStream } from './use-answer-stream';
import { useKnows } from './use-conversations';

const SUGGESTIONS = [
  'Which region had the highest revenue?',
  'How has revenue moved month over month?',
  'What are my top 10 customers by spend?',
  'Which products are selling below average?'
];

/** A conversation holds at most 60 questions (4.12). */
const MAX_QUESTIONS = 60;

const NEW_TITLE = 'New conversation';

// ── States ──────────────────────────────────────────────────────────────────────────────────────

/** The general reason, when the server gives none of its own (it names the exact switch when it does). */
const SET_UP_HINT = 'Set an API key and a model under Settings → Integrations → AI services, then return here.';

function NotConfigured({ detail }: { detail: string | null }): ReactElement {
  const { can } = useSession();
  const navigate = useNavigate();
  // Shown in the chat area, which brings no padding of its own.
  return (
    <div className="px-4 py-6 md:px-6">
      <div className="mx-auto max-w-[48rem]">
        {/* the same frame, icon and type sizes as the other pages' empty states (alerts, charts, automations) */}
        <div className="flex flex-col items-center rounded-2xl border border-dashed border-gray-300 bg-white px-6 py-14 text-center">
          <span className="grid h-12 w-12 place-items-center rounded-full bg-amber-50 text-amber-600">
            <TriangleAlert className="h-6 w-6" aria-hidden />
          </span>
          <h2 className="mt-4 text-lg font-bold text-gray-900">Ask AI isn&apos;t set up yet</h2>
          {/* the server's own reason when it gives one (it names the exact switch); otherwise the general one: both
              together said the same thing twice */}
          <p className="mt-1.5 max-w-md text-sm text-pretty text-gray-500">
            {detail ?? SET_UP_HINT} Past conversations stay in the list and still open.
          </p>
          {(can('organization.read') || can('organization.manage')) && (
            <Button className="mt-5" onClick={() => navigate('/app/settings/integrations')}>
              Open Integrations
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

function EmptyState({
  conversation,
  disabled,
  onAsk
}: {
  conversation: IAiConversation | null;
  disabled: boolean;
  onAsk: (text: string) => void;
}): ReactElement {
  const knows = useKnows(conversation);
  return (
    <div className="flex min-h-full flex-col items-center justify-center px-4 py-10 text-center">
      <span className="grid h-11 w-11 place-items-center rounded-xl bg-highlight/45 text-blue-800">
        <Sparkles className="h-5 w-5" aria-hidden />
      </span>
      <h2 className="mt-4 text-xl font-bold text-gray-900">What would you like to know?</h2>
      <p className="mt-2 max-w-[28rem] text-sm leading-relaxed text-gray-500">
        Ask about your data in plain language. Every answer shows the query behind it, so you can check the number
        rather than take it on trust.
      </p>
      {conversation && knows.data && (
        <span className="mt-4 inline-flex items-center gap-1.5 rounded-full border border-gray-200 bg-white px-3 py-1 text-xs text-gray-600">
          <BookOpen className="h-3.5 w-3.5" aria-hidden />
          {readyChip(knows.data.described, knows.data.datasets, knows.data.verified_answers)}
        </span>
      )}
      <div className="mt-6 grid w-full max-w-[42rem] gap-3 sm:grid-cols-2">
        {SUGGESTIONS.map((suggestion) => (
          <button
            key={suggestion}
            type="button"
            disabled={disabled}
            onClick={() => onAsk(suggestion)}
            className="rounded-xl border border-gray-200 bg-white px-4 py-3 text-left text-[0.9375rem] text-gray-800 hover:border-blue-600/50 hover:bg-gray-50 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {suggestion}
          </button>
        ))}
      </div>
    </div>
  );
}

function Question({ text, attachments }: { text: string; attachments?: IAiMessage['attachments'] }): ReactElement {
  return (
    <div className="flex flex-col items-end gap-1.5">
      {attachments && attachments.length > 0 && (
        <p className="max-w-[60%] truncate text-xs text-gray-500">
          {attachments.map((file) => file.file_name).join(', ')}
        </p>
      )}
      {text && <p className="max-w-[60%] text-sm whitespace-pre-wrap text-gray-900">{text}</p>}
    </div>
  );
}

// ── The page ────────────────────────────────────────────────────────────────────────────────────

export default function InsightAiPage(): ReactElement {
  const status = useQuery({ queryKey: AI_STATUS_QUERY, queryFn: getStatus });
  if (status.isPending) {
    return (
      <div className="grid flex-1 place-items-center">
        <Spinner className="h-6 w-6 text-blue-600" />
      </div>
    );
  }
  if (status.isError) {
    return (
      <div className="grid flex-1 place-items-center px-4 text-center">
        <div role="alert">
          <p className="text-sm font-semibold text-gray-900">Ask AI couldn&apos;t load.</p>
          <p className="mt-1 text-sm text-gray-500">{status.error.message}</p>
          <Button variant="outline" size="sm" className="mt-4" onClick={() => void status.refetch()}>
            Try again
          </Button>
        </div>
      </div>
    );
  }
  if (!status.data.enabled) return <CantOpen page="Ask AI" switchedOff />;
  // Without a model the history still reads: hiding it made a workspace's past questions look lost.
  return <Chat setup={status.data.configured ? null : { detail: status.data.detail }} />;
}

function Chat({ setup }: { setup: { detail: string | null } | null }): ReactElement {
  const { can } = useSession();
  const isAdmin = can('insight_ai.configure');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const params = useParams();
  const conversationId = params.conversationId ? Number(params.conversationId) : null;
  const [listOpen, setListOpen] = useState(false);

  const detail = useQuery({
    queryKey: conversationQuery(conversationId ?? 0),
    queryFn: () => getConversation(conversationId!),
    enabled: conversationId !== null && Number.isFinite(conversationId),
    retry: false
  });

  const onFinished = useCallback(
    async (state: { error: { code: string } | null }, id: number): Promise<void> => {
      if (state.error?.code === 'ai_not_configured') await queryClient.invalidateQueries({ queryKey: AI_STATUS_QUERY });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: conversationQuery(id) }),
        queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY })
      ]);
    },
    [queryClient]
  );
  const { live, liveConversationId, ask, resume, stop } = useAnswerStream(onFinished);
  const liveHere = live !== null && liveConversationId === conversationId ? live : null;
  const streaming = liveHere !== null && liveHere.status === 'streaming';

  const create = useMutation({
    mutationFn: () => createConversation(null),
    onSuccess: (conversation) => {
      queryClient.setQueryData<IConversationDetail>(conversationQuery(conversation.id), {
        conversation,
        messages: [],
        can_ask: true
      });
      void queryClient.invalidateQueries({ queryKey: CONVERSATIONS_QUERY });
    },
    onError: (error) => toast.error(error)
  });

  /** The open chat, or a new one (a first question, a suggestion, a file). */
  const ensureConversation = useCallback(async (): Promise<number> => {
    if (conversationId !== null) return conversationId;
    const conversation = await create.mutateAsync();
    navigate(`/app/insight-ai/${conversation.id}`);
    return conversation.id;
  }, [conversationId, create, navigate]);

  const messages = useMemo(() => {
    const all = detail.data?.messages ?? [];
    // While an answer streams, the live copy stands in for its stored rows.
    if (!liveHere) return all;
    return all.filter((message) => message.id !== liveHere.userMessageId && message.id !== liveHere.assistantMessageId);
  }, [detail.data?.messages, liveHere]);

  const lastAssistant = [...messages].reverse().find((message) => message.role === 'assistant');
  const waitingOn = !liveHere ? pendingQuestion(lastAssistant) : null;
  const conversation = detail.data?.conversation ?? null;
  const canAsk = conversationId === null || (detail.data?.can_ask ?? false);
  const questions = messages.filter((message) => message.role === 'user').length + (liveHere ? 1 : 0);

  const send = useCallback(
    async (text: string, attachmentIds: number[] = [], replyTo: string | null = null): Promise<void> => {
      let id: number;
      try {
        id = await ensureConversation();
      } catch {
        return;
      }
      void ask({ conversationId: id, text, attachmentIds, replyTo });
    },
    [ask, ensureConversation]
  );

  // An answer still running when the page loaded (a reload, a second tab): read it again (4.11).
  const resumed = useRef<number | null>(null);
  useEffect(() => {
    const all = detail.data?.messages ?? [];
    const running = all.find((message) => message.role === 'assistant' && message.status === 'streaming');
    if (!running || live || conversationId === null || resumed.current === running.id) return;
    resumed.current = running.id;
    const index = all.indexOf(running);
    const question = [...all.slice(0, index)].reverse().find((message) => message.role === 'user');
    void resume(conversationId, question?.content ?? '', question?.id ?? 0, running.id);
  }, [detail.data?.messages, live, conversationId, resume]);

  // A chat that is gone (deleted elsewhere, not shared any more) goes back to the start.
  useEffect(() => {
    if (detail.isError) {
      toast.error(detail.error);
      navigate('/app/insight-ai', { replace: true });
    }
  }, [detail.isError, detail.error, navigate]);

  // Follow the answer as it streams, unless the member scrolled up to read.
  const thread = useRef<HTMLDivElement>(null);
  const stick = useRef(true);
  useLayoutEffect(() => {
    const element = thread.current;
    if (element && stick.current) element.scrollTop = element.scrollHeight;
  }, [liveHere, messages.length]);

  // The header shows the question at once while the first answer runs (3.7).
  const title =
    conversation && conversation.title !== NEW_TITLE
      ? conversation.title
      : (liveHere?.title ??
        liveHere?.question ??
        messages.find((message) => message.role === 'user')?.content ??
        conversation?.title ??
        'Ask AI');

  const sharedBy = conversation?.created_by?.name ?? 'its creator';
  const limit = conversation?.question_limit ?? MAX_QUESTIONS;
  // Someone else's shared chat names its creator (3.13); otherwise the server says why asking is off.
  const notice =
    setup !== null
      ? "Ask AI isn't set up yet, so no new questions can be asked. Past answers still open."
      : conversation && conversation.is_mine === false
        ? `Shared by ${sharedBy}. Only ${sharedBy} can ask questions in this chat.`
        : !canAsk
          ? (detail.data?.ask_blocked ?? "You can't ask questions in this chat.")
          : questions >= limit && !streaming
            ? 'This chat is long. Start a new chat to keep answers fast.'
            : null;

  const list = (
    <ConversationList
      selectedId={conversationId}
      creating={create.isPending}
      newChatOff={setup !== null}
      onNewChat={() => {
        setListOpen(false);
        create.mutate(undefined, { onSuccess: (next) => navigate(`/app/insight-ai/${next.id}`) });
      }}
      onDeleted={(id) => {
        if (id === conversationId) navigate('/app/insight-ai', { replace: true });
      }}
    />
  );

  const loadingChat = conversationId !== null && detail.isPending;
  const empty = !loadingChat && messages.length === 0 && !liveHere;

  return (
    <div className="flex min-h-0 flex-1">
      <aside className="hidden w-64 flex-none border-r border-gray-200 bg-gray-50 md:block" aria-label="Conversations">
        {list}
      </aside>
      <Dialog open={listOpen} onOpenChange={setListOpen}>
        <DialogContent title="Conversations" hideTitle width="max-w-[20rem]" className="h-[80dvh] overflow-hidden">
          <div className="min-h-0 flex-1 pt-10">{list}</div>
        </DialogContent>
      </Dialog>

      <section className="flex min-w-0 flex-1 flex-col bg-white">
        <ChatHeader
          conversation={conversation}
          title={conversationId === null ? 'Ask AI' : title}
          streaming={streaming}
          onOpenList={() => setListOpen(true)}
        />

        <div
          ref={thread}
          className="min-h-0 flex-1 overflow-y-auto"
          onScroll={(event) => {
            const element = event.currentTarget;
            stick.current = element.scrollHeight - element.scrollTop - element.clientHeight < 80;
          }}
        >
          {loadingChat ? (
            <div className="grid h-full place-items-center">
              <Spinner className="h-5 w-5 text-blue-600" />
            </div>
          ) : empty && setup !== null && conversationId === null ? (
            <NotConfigured detail={setup.detail} />
          ) : empty ? (
            <EmptyState
              conversation={conversation}
              disabled={!canAsk || create.isPending || setup !== null}
              onAsk={(text) => void send(text)}
            />
          ) : (
            <div className="mx-auto w-full max-w-[48rem] space-y-6 px-4 py-6">
              {messages.map((message, index) =>
                message.role === 'user' ? (
                  <Question key={message.id} text={message.content} attachments={message.attachments} />
                ) : (
                  <Answer
                    key={message.id}
                    answer={storedAnswer(message)}
                    canAct={canAsk}
                    isAdmin={isAdmin}
                    questionActive={waitingOn !== null && message === lastAssistant}
                    onChoose={(choice, toolUseId) => void send(choice, [], toolUseId)}
                    onRetry={() => {
                      const question = [...messages.slice(0, index)].reverse().find((item) => item.role === 'user');
                      if (question) void send(question.content);
                    }}
                  />
                )
              )}
              {liveHere && (
                <>
                  <Question text={liveHere.question} />
                  <Answer
                    answer={liveAnswer(liveHere)}
                    canAct={canAsk}
                    isAdmin={isAdmin}
                    questionActive={false}
                    onChoose={() => undefined}
                    onRetry={() => void send(liveHere.question)}
                  />
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex-none px-4 pt-2 pb-3">
          <Composer
            streaming={streaming}
            disabled={create.isPending}
            notice={notice}
            ensureConversation={ensureConversation}
            onStop={() => void stop()}
            onSend={(text, attachmentIds) => void send(text, attachmentIds, waitingOn?.toolUseId ?? null)}
          />
          <p className="mt-2 text-center text-xs text-gray-500">
            Ask AI reads only the data you can already see. Check the query behind any number you act on.
          </p>
        </div>
      </section>
    </div>
  );
}
