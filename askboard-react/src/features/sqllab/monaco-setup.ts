/**
 * The SQL editor's engine (plan 02, 3.4), bundled with the app instead of fetched from a CDN.
 *
 * Monaco 0.58 can be loaded a feature at a time, so the SQL editor takes only what it needs (the
 * editor itself, autocomplete, find, comments, brackets, multi-cursor...) and the one language, SQL.
 * The full build would also pull in the TypeScript, CSS, HTML and JSON services we never use.
 *
 * This module is imported only by the lazily loaded editor, so the rest of the app never downloads it.
 */
import { loader } from '@monaco-editor/react';
import * as monaco from 'monaco-editor/editor/editor.api';
import { appearanceOf, THEMES, ThemeKey } from '../appearance/appearance-logic';
import { useWorkspaceAppearance } from '../appearance/use-appearance';
import EditorWorker from 'monaco-editor/editor/editor.worker?worker';

import 'monaco-editor/features/codeEditor/register';
import 'monaco-editor/features/codicon/register';
import 'monaco-editor/features/bracketMatching/register';
import 'monaco-editor/features/caretOperations/register';
import 'monaco-editor/features/clipboard/register';
import 'monaco-editor/features/comment/register';
import 'monaco-editor/features/contextmenu/register';
import 'monaco-editor/features/cursorUndo/register';
import 'monaco-editor/features/find/register';
import 'monaco-editor/features/hover/register';
import 'monaco-editor/features/indentation/register';
import 'monaco-editor/features/lineSelection/register';
import 'monaco-editor/features/linesOperations/register';
import 'monaco-editor/features/multicursor/register';
import 'monaco-editor/features/smartSelect/register';
import 'monaco-editor/features/snippet/register';
import 'monaco-editor/features/suggest/register';
// The suggest feature above only brings inline completions. The popup list itself (the suggest
// controller) is a core import in Monaco's full build and has no feature file, so it comes in here.
import 'monaco-editor/editor/contrib/suggest/browser/suggestController';
import 'monaco-editor/features/wordHighlighter/register';
import 'monaco-editor/features/wordOperations/register';
import 'monaco-editor/languages/definitions/sql/register';

export type Monaco = typeof monaco;
export { monaco };

// The editor worker does the background work (word ranges, diffs); Vite bundles it as its own file.
self.MonacoEnvironment = { getWorker: () => new EditorWorker() };

/**
 * Our light theme: keywords blue, functions magenta, strings red, numbers and comments
 * green, identifiers in the page's ink, grey line numbers, and the current line drawn as a thin grey box.
 */
monaco.editor.defineTheme('dv-light', {
  base: 'vs',
  inherit: true,
  rules: [
    { token: 'keyword', foreground: '0000ff' },
    { token: 'operator.sql', foreground: '0000ff' },
    { token: 'predefined.sql', foreground: 'c700c7' },
    { token: 'string', foreground: 'a31515' },
    { token: 'string.sql', foreground: 'a31515' },
    { token: 'number', foreground: '098658' },
    { token: 'comment', foreground: '008000' },
    { token: 'identifier', foreground: '0b1222' },
    { token: 'delimiter', foreground: '0b1222' }
  ],
  colors: {
    'editor.background': '#ffffff',
    'editor.foreground': '#0b1222',
    'editorLineNumber.foreground': '#9a968f',
    'editorLineNumber.activeForeground': '#33384a',
    'editor.lineHighlightBackground': '#00000000',
    'editor.lineHighlightBorder': '#e5dfd4',
    'editorIndentGuide.background1': '#e5dfd4'
  }
});

/**
 * A dark workspace theme (Night, Indigo) gets a dark editor: Monaco's own dark syntax colours ('vs-dark') on
 * the theme's card surface, ink and greys. The light editor was a bright white slab in a dark page. Defined the
 * first time a theme needs it; the light themes keep 'dv-light'.
 */
const definedDark = new Set<string>();

export function editorTheme(key: ThemeKey): string {
  const theme = THEMES[key];
  if (!theme.dark) return 'dv-light';
  const name = `dv-${key}`;
  if (!definedDark.has(name)) {
    const ink = theme.gray[900];
    monaco.editor.defineTheme(name, {
      base: 'vs-dark',
      inherit: true,
      rules: [
        { token: 'identifier', foreground: ink.slice(1) },
        { token: 'delimiter', foreground: ink.slice(1) }
      ],
      colors: {
        'editor.background': theme.surface,
        'editor.foreground': ink,
        'editorLineNumber.foreground': theme.gray[400],
        'editorLineNumber.activeForeground': theme.gray[700],
        'editor.lineHighlightBackground': '#00000000',
        'editor.lineHighlightBorder': theme.gray[200],
        'editorIndentGuide.background1': theme.gray[200]
      }
    });
    definedDark.add(name);
  }
  return name;
}

/** The Monaco theme for the workspace's look (the shell has already fetched it, so no extra request). */
export function useEditorTheme(): string {
  const { data } = useWorkspaceAppearance();
  return editorTheme(appearanceOf(data).theme);
}

// @monaco-editor/react hands out this copy instead of loading one from a CDN.
loader.config({ monaco });
