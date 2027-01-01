/**
 * The Monaco SQL editor (plan 02, 3.4), loaded lazily: `const SqlEditor = lazy(() => import('./sql-editor'))`.
 *
 * - Our light editor theme (a dark workspace theme gets a dark one, see monaco-setup's editorTheme), the
 *   body font at 14 px, no minimap, no word wrap, automatic layout.
 * - Ctrl+Enter runs, Ctrl+S saves, Ctrl+Shift+F formats (Monaco's Shift+Alt+F does too).
 * - Autocomplete: keywords ("SQL keyword"), tables ("table"), functions ("function") and columns
 *   ("{table}.{column}: {TYPE}"); after "table." only that table's columns. Columns of a table the query
 *   names but nobody opened yet are fetched when asked for.
 * - Each query tab has its own model (`path`), so undo history stays with its tab.
 * - The page drives it through `onReady`'s handle: insert at the cursor, replace in one undoable edit,
 *   read the selection, mark where the parser stopped.
 */
import Editor, { OnMount } from '@monaco-editor/react';
import { ReactElement, useEffect, useRef } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { scaled } from '../../shared/utils/ui-scale';
import { completionSource, ICompletionColumn } from './completion-source';
import { monaco, useEditorTheme } from './monaco-setup';
import { completionContext, ICursor, resolveTable, SQL_FUNCTIONS, SQL_KEYWORDS, tablesInSql } from './sqllab-logic';

type CodeEditor = Parameters<OnMount>[0];

// ── Autocomplete ────────────────────────────────────────────────────────────────────────────────

let providerRegistered = false;

function registerCompletions(): void {
  if (providerRegistered) return;
  providerRegistered = true;
  const { CompletionItemKind } = monaco.languages;
  monaco.languages.registerCompletionItemProvider('sql', {
    triggerCharacters: ['.'],
    async provideCompletionItems(model, position) {
      const source = completionSource();
      const word = model.getWordUntilPosition(position);
      const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
      const before = model.getValueInRange(new monaco.Range(1, 1, position.lineNumber, position.column));
      const sql = model.getValue();
      const context = completionContext(before);

      const column = (table: string, item: ICompletionColumn) => ({
        label: item.name,
        kind: CompletionItemKind.Field,
        detail: `${table}.${item.name}: ${item.type.toUpperCase()}`,
        insertText: item.name,
        sortText: `1${item.name}`,
        range
      });

      if (context.kind === 'columns') {
        if (!source) return { suggestions: [] };
        const table = resolveTable(context.table, sql);
        const columns = await source.columnsOf(table).catch(() => []);
        return { suggestions: columns.map((item) => column(table, item)) };
      }

      const suggestions = [];
      if (source) {
        // Tables the query names: make sure their columns are known before offering them.
        await Promise.all(tablesInSql(sql).map((mention) => source.columnsOf(mention.table).catch(() => [])));
        for (const { table, columns } of source.loaded()) {
          for (const item of columns) suggestions.push(column(table, item));
        }
        for (const table of source.tables()) {
          suggestions.push({
            label: table.name,
            kind: CompletionItemKind.Struct,
            detail: table.type === 'view' ? 'view' : 'table',
            insertText: table.name,
            sortText: `2${table.name}`,
            range
          });
        }
      }
      for (const name of SQL_FUNCTIONS) {
        suggestions.push({
          label: name,
          kind: CompletionItemKind.Function,
          detail: 'function',
          insertText: name,
          sortText: `3${name}`,
          range
        });
      }
      for (const keyword of SQL_KEYWORDS) {
        suggestions.push({
          label: keyword,
          kind: CompletionItemKind.Keyword,
          detail: 'SQL keyword',
          insertText: keyword,
          sortText: `4${keyword}`,
          range
        });
      }
      return { suggestions };
    }
  });
}

// ── The handle the page uses ────────────────────────────────────────────────────────────────────

export interface ISqlEditorHandle {
  /** Put text where the cursor is (a table or column name from the schema browser). */
  insert: (text: string) => void;
  /** The selected text ('' when nothing is selected) and where it starts, to place parser errors. */
  selection: () => { text: string; line: number; col: number };
  /** Replace the selection, or everything when nothing is selected, as one undoable edit. */
  replace: (text: string) => void;
  /** A red squiggle where the parser stopped; null clears it. */
  markError: (at: { line: number; col: number; message: string } | null) => void;
  focus: () => void;
  /** A closed tab's model (its text and undo history) is let go. */
  dispose: (path: string) => void;
}

interface ISqlEditorProps {
  /** One model per query tab (keeps each tab's undo history). */
  path: string;
  /** The tab's text. A new model starts from it; a change that didn't come from typing is written in. */
  value: string;
  onChange: (value: string) => void;
  onReady?: (handle: ISqlEditorHandle) => void;
  onRun?: () => void;
  onSave?: () => void;
  onFormat?: () => void;
  onCursor?: (cursor: ICursor) => void;
  initialCursor?: ICursor | null;
  ariaLabel?: string;
  /** Smaller type for the Edit saved query dialog. */
  compact?: boolean;
  /** Text can be read and copied but not changed (a dataset's generated SQL, a read-only member). */
  readOnly?: boolean;
}

const MARKER_OWNER = 'sqllab';

