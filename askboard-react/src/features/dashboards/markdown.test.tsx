import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Markdown } from './tile';

function html(text: string): HTMLElement {
  return render(<Markdown text={text} />).container;
}

describe('the Text block’s Markdown', () => {
  it('renders headings, paragraphs and lists', () => {
    const root = html('### Summary\nLine one\nline two\n\n- a\n- b\n\n1. first\n2. second\n#### Small');
    expect(root.querySelector('h3')?.textContent).toBe('Summary');
    expect(root.querySelector('h4')?.textContent).toBe('Small');
    expect(root.querySelector('p')?.innerHTML).toContain('<br>');
    expect([...root.querySelectorAll('ul li')].map((li) => li.textContent)).toEqual(['a', 'b']);
    expect([...root.querySelectorAll('ol li')].map((li) => li.textContent)).toEqual(['first', 'second']);
  });

  it('renders bold, italic and safe links', () => {
    const root = html('**Big** and *small* and _also_ see [the docs](https://example.com/x)');
    expect(root.querySelector('strong')?.textContent).toBe('Big');
    expect([...root.querySelectorAll('em')].map((em) => em.textContent)).toEqual(['small', 'also']);
    const link = root.querySelector('a');
    expect(link?.getAttribute('href')).toBe('https://example.com/x');
    expect(link?.getAttribute('rel')).toContain('noopener');
  });

  it('never renders HTML or unsafe links', () => {
    const root = html('<img src=x onerror=alert(1)> [click](javascript:alert(1))');
    expect(root.querySelector('img')).toBeNull();
    expect(root.querySelector('a')).toBeNull();
    expect(root.textContent).toContain('<img src=x onerror=alert(1)>');
    expect(root.textContent).toContain('click');
  });

  it('accepts Windows line endings', () => {
    const root = html('- a\r\n- b');
    expect(root.querySelectorAll('li')).toHaveLength(2);
  });
});
