/**
 * The SQL editor's toolbar (plan 02, 3.3): Save, Dataset, the query tabs and "+", then Share and Export.
 *
 * Tab chips: a file-code icon and the title. The active one is tinted and shows an "×" when more than
 * one tab is open. Double-click a chip to rename it; its tooltip says when the tab's query last ran.
 */
import clsx from 'clsx';
import { Database, Download, FileCode, Plus, Save, Share2, X } from 'lucide-react';
import { KeyboardEvent, ReactElement, useState } from 'react';
import { Button } from '../../shared/ui/button';
import { Tooltip } from '../../shared/ui/overlays';
import { cleanTitle, ISqlTab, lastRunLabel } from './sqllab-logic';

interface IToolbarProps {
  tabs: ISqlTab[];
  activeId: string;
  canSave: boolean;
  /** Save Dataset needs datasets.manage. */
  canDataset: boolean;
  onSave: () => void;
  onDataset: () => void;
  onSelect: (id: string) => void;
  onClose: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onAdd: () => void;
  onShare: () => void;
  onExport: () => void;
  /** Phones: the schema browser opens in a sheet. */
  onOpenBrowser: () => void;
  busy: { share: boolean };
}

/**
 * The toolbar's buttons: a light grey fill, medium weight. On a phone only the icons show
 * (each button keeps its name for screen readers), so the query tabs still have room.
 */
const SOFT = 'h-9 rounded-lg px-2.5 !font-medium shadow-xs sm:px-3.5';

export default function SqlLabToolbar(props: IToolbarProps): ReactElement {
  const { tabs, activeId } = props;
  return (
    <div className="flex h-12 flex-none items-center gap-2 border-b border-gray-200 bg-white px-4">
      <Button
        variant="soft"
        size="sm"
        onClick={props.onOpenBrowser}
        className={clsx(SOFT, 'md:hidden')}
        aria-label="Source and schema"
      >
        <Database className="h-4 w-4" />
      </Button>
      {props.canSave && (
        <Button variant="soft" size="sm" onClick={props.onSave} className={SOFT} aria-label="Save">
          <Save className="h-4 w-4" />
          <span className="hidden sm:inline">Save</span>
        </Button>
      )}
      {props.canDataset && (
        <Button variant="soft" size="sm" onClick={props.onDataset} className={SOFT} aria-label="Dataset">
          <Plus className="h-4 w-4" />
          <span className="hidden sm:inline">Dataset</span>
        </Button>
      )}
      <span aria-hidden className="mx-2 hidden h-6 w-px flex-none bg-gray-200 sm:block" />

      <div
        role="tablist"
        aria-label="Query tabs"
        className="no-scrollbar flex min-w-0 items-center gap-1 overflow-x-auto py-1"
      >
        {tabs.map((tab) => (
          <TabChip
            key={tab.id}
            tab={tab}
            active={tab.id === activeId}
            closable={tab.id === activeId && tabs.length > 1}
            onSelect={() => props.onSelect(tab.id)}
            onClose={() => props.onClose(tab.id)}
            onRename={(title) => props.onRename(tab.id, title)}
          />
        ))}
      </div>
      <Tooltip label="New query tab" side="bottom">
        <button
          type="button"
          onClick={props.onAdd}
          aria-label="New query tab"
          className="grid h-8 w-8 flex-none place-items-center rounded-md text-gray-600 hover:bg-gray-100 hover:text-gray-900"
        >
          <Plus className="h-4 w-4" />
        </button>
      </Tooltip>

      <div className="ml-auto flex flex-none items-center gap-2">
        <Button
          variant="soft"
          size="sm"
          onClick={props.onShare}
          loading={props.busy.share}
          className={SOFT}
          aria-label="Share"
        >
          {!props.busy.share && <Share2 className="h-4 w-4" />}
          <span className="hidden sm:inline">Share</span>
        </Button>
        <Button variant="soft" size="sm" onClick={props.onExport} className={SOFT} aria-label="Export">
          <Download className="h-4 w-4" />
          <span className="hidden sm:inline">Export</span>
        </Button>
      </div>
    </div>
  );
}

interface ITabChipProps {
  tab: ISqlTab;
  active: boolean;
  closable: boolean;
  onSelect: () => void;
  onClose: () => void;
  onRename: (title: string) => void;
}

function TabChip({ tab, active, closable, onSelect, onClose, onRename }: ITabChipProps): ReactElement {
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

  const lastRun = lastRunLabel(tab.lastRunAt);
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

  const chip = (
    <button
      type="button"
      role="tab"
      aria-selected={active}
      onClick={onSelect}
      onDoubleClick={() => {
        setDraft(tab.title);
        setEditing(true);
      }}
      className={clsx(
        'flex h-8 min-w-0 items-center gap-1.5 text-[0.8125rem] whitespace-nowrap',
        closable ? 'pr-1 pl-2.5' : 'px-2.5'
      )}
    >
      <FileCode className="hidden h-3.5 w-3.5 flex-none sm:block" aria-hidden />
      <span className="truncate">{tab.title}</span>
    </button>
  );

  return (
    <div
      className={clsx(
        'flex max-w-[13.75rem] min-w-0 flex-none items-center rounded-md',
        active ? 'bg-blue-50 font-semibold text-blue-600' : 'text-gray-600 hover:bg-gray-100 hover:text-gray-900'
      )}
    >
      {lastRun ? (
        <Tooltip label={lastRun} side="bottom">
          {chip}
        </Tooltip>
      ) : (
        chip
      )}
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
