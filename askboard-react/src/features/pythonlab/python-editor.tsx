/**
 * The Monaco Python editor (plan 11, 3.9), loaded lazily: `const PythonEditor = lazy(() => import('./python-editor'))`.
 *
 * - The SQL editor's bundled Monaco and light theme, plus the Python language. Line numbers, no minimap, no current-line
 *   highlight, brackets and quotes closed as you type, 4-space indents, the system monospace font.
 * - Ctrl+Enter runs, Ctrl+S saves, Shift+Alt+F formats. Ctrl+K is left to the quick launcher: the wrapper's
 *   `data-pass-ctrl-k` tells the shell not to leave it to Monaco.
 * - Autocomplete: staged frames, their columns after `name["` and `name.`, `tables["`, `lab.`, and common pandas,
 *   NumPy and Plotly members (completion-logic.ts). No language server.
 * - Each script tab has its own model (`path`), so undo stays with its tab.
 * - Markers: the live checks' errors (red) and warnings (orange), and the failing line of the last run.
 */
import Editor, { OnMount } from '@monaco-editor/react';
import { ReactElement, useEffect, useRef } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { scaled } from '../../shared/utils/ui-scale';
import { monaco, useEditorTheme } from '../sqllab/monaco-setup';
import 'monaco-editor/languages/definitions/python/register';
import {
  completionContext,
  DATAFRAME_MEMBERS,
  GLOBAL_NAMES,
  isAttributeName,
  LAB_MEMBERS,
  MODULE_MEMBERS,
  SNIPPETS
} from './completion-logic';
import { completionFrames } from './completion-source';
import { MONO_STACK } from './pythonlab-logic';

type CodeEditor = Parameters<OnMount>[0];

// ── Autocomplete ────────────────────────────────────────────────────────────────────────────────

let providerRegistered = false;

function registerCompletions(): void {
  if (providerRegistered) return;
  providerRegistered = true;
  const { CompletionItemKind, CompletionItemInsertTextRule } = monaco.languages;
  monaco.languages.registerCompletionItemProvider('python', {
    triggerCharacters: ['.', '"', "'"],
    provideCompletionItems(model, position) {
      const word = model.getWordUntilPosition(position);
      const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
      const before = model.getValueInRange(new monaco.Range(1, 1, position.lineNumber, position.column));
      const frames = completionFrames();
      const context = completionContext(
        before,
        frames.map((frame) => frame.alias)
      );
      const frameOf = (alias: string) => frames.find((frame) => frame.alias === alias);

      const columns = (alias: string, attributesOnly: boolean) =>
        (frameOf(alias)?.columns ?? [])
          .filter((name) => !attributesOnly || isAttributeName(name))
          .map((name) => ({
            label: name,
            kind: CompletionItemKind.Field,
            detail: `column of ${alias}`,
            insertText: name,
            sortText: `0${name}`,
            range
          }));
      const members = (names: string[], kind: number, detail: string) =>
        names.map((name) => ({ label: name, kind, detail, insertText: name, sortText: `1${name}`, range }));

      if (context.kind === 'columns') return { suggestions: columns(context.alias, false) };
      if (context.kind === 'aliases') {
        return {
          suggestions: frames.map((frame) => ({
            label: frame.alias,
            kind: CompletionItemKind.Variable,
            detail: `DataFrame \u00b7 ${frame.connection}`,
            insertText: frame.alias,
            range
          }))
        };
      }
      if (context.kind === 'members') {
        const { object } = context;
        if (object === 'lab') {
          return {
            suggestions: LAB_MEMBERS.map((member) => ({
              label: member.name,
              kind: member.name === 'output' ? CompletionItemKind.Method : CompletionItemKind.Property,
              detail: member.detail,
              insertText: member.snippet,
              insertTextRules: CompletionItemInsertTextRule.InsertAsSnippet,
              range
            }))
          };
        }
        if (object in MODULE_MEMBERS) {
          return { suggestions: members(MODULE_MEMBERS[object], CompletionItemKind.Function, object) };
        }
        if (frameOf(object) || object === 'DataFrame' || object === 'df') {
          return {
            suggestions: [
              ...columns(object, true),
              ...members(DATAFRAME_MEMBERS, CompletionItemKind.Method, 'DataFrame')
            ]
          };
        }
        return { suggestions: [] };
      }

      return {
        suggestions: [
          ...frames.map((frame) => ({
            label: frame.alias,
            kind: CompletionItemKind.Variable,
            detail: `DataFrame \u00b7 ${frame.connection}`,
            insertText: frame.alias,
            sortText: `0${frame.alias}`,
            range
          })),
          ...GLOBAL_NAMES.map((item) => ({
            label: item.name,
            kind: CompletionItemKind.Module,
            detail: item.detail,
            insertText: item.name,
            sortText: `1${item.name}`,
            range
          })),
          ...SNIPPETS.map((item) => ({
            label: item.name,
            kind: CompletionItemKind.Snippet,
            detail: item.detail,
            insertText: item.name,
            sortText: `2${item.name}`,
            range
          }))
        ]
      };
    }
  });
}

