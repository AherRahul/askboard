/**
 * Story Deck slides (plan 05 3.10 and 4.14, built in plan 13 part E).
 *
 * A dashboard keeps its slides in `settings.story.slides`. A slide captures the page as it was when "+ Add Slide"
 * was pressed (the tab, the filter picks, the cross-filters and the what-if values) and adds a title and a
 * narrative for the audience. Presenting shows each slide's page full screen with its narrative as a caption.
 */
import { IPageState, pageFromView, viewStateOf } from './dashboards-logic';

export interface ISlide {
  id: string;
  title: string;
  /** null is the first ("Board") tab */
  tab: string | null;
  filters: Record<string, unknown>;
  cross_filters: unknown[];
  parameters: Record<string, unknown>;
  narrative: string;
}

export const MAX_SLIDES = 50;
export const SLIDE_TITLE_MAX = 80;
export const NARRATIVE_MAX = 2000;
export const NARRATIVE_PLACEHOLDER = 'What should the audience notice?';
export const EMPTY_STORY = 'This story has no slides. Use "+ Add Slide" to start a step-by-step walkthrough.';
export const TAB_REMOVED = "This slide's tab was removed.";

/** The slides of a document's settings, leaving out anything malformed (never throws). */
export function slidesOf(settings: Record<string, unknown> | null | undefined): ISlide[] {
  const story = settings?.story;
  const raw = story && typeof story === 'object' ? (story as Record<string, unknown>).slides : null;
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((s): s is Record<string, unknown> => !!s && typeof s === 'object' && typeof s.id === 'string' && !!s.id)
    .map((s) => {
      const page = pageFromView(s);
      return {
        id: s.id as string,
        title: typeof s.title === 'string' ? s.title : '',
        tab: page.tab,
        filters: page.state.filters,
        cross_filters: page.state.cross,
        parameters: page.state.params ?? {},
        narrative: typeof s.narrative === 'string' ? s.narrative : ''
      };
    });
}

/** The settings with these slides (the rest of `settings.story` is kept). */
export function withSlides(settings: Record<string, unknown>, slides: ISlide[]): Record<string, unknown> {
  const story = settings.story && typeof settings.story === 'object' ? (settings.story as Record<string, unknown>) : {};
  return { ...settings, story: { ...story, slides } };
}

/** 8 random letters and digits not used by another slide. */
export function newSlideId(taken: string[], random: () => number = Math.random): string {
  const chars = 'abcdefghijklmnopqrstuvwxyz0123456789';
  for (;;) {
    let id = '';
    for (let i = 0; i < 8; i++) id += chars[Math.floor(random() * chars.length)];
    if (!taken.includes(id)) return id;
  }
}

/** "+ Add Slide": the page as it is now, titled with the tab's name. */
export function captureSlide(state: IPageState, tab: string | null, tabName: string, taken: string[]): ISlide {
  const stored = viewStateOf(state, tab);
  return {
    id: newSlideId(taken),
    title: tabName.slice(0, SLIDE_TITLE_MAX),
    tab,
    filters: stored.filters as Record<string, unknown>,
    cross_filters: stored.cross_filters as unknown[],
    parameters: stored.parameters as Record<string, unknown>,
    narrative: ''
  };
}

/** The slide moved from one place to another (drag to reorder). */
export function moveSlide(slides: ISlide[], from: number, to: number): ISlide[] {
  if (from === to || from < 0 || from >= slides.length) return slides;
  const out = [...slides];
  const [moved] = out.splice(from, 1);
  out.splice(Math.max(0, Math.min(to, out.length)), 0, moved);
  return out;
}

/** A copy of the slide right after it, with its own id. */
export function duplicateSlide(slides: ISlide[], index: number): ISlide[] {
  const source = slides[index];
  if (!source || slides.length >= MAX_SLIDES) return slides;
  const copy = { ...source, id: newSlideId(slides.map((s) => s.id)) };
  return [...slides.slice(0, index + 1), copy, ...slides.slice(index + 1)];
}

/** The page a slide shows: a tab that was removed falls back to the first tab (4.14). */
export function slidePage(
  slide: ISlide,
  tabs: { key: string }[]
): { tab: string | null; state: IPageState; tabRemoved: boolean } {
  const page = pageFromView(slide as unknown as Record<string, unknown>);
  const tabRemoved = page.tab !== null && !tabs.some((t) => t.key === page.tab);
  return { tab: tabRemoved ? null : page.tab, state: page.state, tabRemoved };
}
