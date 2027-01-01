/**
 * The chat composer (plan 13, 3.2 "Composer", "Mentions popup", "Chart picker"; 7.2 item 3).
 *
 * A rounded box at the bottom: the growing text box (up to 6 lines, then it scrolls), then three icon buttons: "@"
 * (puts "@" at the caret and opens the mentions list), "#" (the chart picker; hidden while chart cards are off) and
 * send (teal; pale and disabled while there is nothing to send). Under it the hint line.
 *
 * - Enter sends, Shift+Enter adds a line. Up in an empty box edits the member's last message. Esc closes a popup.
 * - Past 4,000 characters send is disabled and a red counter "4,012 / 4,000" shows.
 * - Typing "@" opens the mentions list above the box (`GET /chat/mention-candidates`): avatar, name, email, and a
 *   last row "@all - Notify everyone in this channel" when the server offers it. Arrows move, Enter or Tab picks.
 * - Picked names go out as tokens (`<@18>`, `<!all>`, 4.3).
 */
import clsx from 'clsx';
import { AtSign, Hash, SendHorizontal } from 'lucide-react';
import { ChangeEvent, KeyboardEvent, ReactElement, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useDebounced } from '../../shared/utils/use-debounced';
import { useMentionCandidates } from './chat-api';
import {
  applyMention,
  chartTrigger,
  composerHint,
  encodeMentions,
  IMentionTrigger,
  IPicked,
  lengthCounter,
  MAX_MESSAGE,
  mentionTrigger
} from './chat-logic';
import { Avatar } from './chat-parts';
import type { IChartCard } from './chat-types';
import { DraftChartCard } from './chart-card';
import ChartPicker, { IPickedChart } from './chart-picker';

const MAX_LINES_REM = 9; // six lines of 1.5rem

type MentionRow =
  { kind: 'person'; id: number; name: string; email: string; initials: string } | { kind: 'all'; count: number };

export interface IComposerProps {
  placeholder: string;
  /** The conversation mentions are looked up in (null: a dashboard's comments before the first one). */
  conversationId: number | null;
  chartCards: boolean;
  /** The dashboard the composer sits on (its Comments panel), so a picked card keeps the member's filters. */
  currentDashboard?: { dashboardId: number; filters: Record<string, unknown> } | null;
  onSend: (text: string, card: IChartCard | null) => void;
  /** Up in an empty box: edit the member's last message (3.2 keyboard). */
  onEditLast?: () => void;
  autoFocus?: boolean;
}

