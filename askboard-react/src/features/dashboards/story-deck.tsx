/**
 * The Story Deck (plan 05 3.10 and 4.14, built in plan 13 part E).
 *
 * - `StoryDeckRow`: the ribbon row. In the editor: "+ Add Slide" (captures the canvas's tab, filters,
 *   cross-filters and what-if values, titled with the tab's name), then the slides as cards in a strip that
 *   scrolls sideways: a title, the tab, the narrative ("What should the audience notice?", up to 2,000
 *   characters), drag to reorder, and a menu to move, duplicate or delete. Clicking a card shows its page on the
 *   canvas. In view mode the cards are read-only. "Present" plays the deck from the first slide.
 * - `StoryPresenter`: full screen, a slide at a time with its narrative as a caption; Left / Right / Space move,
 *   Esc leaves. Each slide keeps its own filters while presenting, and the viewer's page is untouched, so
 *   leaving restores what they had.
 */
import clsx from 'clsx';
import { GripVertical, MoreHorizontal, Play, Plus } from 'lucide-react';
import { CSSProperties, ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger, Tooltip } from '../../shared/ui/overlays';
import type { IPageState } from './dashboards-logic';
import {
  duplicateSlide,
  EMPTY_STORY,
  ISlide,
  MAX_SLIDES,
  moveSlide,
  NARRATIVE_MAX,
  NARRATIVE_PLACEHOLDER,
  SLIDE_TITLE_MAX,
  slidePage,
  TAB_REMOVED
} from './story-logic';
import { FIRST_TAB, IPresentPage, Presentation } from './view-parts';

interface ITab {
  key: string;
  name: string;
}

function tabNameOf(tab: string | null, tabs: ITab[]): string {
  return tab === null ? FIRST_TAB : (tabs.find((t) => t.key === tab)?.name ?? FIRST_TAB);
}

