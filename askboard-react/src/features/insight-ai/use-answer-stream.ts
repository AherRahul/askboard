/**
 * The answer that is streaming now (plan 08, 3.7 and 4.11). `ask` POSTs the question and reads the reply's
 * text/event-stream with a fetch reader (EventSource can't POST); `resume` reads a running answer again after a
 * reload, from GET /ai/messages/{id}/events. Each event goes through `applyEvent`, and the page draws the live
 * answer until the stored message replaces it.
 *
 * "Stop" asks the server to end the answer; the stream then ends with `done` "stopped". If the stream breaks
 * before `done` or `error`, the answer ends with "Connection lost. The answer may be incomplete."
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, errorOf, sessionRequest } from '../../shared/api/client';
import { askPath, resumePath, stopMessage } from './insight-ai-api';
import { applyEvent, ILiveAnswer, SseParser, startAnswer } from './insight-ai-logic';

export interface IAskInput {
  conversationId: number;
  text: string;
  attachmentIds?: number[];
  /** The `ask_user` card being answered: its tool_use_id (6.4). */
  replyTo?: string | null;
}

async function readEvents(
  response: Response,
  start: ILiveAnswer,
  onChange: (state: ILiveAnswer) => void
): Promise<ILiveAnswer> {
  let state = start;
  if (!response.body) return { ...state, status: 'error', error: { code: 'connection_lost', message: '' } };
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = new SseParser();
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const events = parser.push(decoder.decode(value, { stream: true }));
    if (events.length === 0) continue;
    for (const event of events) state = applyEvent(state, event);
    onChange(state);
  }
  // The stream closed without saying how the answer ended.
  if (state.status === 'streaming')
    state = { ...state, status: 'error', error: { code: 'connection_lost', message: '' } };
  return state;
}

export function useAnswerStream(onFinished: (state: ILiveAnswer, conversationId: number) => Promise<void> | void) {
  const [live, setLive] = useState<ILiveAnswer | null>(null);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const controller = useRef<AbortController | null>(null);
  const finished = useRef(onFinished);
  finished.current = onFinished;

  // Leaving the page stops reading (the answer itself keeps running on the server and can be resumed).
  useEffect(() => () => controller.current?.abort(), []);

  const run = useCallback(
    async (id: number, start: ILiveAnswer, open: (signal: AbortSignal) => Promise<Response>): Promise<void> => {
      controller.current?.abort();
      const abort = new AbortController();
      controller.current = abort;
      setConversationId(id);
      setLive(start);
      let state = start;
      try {
        const response = await open(abort.signal);
        if (!response.ok) {
          const error = await errorOf(response);
          state = { ...state, status: 'error', error: { code: error.code, message: error.message } };
        } else {
          state = await readEvents(response, state, (next) => {
            if (!abort.signal.aborted) setLive(next);
          });
        }
      } catch (error) {
        if (abort.signal.aborted) return;
        const code = error instanceof ApiError && error.code !== 'network_error' ? error.code : 'connection_lost';
        const message = error instanceof ApiError ? error.message : '';
        state = { ...state, status: 'error', error: { code, message } };
      }
      if (abort.signal.aborted) return;
      setLive(state);
      await finished.current(state, id);
      // The stored message has been read again: it replaces the live one.
      if (controller.current === abort) {
        controller.current = null;
        setLive(null);
        setConversationId(null);
      }
    },
    []
  );

  const ask = useCallback(
    (input: IAskInput): Promise<void> =>
      run(input.conversationId, startAnswer(input.text), (signal) =>
        sessionRequest(askPath(input.conversationId), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
          body: JSON.stringify({
            text: input.text,
            attachment_ids: input.attachmentIds ?? [],
            ...(input.replyTo ? { reply_to: input.replyTo } : {})
          }),
          signal
        })
      ),
    [run]
  );

  /** Read an answer that was still running when the page loaded. */
  const resume = useCallback(
    (id: number, question: string, userMessageId: number, assistantMessageId: number): Promise<void> => {
      const start: ILiveAnswer = { ...startAnswer(question), userMessageId, assistantMessageId };
      return run(id, start, (signal) =>
        sessionRequest(resumePath(assistantMessageId, null), { headers: { Accept: 'text/event-stream' }, signal })
      );
    },
    [run]
  );

  const stop = useCallback(async (): Promise<void> => {
    const id = live?.assistantMessageId;
    if (id) {
      try {
        await stopMessage(id);
        return;
      } catch {
        // Already finished, or the stop didn't reach the server: stop reading here instead.
      }
    }
    controller.current?.abort();
    controller.current = null;
    if (live && conversationId !== null) await finished.current({ ...live, status: 'stopped' }, conversationId);
    setLive(null);
    setConversationId(null);
  }, [live, conversationId]);

  return { live, liveConversationId: conversationId, ask, resume, stop };
}
