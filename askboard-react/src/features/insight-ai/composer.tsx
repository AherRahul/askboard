/**
 * The composer (plan 08, 3.6): a rounded box about 770 px wide with the paper clip at the left, the growing text
 * box ("Ask about your data...", up to six lines, then it scrolls) and the round send button at the right. Enter
 * sends and Shift+Enter adds a line. While an answer streams the send button becomes the stop button, and the
 * text stays editable.
 *
 * Attached files show as chips above the text, each with its size, a thin upload bar and an "x". They upload as
 * soon as they are picked (a chat is created first if there is none), and Send waits until they have.
 */
import clsx from 'clsx';
import { FileText, Image as ImageIcon, Paperclip, SendHorizontal, Square, X } from 'lucide-react';
import { ChangeEvent, KeyboardEvent, ReactElement, useEffect, useRef, useState } from 'react';
import { Tooltip } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { deleteAttachment, uploadAttachment } from './insight-ai-api';
import { COUNTER_FROM, fileProblem, fileSize, isImage, MAX_QUESTION } from './insight-ai-logic';
import type { IAiAttachment } from './insight-ai-types';

interface IChip {
  key: string;
  file: File;
  progress: number;
  attachment: IAiAttachment | null;
  preview: string | null;
}

const MAX_HEIGHT_REM = 9; // six lines of 1.5rem

function release(chip: IChip): void {
  if (chip.preview) URL.revokeObjectURL(chip.preview);
}

