/**
 * The site's Markdown blocks (plan 12, 3.31 "Article parts"): steps, callouts, link cards, code with Copy, video,
 * and the heading ids.
 */
import { fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { extractHeadings, slugify } from './headings';
import { Markdown } from './markdown';

describe('heading ids', () => {
  it('lower-cases, drops apostrophes and joins words with hyphens', () => {
    expect(slugify("Why can't I invite someone?")).toBe('why-cant-i-invite-someone');
    expect(slugify('AI connectors (MCP)')).toBe('ai-connectors-mcp');
    expect(slugify('1. Create your workspace')).toBe('1-create-your-workspace');
  });

  it('reads headings outside code fences only, with the ids the renderer gives', () => {
    const source =
      '## One\n\n```steps\n## A step, not a heading\n```\n\n### Two `code`\n\n````\n## no\n```\n## still no\n````\n';
    expect(extractHeadings(source)).toEqual([
      { level: 2, text: 'One', id: 'one' },
      { level: 3, text: 'Two code', id: 'two-code' }
    ]);
    const { container } = render(<Markdown source={source} />);
    expect([...container.querySelectorAll('h2, h3')].map((heading) => heading.id)).toEqual(['one', 'two-code']);
  });

  it('draws a body "#" heading as an H2, so the page keeps one H1', () => {
    render(<Markdown source={'# Big\n\ntext'} />);
    expect(screen.queryByRole('heading', { level: 1 })).toBeNull();
    expect(screen.getByRole('heading', { level: 2, name: 'Big' })).toHaveAttribute('id', 'big');
  });
});

describe('custom blocks', () => {
  it('draws steps as a numbered list with titles and Markdown bodies', () => {
    render(<Markdown source={'```steps\n## Open Sources\nChoose **Add source**.\n\n## Name it\nType a name.\n```'} />);
    const items = within(screen.getByRole('list')).getAllByRole('listitem');
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent('Step 1: Open Sources');
    expect(within(items[0]).getByText('Add source').tagName).toBe('STRONG');
    expect(items[1]).toHaveTextContent('Step 2: Name it');
  });

  it('keeps code blocks inside a four-backtick steps block', () => {
    render(<Markdown source={'````steps\n## Run it\nType:\n\n```sql\nSELECT 1\n## not a step\n```\n````'} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(1);
    expect(screen.getByText(/SELECT 1/)).toBeInTheDocument();
  });

  it('turns [!TIP], [!NOTE] and [!WARNING] quotes into labelled callouts', () => {
    render(
      <Markdown source={'> [!TIP]\n> Invite people later.\n\n> [!NOTE]\n> Datasets come next.\n\n> Plain quote.'} />
    );
    const notes = screen.getAllByRole('note');
    expect(notes.map((note) => note.getAttribute('aria-label'))).toEqual(['Tip', 'Note']);
    expect(notes[0]).toHaveTextContent('Tip Invite people later.');
    expect(notes[0]).not.toHaveTextContent('[!TIP]');
    expect(screen.getByText('Plain quote.').closest('blockquote')).not.toBeNull();
  });

  it('draws link cards that stay in the app', () => {
    render(
      <MemoryRouter>
        <Markdown source={'```cards\n[Boards](/docs/dashboards): Put charts together.\n[Charts](/docs/charts)\n```'} />
      </MemoryRouter>
    );
    const links = screen.getAllByRole('link');
    expect(links.map((link) => link.getAttribute('href'))).toEqual(['/docs/dashboards', '/docs/charts']);
    expect(links[0]).toHaveTextContent('BoardsPut charts together.');
  });

  it('labels code with its language and copies it', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<Markdown source={'```sql\nSELECT category\nFROM Orders\n```'} />);
    expect(screen.getByText('SQL')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Copy/ }));
    expect(writeText).toHaveBeenCalledWith('SELECT category\nFROM Orders');
    expect(await screen.findByText('Copied')).toBeInTheDocument();
  });

  it('draws a video with what it shows', () => {
    render(<Markdown source={'```video\ntitle: Upload a CSV file\nlength: 0:20\nshows: A file is dropped in.\n```'} />);
    expect(screen.getByRole('button', { name: 'Play Upload a CSV file (0:20)' })).toBeInTheDocument();
    expect(screen.getByText('A file is dropped in.')).toBeInTheDocument();
  });

  it('opens links to other sites in a new tab', () => {
    render(<Markdown source={'[Example](https://example.com) and [mail](mailto:help@example.com)'} />);
    expect(screen.getByRole('link', { name: 'Example' })).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: 'mail' })).not.toHaveAttribute('target');
  });
});