export default function SqlEditor({
  path,
  value,
  onChange,
  onReady,
  onRun,
  onSave,
  onFormat,
  onCursor,
  initialCursor,
  ariaLabel = 'SQL editor',
  compact = false,
  readOnly = false
}: ISqlEditorProps): ReactElement {
  const theme = useEditorTheme();
  // Monaco's actions are registered once; they call whatever the latest props are.
  const handlers = useRef({ onRun, onSave, onFormat, onCursor });
  handlers.current = { onRun, onSave, onFormat, onCursor };
  const editorRef = useRef<CodeEditor | null>(null);
  // A phone-width window gets the dialog's narrow gutter (read once; Monaco keeps its first options).
  const narrow = compact || window.matchMedia('(max-width: 639px)').matches;

  /*
   * The text is not pushed back into Monaco on every render: a fast typist can be a key ahead of React,
   * and writing an older `value` back would eat the keys typed in between (seen in testing: "demo_sales"
   * became "des"). Every text the editor reports is remembered; a `value` that is one of those is an echo
   * and is ignored. Any other value came from outside (a history pick, a table preview, a reopened
   * saved query) and replaces the text as one undoable edit.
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
  // After every new value or tab (syncFromProps reads the latest value through a ref).
  useEffect(syncFromProps, [value, path]);

  useEffect(registerCompletions, []);

  // Back to a tab: put its cursor where it was.
  useEffect(() => {
    const editor = editorRef.current;
    if (editor && initialCursor) {
      editor.setPosition(initialCursor);
      editor.revealPositionInCenterIfOutsideViewport(initialCursor);
    }
    // only when the tab changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path]);

  const onMount: OnMount = (editor) => {
    editorRef.current = editor;
    const { KeyMod, KeyCode } = monaco;
    editor.addAction({
      id: 'dv.run',
      label: 'Run Query',
      keybindings: [KeyMod.CtrlCmd | KeyCode.Enter],
      run: () => {
        // An open suggestion list would stay over the results; running is the end of typing.
        editor.trigger('run', 'hideSuggestWidget', null);
        handlers.current.onRun?.();
      }
    });
    editor.addAction({
      id: 'dv.save',
      label: 'Save query',
      keybindings: [KeyMod.CtrlCmd | KeyCode.KeyS],
      run: () => handlers.current.onSave?.()
    });
    editor.addAction({
      id: 'dv.format',
      label: 'Format',
      keybindings: [KeyMod.CtrlCmd | KeyMod.Shift | KeyCode.KeyF, KeyMod.Shift | KeyMod.Alt | KeyCode.KeyF],
      run: () => handlers.current.onFormat?.()
    });
    editor.onDidChangeCursorPosition((event) => handlers.current.onCursor?.(event.position));
    if (initialCursor) editor.setPosition(initialCursor);

    const handle: ISqlEditorHandle = {
      insert(text) {
        const selection = editor.getSelection();
        if (!selection) return;
        editor.executeEdits('schema-browser', [{ range: selection, text, forceMoveMarkers: true }]);
        editor.pushUndoStop();
        editor.focus();
      },
      selection() {
        const selection = editor.getSelection();
        const model = editor.getModel();
        if (!selection || !model || selection.isEmpty()) return { text: '', line: 1, col: 1 };
        return {
          text: model.getValueInRange(selection),
          line: selection.startLineNumber,
          col: selection.startColumn
        };
      },
      replace(text) {
        const model = editor.getModel();
        const selection = editor.getSelection();
        if (!model) return;
        const range = selection && !selection.isEmpty() ? selection : model.getFullModelRange();
        editor.pushUndoStop();
        editor.executeEdits('format', [{ range, text, forceMoveMarkers: true }]);
        editor.pushUndoStop();
      },
      markError(at) {
        const model = editor.getModel();
        if (!model) return;
        if (!at) {
          monaco.editor.setModelMarkers(model, MARKER_OWNER, []);
          return;
        }
        const line = Math.min(Math.max(1, at.line), model.getLineCount());
        const col = Math.max(1, at.col);
        const word = model.getWordAtPosition({ lineNumber: line, column: col });
        monaco.editor.setModelMarkers(model, MARKER_OWNER, [
          {
            startLineNumber: line,
            startColumn: word?.startColumn ?? col,
            endLineNumber: line,
            endColumn: word?.endColumn ?? col + 1,
            message: at.message,
            severity: monaco.MarkerSeverity.Error
          }
        ]);
      },
      focus() {
        editor.focus();
      },
      dispose(path) {
        const model = monaco.editor.getModel(monaco.Uri.parse(path));
        if (model && model !== editor.getModel()) model.dispose();
      }
    };
    onReady?.(handle);
    // A model kept from an earlier visit (a saved query's dialog opened again) may hold older text.
    syncFromProps();
  };

  return (
    <Editor
      path={path}
      language="sql"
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
        ariaLabel,
        readOnly,
        domReadOnly: readOnly,
        minimap: { enabled: false },
        wordWrap: 'off',
        automaticLayout: true,
        // SQL in a monospace face, the same stack as the Python editor (a proportional face made columns of SQL
        // ragged); the system's own mono, so Monaco measures it right at mount with no web font still loading.
        fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace",
        // Monaco takes pixels: these are the sizes at the browser's default scale, shrunk with the app.
        fontSize: scaled(compact ? 13 : 14),
        lineHeight: scaled(compact ? 20 : 22),
        padding: { top: scaled(compact ? 8 : 14), bottom: scaled(8) },
        // The gutter: numbers about 40 px in, the text about 65 px in (narrow in a dialog or on a phone).
        lineNumbersMinChars: narrow ? 3 : 5,
        lineDecorationsWidth: narrow ? 10 : 24,
        glyphMargin: false,
        folding: false,
        renderLineHighlight: 'line',
        scrollBeyondLastLine: false,
        overviewRulerLanes: 0,
        hideCursorInOverviewRuler: true,
        overviewRulerBorder: false,
        tabSize: 2,
        wordBasedSuggestions: 'off',
        quickSuggestions: { other: true, comments: false, strings: false },
        suggest: { showWords: false, showSnippets: false },
        fixedOverflowWidgets: true,
        scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
        stickyScroll: { enabled: false }
      }}
    />
  );
}