function SlideCard({
  slide,
  index,
  count,
  tabs,
  editable,
  active,
  onOpen,
  onChange,
  onMove,
  onDuplicate,
  onDelete,
  canDuplicate,
  dragging
}: {
  slide: ISlide;
  index: number;
  count: number;
  tabs: ITab[];
  editable: boolean;
  active: boolean;
  onOpen: () => void;
  onChange: (next: ISlide, group: string) => void;
  onMove: (to: number) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  canDuplicate: boolean;
  dragging: { from: number | null; set: (from: number | null) => void };
}): ReactElement {
  const page = slidePage(slide, tabs);
  const [over, setOver] = useState(false);
  return (
    <li
      className={clsx(
        'flex w-[16rem] flex-none flex-col gap-1.5 rounded-lg border bg-white p-2.5 transition-colors',
        active ? 'border-[var(--dash-accent)]' : 'border-[var(--dash-border)]',
        over && 'ring-2 ring-[var(--dash-accent)]'
      )}
      draggable={editable}
      onDragStart={(event) => {
        dragging.set(index);
        event.dataTransfer.effectAllowed = 'move';
        event.dataTransfer.setData('text/plain', slide.id);
      }}
      onDragEnd={() => dragging.set(null)}
      onDragOver={(event) => {
        if (dragging.from === null) return;
        event.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(event) => {
        event.preventDefault();
        setOver(false);
        if (dragging.from !== null && dragging.from !== index) onMove(index);
        dragging.set(null);
      }}
    >
      <div className="flex items-center gap-1.5">
        {editable && <GripVertical className="h-4 w-4 flex-none cursor-grab text-gray-400" aria-hidden />}
        <span className="grid h-5 min-w-5 flex-none place-items-center rounded-full bg-[var(--dash-accent-soft)] px-1 text-[0.6875rem] font-bold text-[var(--dash-accent-ink)]">
          {index + 1}
        </span>
        {editable ? (
          <input
            value={slide.title}
            maxLength={SLIDE_TITLE_MAX}
            placeholder="Untitled slide"
            aria-label={`Title of slide ${index + 1}`}
            onChange={(event) => onChange({ ...slide, title: event.target.value }, `slide-title-${slide.id}`)}
            className="h-7 min-w-0 flex-1 rounded border border-transparent px-1 text-sm font-semibold text-gray-900 hover:border-gray-200 focus:border-blue-600"
          />
        ) : (
          <button
            type="button"
            onClick={onOpen}
            className="min-w-0 flex-1 truncate text-left text-sm font-semibold text-gray-900 hover:underline"
          >
            {slide.title || 'Untitled slide'}
          </button>
        )}
        {editable && (
          <Menu>
            <MenuTrigger asChild>
              <button
                type="button"
                aria-label={`Options for slide ${index + 1}`}
                className="grid h-6 w-6 flex-none place-items-center rounded text-gray-500 hover:bg-gray-100"
              >
                <MoreHorizontal className="h-4 w-4" aria-hidden />
              </button>
            </MenuTrigger>
            <MenuContent align="end">
              <MenuItem onSelect={onOpen}>Show on canvas</MenuItem>
              {index > 0 && <MenuItem onSelect={() => onMove(index - 1)}>Move left</MenuItem>}
              {index < count - 1 && <MenuItem onSelect={() => onMove(index + 1)}>Move right</MenuItem>}
              {canDuplicate && <MenuItem onSelect={onDuplicate}>Duplicate</MenuItem>}
              <MenuSeparator />
              <MenuItem danger onSelect={onDelete}>
                Delete
              </MenuItem>
            </MenuContent>
          </Menu>
        )}
      </div>
      <button
        type="button"
        onClick={onOpen}
        className="truncate text-left text-xs text-[var(--dash-muted)] hover:text-[var(--dash-ink)] hover:underline"
      >
        {editable && page.tabRemoved ? (
          <span className="text-amber-700">{TAB_REMOVED}</span>
        ) : (
          <>Tab: {tabNameOf(page.tab, tabs)}</>
        )}
      </button>
      {editable ? (
        <>
          <textarea
            value={slide.narrative}
            maxLength={NARRATIVE_MAX}
            rows={3}
            placeholder={NARRATIVE_PLACEHOLDER}
            aria-label={`Narrative of slide ${index + 1}`}
            onChange={(event) => onChange({ ...slide, narrative: event.target.value }, `slide-text-${slide.id}`)}
            className="w-full resize-none rounded border border-gray-200 px-2 py-1 text-xs text-gray-800"
          />
          {slide.narrative.length > NARRATIVE_MAX - 200 && (
            <span className="text-right text-[0.6875rem] text-gray-500 tabular-nums">
              {slide.narrative.length.toLocaleString()} / {NARRATIVE_MAX.toLocaleString()}
            </span>
          )}
        </>
      ) : (
        slide.narrative && <p className="line-clamp-3 text-xs text-gray-700">{slide.narrative}</p>
      )}
    </li>
  );
}

export function StoryDeckRow({
  slides,
  tabs,
  editable,
  activeId,
  onAdd,
  onChange,
  onOpen,
  onPresent,
  presentBlocked
}: {
  slides: ISlide[];
  tabs: ITab[];
  editable: boolean;
  activeId?: string | null;
  /** the editor's "+ Add Slide" */
  onAdd?: () => void;
  onChange?: (next: ISlide[], group?: string) => void;
  /** show the slide's page (the canvas in the editor, the page in view mode) */
  onOpen: (slide: ISlide) => void;
  onPresent: () => void;
  /** why "Present" can't run now (the editor's unsaved changes) */
  presentBlocked?: string;
}): ReactElement {
  const [from, setFrom] = useState<number | null>(null);
  const full = slides.length >= MAX_SLIDES;
  const change = (next: ISlide[], group?: string): void => onChange?.(next, group);

  const present = (
    <Button size="sm" disabled={slides.length === 0 || !!presentBlocked} onClick={onPresent}>
      <Play className="h-4 w-4" aria-hidden />
      Present
    </Button>
  );

  return (
    <div className="flex items-start gap-3">
      {editable && (
        <Tooltip
          label={full ? `A story can have up to ${MAX_SLIDES} slides.` : 'Captures the tab, filters and what-if values'}
        >
          <span className="inline-flex flex-none">
            <Button size="sm" variant="outline" disabled={full} onClick={onAdd}>
              <Plus className="h-4 w-4" aria-hidden />
              Add Slide
            </Button>
          </span>
        </Tooltip>
      )}
      {slides.length === 0 ? (
        <p className="flex-1 self-center text-[0.8125rem] text-[var(--dash-muted)] italic">{EMPTY_STORY}</p>
      ) : (
        <ol className="no-scrollbar flex min-w-0 flex-1 gap-2.5 overflow-x-auto pb-1" aria-label="Story slides">
          {slides.map((slide, index) => (
            <SlideCard
              key={slide.id}
              slide={slide}
              index={index}
              count={slides.length}
              tabs={tabs}
              editable={editable}
              active={slide.id === activeId}
              onOpen={() => onOpen(slide)}
              onChange={(next, group) =>
                change(
                  slides.map((s) => (s.id === slide.id ? next : s)),
                  group
                )
              }
              onMove={(to) => change(moveSlide(slides, index, to))}
              onDuplicate={() => change(duplicateSlide(slides, index))}
              onDelete={() => change(slides.filter((s) => s.id !== slide.id))}
              canDuplicate={!full}
              dragging={{ from, set: setFrom }}
            />
          ))}
        </ol>
      )}
      {slides.length > 0 &&
        (presentBlocked ? (
          <Tooltip label={presentBlocked}>
            <span className="inline-flex flex-none">{present}</span>
          </Tooltip>
        ) : (
          <span className="inline-flex flex-none">{present}</span>
        ))}
    </div>
  );
}

/** The story, full screen. `render` draws one page with its own state (the board of the view or public page). */
export function StoryPresenter({
  slides,
  tabs,
  style,
  start = 0,
  onClose,
  render
}: {
  slides: ISlide[];
  tabs: ITab[];
  style?: CSSProperties;
  start?: number;
  onClose: () => void;
  render: (tab: string | null, state: IPageState, onState: (next: IPageState) => void) => ReactNode;
}): ReactElement {
  // Changes made while presenting (a cross-filter click) stay on that slide and end with the presentation.
  const [states, setStates] = useState<Record<string, IPageState>>({});
  const pages: IPresentPage[] = slides.map((slide) => {
    const page = slidePage(slide, tabs);
    return {
      key: page.tab,
      id: slide.id,
      name: slide.title || tabNameOf(page.tab, tabs),
      caption: slide.narrative || undefined
    };
  });
  return (
    <Presentation
      label="Story presentation"
      pages={pages}
      start={start}
      style={style}
      onClose={onClose}
      render={(page) => {
        const slide = slides.find((s) => s.id === page.id);
        if (!slide) return null;
        const state = states[slide.id] ?? slidePage(slide, tabs).state;
        return render(page.key, state, (next) => setStates((current) => ({ ...current, [slide.id]: next })));
      }}
    />
  );
}