export default function Composer({
  streaming,
  disabled = false,
  notice,
  onSend,
  onStop,
  ensureConversation
}: {
  streaming: boolean;
  disabled?: boolean;
  /** A line in place of the box (a long chat, a shared chat's reader). */
  notice?: string | null;
  onSend: (text: string, attachmentIds: number[]) => void;
  onStop: () => void;
  /** The chat files are attached to, created if needed. */
  ensureConversation: () => Promise<number>;
}): ReactElement {
  const [text, setText] = useState('');
  const [chips, setChips] = useState<IChip[]>([]);
  const box = useRef<HTMLTextAreaElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  // The box grows with its text up to six lines.
  useEffect(() => {
    const element = box.current;
    if (!element) return;
    element.style.height = 'auto';
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT_REM * rem)}px`;
  }, [text]);

  // Image thumbnails are object URLs: freed when their chip goes, and when the page does.
  const latest = useRef(chips);
  latest.current = chips;
  useEffect(() => () => latest.current.forEach(release), []);

  const uploading = chips.some((chip) => chip.attachment === null);
  const ready = chips.filter((chip) => chip.attachment !== null);
  const tooLong = text.length > MAX_QUESTION;
  const canSend = !disabled && !streaming && !uploading && !tooLong && (text.trim().length > 0 || ready.length > 0);

  const send = (): void => {
    if (!canSend) return;
    onSend(
      text.trim(),
      ready.map((chip) => chip.attachment!.id)
    );
    setText('');
    chips.forEach(release);
    setChips([]);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>): void => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send();
    }
  };

  const update = (key: string, change: Partial<IChip>): void =>
    setChips((current) => current.map((chip) => (chip.key === key ? { ...chip, ...change } : chip)));

  const pick = async (event: ChangeEvent<HTMLInputElement>): Promise<void> => {
    const files = Array.from(event.target.files ?? []);
    event.target.value = '';
    if (files.length === 0) return;
    let count = chips.length;
    const accepted: IChip[] = [];
    for (const file of files) {
      const problem = fileProblem(file, count);
      if (problem) {
        toast.error(problem);
        continue;
      }
      count += 1;
      accepted.push({
        key: `${file.name}-${file.size}-${Math.random().toString(36).slice(2)}`,
        file,
        progress: 0,
        attachment: null,
        preview: isImage(file.name) ? URL.createObjectURL(file) : null
      });
    }
    if (accepted.length === 0) return;
    setChips((current) => [...current, ...accepted]);
    let conversationId: number;
    try {
      conversationId = await ensureConversation();
    } catch (error) {
      toast.error(error);
      setChips((current) => current.filter((chip) => !accepted.includes(chip)));
      return;
    }
    await Promise.all(
      accepted.map(async (chip) => {
        try {
          const attachment = await uploadAttachment(conversationId, chip.file, (progress) =>
            update(chip.key, { progress })
          );
          update(chip.key, { attachment, progress: 1 });
        } catch (error) {
          toast.error(error);
          setChips((current) => current.filter((item) => item.key !== chip.key));
        }
      })
    );
  };

  const remove = (chip: IChip): void => {
    release(chip);
    setChips((current) => current.filter((item) => item.key !== chip.key));
    if (chip.attachment) void deleteAttachment(chip.attachment.id).catch(() => undefined);
  };

  if (notice) {
    return (
      <p className="mx-auto w-full max-w-[48rem] rounded-2xl border border-gray-200 bg-gray-50 px-4 py-3 text-center text-sm text-gray-600">
        {notice}
      </p>
    );
  }

  return (
    <div className="mx-auto w-full max-w-[48rem] rounded-2xl border border-gray-200 bg-white shadow-sm focus-within:border-blue-600/60">
      {chips.length > 0 && (
        <ul className="flex flex-wrap gap-2 px-3 pt-3" aria-label="Attached files">
          {chips.map((chip) => (
            <li
              key={chip.key}
              className="relative flex max-w-[15rem] min-w-0 items-center gap-2 overflow-hidden rounded-lg border border-gray-200 bg-gray-50 py-1.5 pr-1.5 pl-2"
            >
              {chip.preview ? (
                <img src={chip.preview} alt="" className="h-10 w-10 flex-none rounded object-cover" />
              ) : isImage(chip.file.name) ? (
                <ImageIcon className="h-4 w-4 flex-none text-gray-500" aria-hidden />
              ) : (
                <FileText className="h-4 w-4 flex-none text-gray-500" aria-hidden />
              )}
              <span className="min-w-0">
                <span className="block truncate text-[0.8125rem] font-medium text-gray-900">{chip.file.name}</span>
                <span className="block text-[0.6875rem] text-gray-500">{fileSize(chip.file.size)}</span>
              </span>
              <button
                type="button"
                onClick={() => remove(chip)}
                aria-label={`Remove ${chip.file.name}`}
                className="grid h-6 w-6 flex-none place-items-center rounded text-gray-500 hover:bg-gray-200 hover:text-gray-900"
              >
                <X className="h-3.5 w-3.5" aria-hidden />
              </button>
              {chip.attachment === null && (
                <span
                  className="absolute bottom-0 left-0 h-0.5 bg-blue-600 transition-[width]"
                  style={{ width: `${Math.round(chip.progress * 100)}%` }}
                  aria-hidden
                />
              )}
            </li>
          ))}
        </ul>
      )}

      <div className="flex items-end gap-2 p-2">
        <Tooltip label="Attach files" side="top">
          <button
            type="button"
            onClick={() => picker.current?.click()}
            disabled={disabled}
            aria-label="Attach files"
            className="grid h-9 w-9 flex-none place-items-center rounded-full text-gray-500 hover:bg-gray-100 hover:text-gray-900 disabled:opacity-50"
          >
            <Paperclip className="h-4.5 w-4.5" aria-hidden />
          </button>
        </Tooltip>
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          accept=".png,.jpg,.jpeg,.gif,.webp,.csv,.tsv,.txt,.md,.markdown,.json,.ndjson,.jsonl,.sql,.log,.yaml,.yml,.xml,.xlsx,.xls"
          onChange={(event) => void pick(event)}
        />
        <textarea
          ref={box}
          rows={1}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
          placeholder="Ask about your data..."
          aria-label="Ask about your data"
          className="max-h-36 min-h-9 flex-1 resize-none !border-0 bg-transparent px-1 py-1.5 text-[0.9375rem] leading-6 text-gray-900 !shadow-none !ring-0 outline-none placeholder:text-gray-500"
        />
        {streaming ? (
          <button
            type="button"
            onClick={onStop}
            aria-label="Stop"
            className="grid h-9 w-9 flex-none place-items-center rounded-full border-2 border-blue-600 text-blue-600 hover:bg-blue-50"
          >
            <Square className="h-3 w-3 fill-current" aria-hidden />
          </button>
        ) : (
          <button
            type="button"
            onClick={send}
            disabled={!canSend}
            aria-label="Send"
            className={clsx(
              'grid h-9 w-9 flex-none place-items-center rounded-full text-white transition-colors',
              canSend ? 'bg-blue-600 hover:bg-blue-700' : 'cursor-not-allowed bg-blue-300'
            )}
          >
            <SendHorizontal className="h-4 w-4" aria-hidden />
          </button>
        )}
      </div>
      {text.length >= COUNTER_FROM && (
        <p className={clsx('px-4 pb-2 text-right text-xs', tooLong ? 'text-red-600' : 'text-gray-500')}>
          {text.length.toLocaleString('en-US')} / {MAX_QUESTION.toLocaleString('en-US')}
        </p>
      )}
    </div>
  );
}