export default function Composer({
  placeholder,
  conversationId,
  chartCards,
  currentDashboard,
  onSend,
  onEditLast,
  autoFocus = false
}: IComposerProps): ReactElement {
  const [text, setText] = useState('');
  const [caret, setCaret] = useState(0);
  const [picked, setPicked] = useState<IPicked[]>([]);
  const [allPicked, setAllPicked] = useState(false);
  const [card, setCard] = useState<IPickedChart | null>(null);
  const [trigger, setTrigger] = useState<IMentionTrigger | null>(null);
  const [highlight, setHighlight] = useState(0);
  const [picker, setPicker] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const pendingCaret = useRef<number | null>(null);

  const query = useDebounced(trigger?.query ?? '', 120);
  const candidates = useMentionCandidates(query, conversationId, trigger !== null);

  // A new conversation starts with an empty box.
  useEffect(() => {
    setText('');
    setPicked([]);
    setAllPicked(false);
    setCard(null);
    setTrigger(null);
    setPicker(false);
    if (autoFocus) box.current?.focus();
  }, [conversationId, autoFocus]);

  // The box grows with its text up to six lines.
  useLayoutEffect(() => {
    const element = box.current;
    if (!element) return;
    element.style.height = 'auto';
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    element.style.height = `${Math.min(element.scrollHeight, MAX_LINES_REM * rem)}px`;
    if (pendingCaret.current !== null) {
      element.setSelectionRange(pendingCaret.current, pendingCaret.current);
      pendingCaret.current = null;
    }
  }, [text]);

  const rows: MentionRow[] = trigger
    ? [
        ...(candidates.data?.people ?? []).map((person) => ({ kind: 'person' as const, ...person })),
        ...(candidates.data?.all && 'all'.startsWith(trigger.query.toLowerCase())
          ? [{ kind: 'all' as const, count: candidates.data.all.count }]
          : [])
      ]
    : [];
  const popupOpen = trigger !== null && rows.length > 0;
  const safeHighlight = Math.min(highlight, Math.max(rows.length - 1, 0));

  // A query that found nobody after a space ("@Priya and") isn't a mention any more: close.
  useEffect(() => {
    if (trigger && candidates.data && rows.length === 0 && /\s/.test(trigger.query) && !candidates.isFetching)
      setTrigger(null);
  }, [trigger, candidates.data, candidates.isFetching, rows.length]);

  const tooLong = text.length > MAX_MESSAGE;
  const counter = lengthCounter(text.length);
  const canSend = !tooLong && (text.trim().length > 0 || card !== null);

  const update = (next: string, nextCaret: number): void => {
    setText(next);
    setCaret(nextCaret);
    const found = mentionTrigger(next, nextCaret);
    setTrigger(found);
    if (found?.query !== trigger?.query) setHighlight(0);
  };

  const onChange = (event: ChangeEvent<HTMLTextAreaElement>): void => {
    const next = event.target.value;
    const at = event.target.selectionStart ?? next.length;
    update(next, at);
    // "#" typed at the start of a word opens the chart picker (the "#" goes when a chart is picked).
    if (chartCards && next.length > text.length && chartTrigger(next, at)) setPicker(true);
  };

  const pickRow = (row: MentionRow): void => {
    if (!trigger) return;
    const label = row.kind === 'all' ? 'all' : row.name;
    const result = applyMention(text, trigger, caret, label);
    if (row.kind === 'all') setAllPicked(true);
    else
      setPicked((before) =>
        before.some((p) => p.id === row.id) ? before : [...before, { id: row.id, name: row.name }]
      );
    pendingCaret.current = result.caret;
    setText(result.text);
    setCaret(result.caret);
    setTrigger(null);
    box.current?.focus();
  };

  const insertAt = (): void => {
    const element = box.current;
    const at = element?.selectionStart ?? text.length;
    const before = text.slice(0, at);
    const insert = before && !/\s$/.test(before) ? ' @' : '@';
    const next = `${before}${insert}${text.slice(at)}`;
    pendingCaret.current = at + insert.length;
    update(next, at + insert.length);
    element?.focus();
  };

  const onPickChart = (chart: IPickedChart): void => {
    // A "#" typed to open the picker goes away.
    const at = box.current?.selectionStart ?? caret;
    if (at > 0 && text[at - 1] === '#' && chartTrigger(text, at)) {
      const next = text.slice(0, at - 1) + text.slice(at);
      pendingCaret.current = at - 1;
      setText(next);
    }
    setCard(chart);
    setPicker(false);
    box.current?.focus();
  };

  const send = (): void => {
    if (!canSend) return;
    onSend(encodeMentions(text.trim(), picked, allPicked), card?.card ?? null);
    setText('');
    setPicked([]);
    setAllPicked(false);
    setCard(null);
    setTrigger(null);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>): void => {
    if (event.nativeEvent.isComposing) return;
    if (popupOpen) {
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        const step = event.key === 'ArrowDown' ? 1 : -1;
        setHighlight((safeHighlight + step + rows.length) % rows.length);
        return;
      }
      if (event.key === 'Enter' || event.key === 'Tab') {
        event.preventDefault();
        pickRow(rows[safeHighlight]);
        return;
      }
    }
    if (event.key === 'Escape' && (trigger || picker)) {
      event.preventDefault();
      event.stopPropagation();
      setTrigger(null);
      setPicker(false);
      return;
    }
    if (event.key === 'ArrowUp' && text === '' && !card && onEditLast) {
      event.preventDefault();
      onEditLast();
      return;
    }
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  };

  const iconButton =
    'grid h-8 w-8 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900';

  return (
    <div className="flex-none px-3 pt-2 pb-2 sm:px-4">
      <div className="relative">
        {popupOpen && (
          <ul
            role="listbox"
            aria-label="People to mention"
            className="absolute right-0 bottom-full left-0 z-20 mb-2 max-h-[18rem] overflow-y-auto rounded-xl border border-gray-200 bg-white p-1 shadow-lg sm:right-auto sm:w-[22rem]"
          >
            {rows.map((row, index) => (
              <li key={row.kind === 'all' ? 'all' : row.id}>
                <button
                  type="button"
                  role="option"
                  aria-selected={index === safeHighlight}
                  onMouseDown={(event) => event.preventDefault()}
                  onMouseMove={() => setHighlight(index)}
                  onClick={() => pickRow(row)}
                  className={clsx(
                    'flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-sm',
                    index === safeHighlight ? 'bg-highlight/40' : 'hover:bg-gray-50'
                  )}
                >
                  {row.kind === 'all' ? (
                    <>
                      <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-amber-100 text-amber-700">
                        <AtSign className="h-4 w-4" aria-hidden />
                      </span>
                      <span className="min-w-0 truncate font-semibold text-gray-900">
                        @all <span className="font-normal text-gray-500">- Notify everyone in this channel</span>
                      </span>
                    </>
                  ) : (
                    <>
                      <Avatar initials={row.initials} size="sm" className="h-7 w-7" />
                      <span className="min-w-0 truncate font-semibold text-gray-900">{row.name}</span>
                      <span className="min-w-0 truncate text-xs text-gray-500">{row.email}</span>
                    </>
                  )}
                </button>
              </li>
            ))}
          </ul>
        )}
        {picker && chartCards && (
          <ChartPicker current={currentDashboard} onPick={onPickChart} onClose={() => setPicker(false)} />
        )}

        <div className="rounded-xl border border-gray-200 bg-white px-3 py-2 shadow-xs focus-within:border-blue-600 focus-within:ring-3 focus-within:ring-blue-600/15">
          {card && (
            <div className="mb-2">
              <DraftChartCard card={card.card} dashboardName={card.dashboardName} onRemove={() => setCard(null)} />
            </div>
          )}
          <div className="flex items-end gap-1.5">
            <textarea
              ref={box}
              rows={1}
              value={text}
              onChange={onChange}
              onKeyDown={onKeyDown}
              onSelect={(event) => setCaret(event.currentTarget.selectionStart ?? 0)}
              onBlur={() => window.setTimeout(() => setTrigger(null), 150)}
              placeholder={placeholder}
              aria-label={placeholder}
              aria-invalid={tooLong || undefined}
              className="max-h-[9rem] min-h-8 min-w-0 flex-1 resize-none !border-0 !bg-transparent !px-0 !py-1 text-sm leading-6 !shadow-none !ring-0"
            />
            <button type="button" onClick={insertAt} aria-label="Mention someone" className={iconButton}>
              <AtSign className="h-[1.125rem] w-[1.125rem]" aria-hidden />
            </button>
            {chartCards && (
              <button
                type="button"
                onClick={() => setPicker((open) => !open)}
                aria-label="Add a board chart"
                aria-expanded={picker}
                className={iconButton}
              >
                <Hash className="h-[1.125rem] w-[1.125rem]" aria-hidden />
              </button>
            )}
            <button
              type="button"
              onClick={send}
              disabled={!canSend}
              aria-label="Send"
              className="grid h-8 w-8 flex-none place-items-center rounded-md bg-blue-600 text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-600/40"
            >
              <SendHorizontal className="h-4 w-4" aria-hidden />
            </button>
          </div>
        </div>
      </div>
      <div className="mt-1.5 flex items-start justify-between gap-3 px-1">
        <p className="hidden text-xs text-gray-500 sm:block">{composerHint(chartCards)}</p>
        {counter && (
          <p role="status" className="ml-auto flex-none text-xs font-semibold text-red-600">
            {counter}
          </p>
        )}
      </div>
    </div>
  );
}
