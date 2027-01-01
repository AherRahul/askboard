/**
 * The Database step's SQL Query and the Python Script step's Script (plan 10, 3.25 and 3.26): Monaco, with the SQL editor's
 * bundled loader and light theme, plus the Python language. Loaded lazily with the step form that needs it:
 * `const CodeEditor = lazy(() => import('./code-editor'))`.
 *
 * Each step has its own model (`path`), so undo stays with its step. The canvas's React Flow listens for keys on the
 * window; its key options are switched off in the builder, so typing here is never taken for a canvas shortcut.
 */
import Editor from '@monaco-editor/react';
import { ReactElement } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { useEditorTheme } from '../sqllab/monaco-setup';
import 'monaco-editor/languages/definitions/python/register';

interface ICodeEditorProps {
  /** One model per step and field: "wf-n_7k2c3f-sql". */
  path: string;
  language: 'sql' | 'python';
  value: string;
  onChange: (value: string) => void;
  height: number;
  readOnly?: boolean;
  ariaLabel: string;
  placeholder?: string;
}

export default function CodeEditor({
  path,
  language,
  value,
  onChange,
  height,
  readOnly = false,
  ariaLabel,
  placeholder
}: ICodeEditorProps): ReactElement {
  const theme = useEditorTheme();
  return (
    <div className="relative overflow-hidden rounded-md border border-gray-300 bg-white" style={{ height }}>
      {!value && placeholder && (
        <p className="pointer-events-none absolute top-[0.4rem] left-[3.6rem] z-10 font-mono text-[0.8125rem] text-gray-400">
          {placeholder}
        </p>
      )}
      <Editor
        path={path}
        language={language}
        value={value}
        theme={theme}
        onChange={(next) => onChange(next ?? '')}
        loading={<Spinner className="h-5 w-5 text-blue-600" />}
        options={{
          ariaLabel,
          readOnly,
          minimap: { enabled: false },
          fontFamily: 'JetBrains Mono, ui-monospace, monospace',
          fontSize: 13,
          lineNumbersMinChars: 3,
          scrollBeyondLastLine: false,
          wordWrap: 'on',
          automaticLayout: true,
          tabSize: 4,
          renderLineHighlight: 'none',
          overviewRulerLanes: 0,
          scrollbar: { alwaysConsumeMouseWheel: false }
        }}
      />
    </div>
  );
}
