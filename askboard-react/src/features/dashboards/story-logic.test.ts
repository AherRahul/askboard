import { describe, expect, it } from 'vitest';
import {
  captureSlide,
  duplicateSlide,
  ISlide,
  MAX_SLIDES,
  moveSlide,
  newSlideId,
  slidePage,
  slidesOf,
  withSlides
} from './story-logic';

const slide = (id: string, extra: Partial<ISlide> = {}): ISlide => ({
  id,
  title: id,
  tab: null,
  filters: {},
  cross_filters: [],
  parameters: {},
  narrative: '',
  ...extra
});

describe('story slides', () => {
  it('captures the page as it is', () => {
    const state = { filters: { region: ['Europe'] }, cross: [], params: { discount: 0.2 } };
    const captured = captureSlide(state, 't1', 'Regions', []);
    expect(captured).toMatchObject({
      title: 'Regions',
      tab: 't1',
      filters: { region: ['Europe'] },
      parameters: { discount: 0.2 },
      narrative: ''
    });
    expect(captured.id).toMatch(/^[a-z0-9]{8}$/);
  });

  it('reads and writes settings.story, keeping its other fields', () => {
    const settings = { theme: 'ocean', story: { autoplay: false, slides: [slide('a'), { title: 'no id' }] } };
    expect(slidesOf(settings).map((s) => s.id)).toEqual(['a']);
    const next = withSlides(settings, [slide('b')]);
    expect(next).toMatchObject({ theme: 'ocean', story: { autoplay: false } });
    expect(slidesOf(next).map((s) => s.id)).toEqual(['b']);
    expect(slidesOf({})).toEqual([]);
  });

  it('reorders and duplicates', () => {
    const slides = [slide('a'), slide('b'), slide('c')];
    expect(moveSlide(slides, 0, 2).map((s) => s.id)).toEqual(['b', 'c', 'a']);
    expect(moveSlide(slides, 2, 0).map((s) => s.id)).toEqual(['c', 'a', 'b']);
    expect(moveSlide(slides, 5, 0)).toBe(slides);
    const copied = duplicateSlide(slides, 1);
    expect(copied.map((s) => s.title)).toEqual(['a', 'b', 'b', 'c']);
    expect(new Set(copied.map((s) => s.id)).size).toBe(4);
    const full = Array.from({ length: MAX_SLIDES }, (_, i) => slide(`s${i}`));
    expect(duplicateSlide(full, 0)).toBe(full);
  });

  it('falls back to the first tab when the slide’s tab was removed', () => {
    const tabs = [{ key: 't1' }];
    expect(slidePage(slide('a', { tab: 't1' }), tabs)).toMatchObject({ tab: 't1', tabRemoved: false });
    expect(slidePage(slide('a', { tab: 'gone' }), tabs)).toMatchObject({ tab: null, tabRemoved: true });
    const page = slidePage(slide('a', { parameters: { d: 1 } }), tabs);
    expect(page.state.params).toEqual({ d: 1 });
  });

  it('never repeats an id', () => {
    const values = [0, 0, 0, 0, 0, 0, 0, 0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5];
    let i = 0;
    expect(newSlideId(['aaaaaaaa'], () => values[i++])).not.toBe('aaaaaaaa');
  });
});
