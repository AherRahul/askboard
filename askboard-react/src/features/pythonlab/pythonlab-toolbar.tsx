/**
 * The Python editor's toolbar (plan 11, 3.7 and 3.8): Save, Dataset, Scripts | the script tabs and "+" ... Format, Export.
 * There is no Run button here: Run Script sits under the editor.
 *
 * Tab chips: a file-code icon (a turning arrow while that tab runs) and the title; the active chip is tinted and
 * shows an "×" when more than one tab is open; double-click renames. Format is tinted while it works, Export for
 * a moment after a press.
 */
import clsx from 'clsx';
import { Download, FileCode, FolderOpen, Layers, Plus, RefreshCw, Save, WandSparkles, X } from 'lucide-react';
import { KeyboardEvent, MouseEvent, ReactElement, ReactNode, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { cleanTitle, IPyTab, MAX_TABS } from './tabs-logic';

interface IToolbarProps {
  tabs: IPyTab[];
  activeId: string;
  running: ReadonlySet<string>;
  canSave: boolean;
  canScripts: boolean;
  /** Save Dataset is allowed at all (artifact.save_dataset and datasets.manage). */
  canDataset: boolean;
  /** The tab has a table output to save; otherwise the button is greyed with `datasetHint`. */
  datasetReady: boolean;
  datasetHint: string | null;
  formatting: boolean;
  /** Save; `copy` when Shift was held ("Save as..."). */
  onSave: (copy: boolean) => void;
  onDataset: () => void;
  onScripts: () => void;
  onSelect: (id: string) => void;
  onClose: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onAdd: () => void;
  onFormat: () => void;
  onExport: () => void;
  /** Phones: the DATAFRAMES & SOURCES panel opens in a sheet. */
  onOpenSources: () => void;
}

/** The toolbar's buttons: light grey fill, medium weight; icons only on a phone. */
const SOFT = 'h-9 rounded-lg px-2.5 !font-medium shadow-xs sm:px-3.5';
const TINT = '!bg-blue-50 !text-blue-600 hover:!bg-blue-100';

export default function PythonLabToolbar(props: IToolbarProps): ReactElement {
  const { tabs, activeId } = props;
  const [exported, setExported] = useState(false);

  const exportNow = (): void => {
    props.onExport();
    setExported(true);
    window.setTimeout(() => setExported(false), 600);
  };

  const dataset = (
    <Button
      variant="soft"
      size="sm"
      onClick={props.onDataset}
      disabled={!props.datasetReady}
      className={SOFT}
      aria-label="Dataset"
    >
      <Plus className="h-4 w-4" />
      <span className="hidden sm:inline">Dataset</span>
    </Button>
  );

  return (
    <div className="flex h-12 flex-none items-center gap-2 border-b border-gray-200 bg-white px-4">
      <Button
        variant="soft"
        size="sm"
        onClick={props.onOpenSources}
        className={clsx(SOFT, 'md:hidden')}
        aria-label="DataFrames and sources"
      >
        <Layers className="h-4 w-4" />
      </Button>
      {props.canSave && (
        <Button
          variant="soft"
          size="sm"
          onClick={(event: MouseEvent) => props.onSave(event.shiftKey)}
          className={SOFT}
          aria-label="Save"
        >
          <Save className="h-4 w-4" />
          <span className="hidden sm:inline">Save</span>
        </Button>
      )}
      {props.canDataset &&
        (!props.datasetReady && props.datasetHint ? (
          <Tooltip label={props.datasetHint} side="bottom">
            {/* A disabled button gets no hover events; the span carries the tooltip. */}
            <span tabIndex={0} className="inline-flex rounded-lg">
              {dataset}
            </span>
          </Tooltip>
        ) : (
          dataset
        ))}
      {props.canScripts && (
        <Button variant="soft" size="sm" onClick={props.onScripts} className={SOFT} aria-label="Scripts">
          <FolderOpen className="h-4 w-4" />
          <span className="hidden sm:inline">Scripts</span>
        </Button>
      )}
      <span aria-hidden className="mx-2 hidden h-6 w-px flex-none bg-gray-200 sm:block" />

      <div
        role="tablist"
        aria-label="Script tabs"
        className="no-scrollbar flex min-w-0 items-center gap-1 overflow-x-auto py-1"
      >
        {tabs.map((tab) => (
          <TabChip
            key={tab.id}
            tab={tab}
            active={tab.id === activeId}
            running={props.running.has(tab.id)}
            closable={tab.id === activeId && tabs.length > 1}
            onSelect={() => props.onSelect(tab.id)}
            onClose={() => props.onClose(tab.id)}
            onRename={(title) => props.onRename(tab.id, title)}
          />
        ))}
      </div>
      <Tooltip label="New script tab" side="bottom">
        <button
          type="button"
          onClick={props.onAdd}
          disabled={tabs.length >= MAX_TABS}
          aria-label="New script tab"
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900 disabled:cursor-not-allowed disabled:text-gray-300"
        >
          <Plus className="h-4 w-4" />
        </button>
      </Tooltip>

      <div className="ml-auto flex flex-none items-center gap-2">
        <Button
          variant="soft"
          size="sm"
          onClick={props.onFormat}
          aria-pressed={props.formatting}
          aria-label="Format"
          className={clsx(SOFT, props.formatting && TINT)}
        >
          <WandSparkles className="h-4 w-4" />
          <span className="hidden sm:inline">Format</span>
        </Button>
        <Button
          variant="soft"
          size="sm"
          onClick={exportNow}
          aria-label="Export"
          className={clsx(SOFT, exported && TINT)}
        >
          <Download className="h-4 w-4" />
          <span className="hidden sm:inline">Export</span>
        </Button>
      </div>
    </div>
  );
}

interface ITabChipProps {
  tab: IPyTab;
  active: boolean;
  running: boolean;
  closable: boolean;
  onSelect: () => void;
  onClose: () => void;
  onRename: (title: string) => void;
}

function TabChip({ tab, active, running, closable, onSelect, onClose, onRename }: ITabChipProps): ReactElement {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(tab.title);

  const finish = (commit: boolean): void => {
    if (commit) onRename(cleanTitle(draft, tab.title));
    setEditing(false);
  };
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>): void => {
    if (event.key === 'Enter') finish(true);
    if (event.key === 'Escape') finish(false);
  };

  if (editing) {
    return (
      <input
        type="text"
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={onKeyDown}
        onBlur={() => finish(true)}
        autoFocus
        aria-label="Tab name"
        maxLength={80}
        className="h-8 w-40 flex-none rounded-md !px-2 text-[0.8125rem]"
      />
    );
  }

  const icon: ReactNode = running ? (
    <RefreshCw className="h-3.5 w-3.5 flex-none animate-spin" aria-label="Running" />
  ) : (
    <FileCode className="hidden h-3.5 w-3.5 flex-none sm:block" aria-hidden />
  );
  return (
    <div
      className={clsx(
        'flex max-w-[13.75rem] min-w-0 flex-none items-center rounded-md',
        active ? 'bg-blue-50 font-semibold text-blue-600' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
      )}
    >
      <button
        type="button"
        role="tab"
        aria-selected={active}
        onClick={onSelect}
        onDoubleClick={() => {
          setDraft(tab.title);
          setEditing(true);
        }}
        title="Double-click to rename"
        className={clsx(
          'flex h-8 min-w-0 items-center gap-1.5 rounded-md text-[0.8125rem] whitespace-nowrap active:bg-gray-200',
          closable ? 'pr-1 pl-2.5' : 'px-2.5'
        )}
      >
        {icon}
        <span className="truncate">{tab.title}</span>
      </button>
      {closable && (
        <button
          type="button"
          onClick={onClose}
          aria-label={`Close ${tab.title}`}
          className="mr-1 grid h-5 w-5 flex-none place-items-center rounded text-blue-600/70 hover:bg-blue-100 hover:text-blue-700"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      )}
    </div>
  );
}
