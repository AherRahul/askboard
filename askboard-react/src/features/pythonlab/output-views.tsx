/**
 * Outputs other than tables (plan 11, 3.12): a Matplotlib or seaborn PNG, a Plotly figure (lazily loaded), text in
 * a monospace block, JSON as a collapsible tree. Also the chips that pick an output when a run made several.
 */
import { useQuery } from '@tanstack/react-query';
import clsx from 'clsx';
import { Braces, ChartColumn, Image as ImageIcon, LucideIcon, Table, Type } from 'lucide-react';
import { lazy, ReactElement, ReactNode, Suspense } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { ArtifactKind, artifactDownloadUrl, getArtifactText, IArtifact } from './pythonlab-api';
import { MONO_STACK } from './pythonlab-logic';

const PlotlyView = lazy(() => import('./plotly-view'));

const KIND_ICON: Record<ArtifactKind, LucideIcon> = {
  dataframe: Table,
  image: ImageIcon,
  plotly: ChartColumn,
  text: Type,
  json: Braces
};

/** One chip per output, in the order lab.output was called; the first is selected after a run. */
export function OutputChips({
  artifacts,
  selected,
  onSelect
}: {
  artifacts: IArtifact[];
  selected: string | null;
  onSelect: (id: string) => void;
}): ReactElement {
  return (
    <div role="tablist" aria-label="Outputs" className="flex flex-none flex-wrap gap-1.5 px-6 pt-2.5">
      {artifacts.map((artifact) => {
        const Icon = KIND_ICON[artifact.kind] ?? Braces;
        const active = artifact.id === selected;
        return (
          <button
            key={artifact.id}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onSelect(artifact.id)}
            className={clsx(
              'flex h-7 max-w-[15rem] items-center gap-1.5 rounded-full border px-2.5 text-xs',
              active
                ? 'border-blue-600 bg-blue-50 font-semibold text-blue-600'
                : 'border-gray-200 bg-white text-gray-700 hover:bg-gray-50'
            )}
          >
            <Icon className="h-3.5 w-3.5 flex-none" aria-hidden />
            <span className="truncate">{artifact.name}</span>
          </button>
        );
      })}
    </div>
  );
}

function Busy(): ReactElement {
  return (
    <div className="grid flex-1 place-items-center py-10">
      <Spinner className="h-5 w-5 text-blue-600" />
    </div>
  );
}

function Failed({ children }: { children: ReactNode }): ReactElement {
  return (
    <div className="p-4">
      <p role="alert" className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm text-red-700">
        {children}
      </p>
    </div>
  );
}

/** A text or JSON output's content: the preview when it holds all of it, else the file. */
function useArtifactText(artifact: IArtifact) {
  return useQuery({
    queryKey: ['pythonlab', 'artifact-text', artifact.id],
    queryFn: () => getArtifactText(artifact.id),
    staleTime: Infinity,
    retry: false
  });
}

function TextView({ artifact }: { artifact: IArtifact }): ReactElement {
  const content = useArtifactText(artifact);
  if (content.isPending) return <Busy />;
  if (content.isError) return <Failed>{content.error.message}</Failed>;
  return (
    <div className="min-h-0 flex-1 overflow-auto p-4">
      <pre
        style={{ fontFamily: MONO_STACK }}
        className="min-h-full rounded-xl border border-gray-200 bg-gray-50 p-4 text-[0.8125rem] leading-relaxed whitespace-pre-wrap text-gray-900"
      >
        {content.data}
      </pre>
    </div>
  );
}

function JsonView({ artifact }: { artifact: IArtifact }): ReactElement {
  const content = useArtifactText(artifact);
  if (content.isPending) return <Busy />;
  if (content.isError) return <Failed>{content.error.message}</Failed>;
  let value: unknown;
  try {
    value = JSON.parse(content.data);
  } catch {
    value = content.data;
  }
  return (
    <div
      role="tree"
      aria-label={artifact.name}
      style={{ fontFamily: MONO_STACK }}
      className="min-h-0 flex-1 overflow-auto p-4 text-[0.8125rem] leading-relaxed text-gray-900"
    >
      <JsonNode value={value} depth={0} />
    </div>
  );
}

const leaf = (value: unknown): ReactElement => {
  if (value === null) return <span className="text-gray-500">null</span>;
  if (typeof value === 'string') return <span className="text-red-700">{JSON.stringify(value)}</span>;
  if (typeof value === 'number') return <span className="text-green-600">{String(value)}</span>;
  if (typeof value === 'boolean') return <span className="text-blue-600">{String(value)}</span>;
  return <span>{String(value)}</span>;
};

/** One level of the tree: objects and arrays fold (open to two levels), everything else is a value. */
function JsonNode({ value, depth, label }: { value: unknown; depth: number; label?: string }): ReactElement {
  const prefix = label !== undefined ? <span className="text-gray-700">{label}: </span> : null;
  if (value === null || typeof value !== 'object') {
    return (
      <div role="treeitem" aria-selected={false} className="pl-4">
        {prefix}
        {leaf(value)}
      </div>
    );
  }
  const entries = Array.isArray(value)
    ? value.map((item, index) => [String(index), item] as const)
    : Object.entries(value as Record<string, unknown>);
  const [open, close] = Array.isArray(value) ? ['[', ']'] : ['{', '}'];
  return (
    <details open={depth < 2} role="treeitem" aria-selected={false} className="pl-4">
      <summary className="-ml-4 cursor-pointer list-inside text-gray-700 select-none">
        {prefix}
        {open}
        <span className="text-gray-400">
          {' '}
          {entries.length} {entries.length === 1 ? 'item' : 'items'}{' '}
        </span>
        {close}
      </summary>
      <div role="group">
        {entries.map(([key, item]) => (
          <JsonNode key={key} value={item} depth={depth + 1} label={key} />
        ))}
      </div>
    </details>
  );
}

/** The selected non-table output. */
export function OtherOutput({ artifact }: { artifact: IArtifact }): ReactElement {
  if (artifact.kind === 'image') {
    return (
      <div className="flex min-h-0 flex-1 justify-center overflow-auto bg-white p-4">
        <img src={artifactDownloadUrl(artifact.id)} alt={artifact.name} className="h-auto max-w-full object-contain" />
      </div>
    );
  }
  if (artifact.kind === 'plotly') {
    return (
      <Suspense fallback={<Busy />}>
        <PlotlyView artifactId={artifact.id} name={artifact.name} />
      </Suspense>
    );
  }
  if (artifact.kind === 'json') return <JsonView artifact={artifact} />;
  return <TextView artifact={artifact} />;
}
