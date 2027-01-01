import { House } from 'lucide-react';
import { describe, expect, it } from 'vitest';
import {
  flatRows,
  isLauncherShortcut,
  matches,
  moveHighlight,
  nonEmpty,
  opensNewTab,
  ownsCtrlK
} from './launcher-logic';

const key = (overrides: Partial<KeyboardEvent>) => ({
  key: 'k',
  ctrlKey: false,
  metaKey: false,
  altKey: false,
  shiftKey: false,
  ...overrides
});

describe('launcher logic', () => {
  it('matches labels case-insensitively; an empty query matches all', () => {
    expect(matches('SQL editor', 'sql')).toBe(true);
    expect(matches('SQL editor', '  ')).toBe(true);
    expect(matches('SQL editor', 'python')).toBe(false);
  });

  it('hides empty groups and keeps the order', () => {
    const row = { id: 'home', label: 'Home', icon: House, path: '/app' };
    const groups = nonEmpty([
      { heading: 'ACTIONS', rows: [] },
      { heading: 'PAGES', rows: [row] }
    ]);
    expect(groups.map((group) => group.heading)).toEqual(['PAGES']);
    expect(flatRows(groups)).toEqual([row]);
  });

  it('wraps the highlight at both ends', () => {
    expect(moveHighlight(0, -1, 3)).toBe(2);
    expect(moveHighlight(2, 1, 3)).toBe(0);
    expect(moveHighlight(0, 1, 0)).toBe(0);
  });

  it('opens on Ctrl+K or Cmd+K only', () => {
    expect(isLauncherShortcut(key({ ctrlKey: true }))).toBe(true);
    expect(isLauncherShortcut(key({ metaKey: true, key: 'K' }))).toBe(true);
    expect(isLauncherShortcut(key({}))).toBe(false);
    expect(isLauncherShortcut(key({ ctrlKey: true, shiftKey: true }))).toBe(false);
    expect(opensNewTab({ ctrlKey: true, metaKey: false })).toBe(true);
    expect(opensNewTab({ ctrlKey: false, metaKey: false })).toBe(false);
  });

  it('leaves Ctrl+K to a code editor that has its own chords', () => {
    const editor = document.createElement('div');
    editor.className = 'monaco-editor';
    const input = document.createElement('textarea');
    editor.append(input);
    document.body.append(editor);
    expect(ownsCtrlK(input)).toBe(true);
    expect(ownsCtrlK(document.body)).toBe(false);
    expect(ownsCtrlK(null)).toBe(false);
    editor.remove();
  });

  it('lets Ctrl+K through from the Python editor', () => {
    const wrapper = document.createElement('div');
    wrapper.setAttribute('data-pass-ctrl-k', '');
    const editor = document.createElement('div');
    editor.className = 'monaco-editor';
    const input = document.createElement('textarea');
    editor.append(input);
    wrapper.append(editor);
    document.body.append(wrapper);
    expect(ownsCtrlK(input)).toBe(false);
    wrapper.remove();
  });
});
