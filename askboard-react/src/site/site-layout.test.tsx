/**
 * The site header by keyboard (plan 12, 4.12 accessibility and 7.4 "Site"): the Features and More menus open
 * and close with aria-expanded kept right, ArrowDown walks their links, Escape returns focus to the button; the
 * phone sheet is a modal dialog that takes focus, keeps Tab inside, and gives focus back when it closes. "Try it
 * free" and "Sign in" are absolute addresses on the root host.
 */
import { act, fireEvent, render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { rootUrl } from '../shared/hosts';
import { SiteHeader } from './layout/site-header';

beforeAll(() => {
  // the menu moves focus on the next frame; run frames at once
  vi.spyOn(window, 'requestAnimationFrame').mockImplementation((callback: FrameRequestCallback) => {
    callback(0);
    return 0;
  });
});

afterEach(() => {
  document.body.style.overflow = '';
});

function renderHeader(path = '/'): void {
  render(
    <MemoryRouter initialEntries={[path]}>
      <SiteHeader />
    </MemoryRouter>
  );
}

/** The desktop navigation (the phone sheet has its own "Main" nav once open). */
function desktopNav(): HTMLElement {
  return screen.getAllByRole('navigation', { name: 'Main' })[0];
}

describe('site header menus', () => {
  it('opens Features with ArrowDown, walks its links and closes with Escape back on the button', () => {
    renderHeader();
    const product = within(desktopNav()).getByRole('button', { name: 'Features' });
    expect(product).toHaveAttribute('aria-expanded', 'false');

    product.focus();
    fireEvent.keyDown(product, { key: 'ArrowDown' });
    expect(product).toHaveAttribute('aria-expanded', 'true');
    const panel = document.getElementById(product.getAttribute('aria-controls') ?? '') as HTMLElement;
    const links = within(panel).getAllByRole('link');
    expect(document.activeElement).toBe(links[0]);

    fireEvent.keyDown(links[0], { key: 'ArrowDown' });
    expect(document.activeElement).toBe(links[1]);
    fireEvent.keyDown(links[1], { key: 'End' });
    expect(document.activeElement).toBe(links[links.length - 1]);
    fireEvent.keyDown(links[links.length - 1], { key: 'ArrowDown' });
    expect(document.activeElement).toBe(links[0]);

    fireEvent.keyDown(links[0], { key: 'Escape' });
    expect(product).toHaveAttribute('aria-expanded', 'false');
    expect(document.activeElement).toBe(product);
  });

  it('keeps one menu open at a time and toggles on Enter (a click)', () => {
    renderHeader();
    const product = within(desktopNav()).getByRole('button', { name: 'Features' });
    const resources = within(desktopNav()).getByRole('button', { name: 'More' });
    fireEvent.click(product);
    expect(product).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(resources);
    expect(resources).toHaveAttribute('aria-expanded', 'true');
    expect(product).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(resources);
    expect(resources).toHaveAttribute('aria-expanded', 'false');
  });

  it('marks the section of the current page', () => {
    renderHeader('/features/mcp');
    const nav = within(desktopNav());
    expect(nav.getByRole('button', { name: 'Features' })).toHaveAttribute('data-active', 'true');
    expect(nav.getByRole('button', { name: 'More' })).not.toHaveAttribute('data-active');
    expect(nav.getByRole('link', { name: 'Pricing' })).not.toHaveAttribute('aria-current');
  });

  it('lists the company, trust and learning pages in More, and marks More on them', () => {
    renderHeader('/trust');
    const more = within(desktopNav()).getByRole('button', { name: 'More' });
    expect(more).toHaveAttribute('data-active', 'true');
    fireEvent.click(more);
    const panel = within(document.getElementById(more.getAttribute('aria-controls') ?? '') as HTMLElement);
    const expected: [RegExp, string][] = [
      [/^Integrations/, '/integrations'],
      [/^Changelog/, '/changelog'],
      [/^Trust center/, '/trust'],
      [/^Partners/, '/partners'],
      [/^Support/, '/support']
    ];
    for (const [name, href] of expected) {
      expect(panel.getByRole('link', { name })).toHaveAttribute('href', href);
    }
  });

  it('marks a plain link as the current page', () => {
    renderHeader('/pricing');
    const pricing = within(desktopNav()).getByRole('link', { name: 'Pricing' });
    expect(pricing).toHaveAttribute('data-active', 'true');
    expect(pricing).toHaveAttribute('aria-current', 'page');
  });

  it('sends Try it free and Sign in to the root host', () => {
    renderHeader();
    expect(screen.getAllByRole('link', { name: /Try it free/ })[0]).toHaveAttribute('href', rootUrl('/signup'));
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', rootUrl('/login'));
  });
});

describe('phone menu sheet', () => {
  it('opens as a dialog with focus inside, traps Tab, and returns focus on Escape', () => {
    renderHeader();
    const opener = screen.getByRole('button', { name: 'Open menu' });
    expect(opener).toHaveAttribute('aria-expanded', 'false');
    opener.focus();
    fireEvent.click(opener);

    const sheet = screen.getByRole('dialog', { name: 'Menu' });
    expect(opener).toHaveAttribute('aria-expanded', 'true');
    expect(sheet).toHaveAttribute('aria-modal', 'true');
    expect(sheet.contains(document.activeElement)).toBe(true);
    expect(document.body.style.overflow).toBe('hidden');

    // Shift+Tab on the first item wraps to the last one, Tab on the last back to the first
    const first = document.activeElement as HTMLElement;
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true });
    const last = document.activeElement as HTMLElement;
    expect(last).not.toBe(first);
    expect(sheet.contains(last)).toBe(true);
    fireEvent.keyDown(document, { key: 'Tab' });
    expect(document.activeElement).toBe(first);

    act(() => {
      fireEvent.keyDown(document, { key: 'Escape' });
    });
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
    expect(opener).toHaveAttribute('aria-expanded', 'false');
    expect(document.activeElement).toBe(opener);
    expect(document.body.style.overflow).toBe('');
  });

  it('closes with its Close button and lists the main links', () => {
    renderHeader();
    fireEvent.click(screen.getByRole('button', { name: 'Open menu' }));
    const sheet = screen.getByRole('dialog', { name: 'Menu' });
    expect(within(sheet).getByRole('link', { name: 'Live boards' })).toHaveAttribute('href', '/examples');
    expect(within(sheet).getByRole('link', { name: 'Pricing' })).toHaveAttribute('href', '/pricing');
    expect(within(sheet).getByRole('link', { name: 'Docs' })).toHaveAttribute('href', '/docs');
    fireEvent.click(within(sheet).getByRole('button', { name: 'Close menu' }));
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument();
  });
});