// ── The handle the page uses ────────────────────────────────────────────────────────────────────

export interface IMarker {
  line: number;
  col?: number | null;
  message: string;
  severity: 'error' | 'warning';
}

export interface IPythonEditorHandle {
  /** Replace the whole script as one undoable edit (Format, opening a saved script into this tab). */
  replace: (text: string) => void;
  /** Markers of one kind ('validate' or 'run') on a tab's model (by its path); [] clears them. */
  setMarkers: (path: string, owner: 'validate' | 'run', markers: IMarker[]) => void;
  focus: () => void;
  /** A closed tab's model (its text and undo history) is let go. */
  dispose: (path: string) => void;
}

interface IPythonEditorProps {
  /** One model per script tab. */
  path: string;
  /** The tab's code. A new model starts from it; a change that didn't come from typing is written in. */
  value: string;
  onChange: (value: string) => void;
  onReady?: (handle: IPythonEditorHandle) => void;
  onRun?: () => void;
  onSave?: () => void;
  onFormat?: () => void;
  readOnly?: boolean;
}

export default function PythonEditor({
  path,
  value,
  onChange,
  onReady,
  onRun,
  onSave,
  onFormat,
  readOnly = false
}: IPythonEditorProps): ReactElement {
  const theme = useEditorTheme();
  const handlers = useRef({ onRun, onSave, onFormat });
  handlers.current = { onRun, onSave, onFormat };
  const editorRef = useRef<CodeEditor | null>(null);
  const narrow = window.matchMedia('(max-width: 639px)').matches;

  /*
   * As in the SQL editor, the text isn't pushed back into Monaco on every render: a fast typist can be a key ahead of
   * React, and writing an older `value` back would eat the keys in between. Texts the editor reported are echoes
   * and are ignored; any other value came from outside (a reopened script) and replaces the text as one edit.
   */
  const reported = useRef(new Set<string>());
  const latestValue = useRef(value);
  latestValue.current = value;
  const syncFromProps = (): void => {
    const editor = editorRef.current;
    const model = editor?.getModel();
    if (!editor || !model) return;
    const next = latestValue.current;
    if (next === model.getValue()) {
      reported.current.clear();
      return;
    }
    if (reported.current.has(next)) return;
    editor.executeEdits('sync', [{ range: model.getFullModelRange(), text: next, forceMoveMarkers: true }]);
    editor.pushUndoStop();
    reported.current.clear();
  };
  useEffect(syncFromProps, [value, path]);

  useEffect(registerCompletions, []);

  const onMount: OnMount = (editor) => {
    editorRef.current = editor;
    const { KeyMod, KeyCode } = monaco;
    editor.addAction({
      id: 'pylab.run',
      label: 'Run Script',
      keybindings: [KeyMod.CtrlCmd | KeyCode.Enter],
      run: () => {
        editor.trigger('run', 'hideSuggestWidget', null);
        handlers.current.onRun?.();
      }
    });
    editor.addAction({
      id: 'pylab.save',
      label: 'Save script',
      keybindings: [KeyMod.CtrlCmd | KeyCode.KeyS],
      run: () => handlers.current.onSave?.()
    });
    editor.addAction({
      id: 'pylab.format',
      label: 'Format with Black',
      keybindings: [KeyMod.Shift | KeyMod.Alt | KeyCode.KeyF],
      run: () => handlers.current.onFormat?.()
    });

    const handle: IPythonEditorHandle = {
      replace(text) {
        const model = editor.getModel();
        if (!model || text === model.getValue()) return;
        editor.pushUndoStop();
        editor.executeEdits('format', [{ range: model.getFullModelRange(), text, forceMoveMarkers: true }]);
        editor.pushUndoStop();
      },
      setMarkers(modelPath, owner, markers) {
        // A tab never shown in this visit has no model yet; its markers come when it is opened.
        const model = monaco.editor.getModel(monaco.Uri.parse(modelPath));
        if (!model || model.isDisposed()) return;
        const lines = model.getLineCount();
        monaco.editor.setModelMarkers(
          model,
          `pylab-${owner}`,
          markers.map((marker) => {
            const line = Math.min(Math.max(1, marker.line || 1), lines);
            const text = model.getLineContent(line);
            const start = marker.col && marker.col > 0 ? marker.col : text.length - text.trimStart().length + 1;
            return {
              startLineNumber: line,
              startColumn: Math.min(start, text.length + 1),
              endLineNumber: line,
              endColumn: Math.max(model.getLineMaxColumn(line), start + 1),
              message: marker.message,
              severity: marker.severity === 'error' ? monaco.MarkerSeverity.Error : monaco.MarkerSeverity.Warning
            };
          })
        );
      },
      focus() {
        editor.focus();
      },
      dispose(modelPath) {
        const model = monaco.editor.getModel(monaco.Uri.parse(modelPath));
        if (model && model !== editor.getModel()) model.dispose();
      }
    };
    onReady?.(handle);
    syncFromProps();
  };

  return (
    // Ctrl+K inside this editor opens the quick launcher (plan 11, 3.21), not Monaco's chords.
    <div data-pass-ctrl-k className="h-full">
      <Editor
        path={path}
        language="python"
        theme={theme}
        defaultValue={value}
        onChange={(next) => {
          const text = next ?? '';
          reported.current.add(text);
          onChange(text);
        }}
        onMount={onMount}
        loading={<Spinner className="h-5 w-5 text-blue-600" />}
        options={{
          ariaLabel: 'Python editor',
          readOnly,
          domReadOnly: readOnly,
          minimap: { enabled: false },
          wordWrap: 'off',
          automaticLayout: true,
          fontFamily: MONO_STACK,
          // Monaco takes pixels: sizes at the browser's default scale, shrunk with the app (ui-scale.ts).
          fontSize: scaled(14),
          lineHeight: scaled(22),
          padding: { top: scaled(14), bottom: scaled(8) },
          lineNumbersMinChars: narrow ? 3 : 5,
          lineDecorationsWidth: narrow ? 10 : 24,
          glyphMargin: false,
          folding: false,
          renderLineHighlight: 'none',
          scrollBeyondLastLine: false,
          overviewRulerLanes: 0,
          hideCursorInOverviewRuler: true,
          overviewRulerBorder: false,
          tabSize: 4,
          insertSpaces: true,
          detectIndentation: false,
          autoClosingBrackets: 'always',
          autoClosingQuotes: 'always',
          wordBasedSuggestions: 'currentDocument',
          quickSuggestions: { other: true, comments: false, strings: false },
          suggest: { showWords: true, showSnippets: true },
          fixedOverflowWidgets: true,
          scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
          stickyScroll: { enabled: false }
        }}
      />
    </div>
  );
}
