/**
 * A Plotly output (plan 11, 3.12): the figure JSON drawn with plotly.js-dist-min, which is about 4.5 MB, so it is
 * loaded only when a Plotly output is shown: `const PlotlyView = lazy(() => import('./plotly-view'))`.
 */
import { ReactElement, useEffect, useRef, useState } from 'react';
import { Spinner } from '../../shared/ui/spinner';
import { getPlotlyFigure } from './pythonlab-api';

interface IFigure {
  data?: unknown[];
  layout?: Record<string, unknown>;
  frames?: unknown[];
}

interface IPlotly {
  newPlot: (root: HTMLElement, data: unknown[], layout?: unknown, config?: unknown) => Promise<unknown>;
  purge: (root: HTMLElement) => void;
}

export default function PlotlyView({ artifactId, name }: { artifactId: string; name: string }): ReactElement {
  const root = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [error, setError] = useState('');

  useEffect(() => {
    let live = true;
    const node = root.current;
    let plotly: IPlotly | null = null;
    setState('loading');
    Promise.all([import('plotly.js-dist-min'), getPlotlyFigure(artifactId)])
      .then(async ([module, figure]) => {
        if (!live || !node) return;
        plotly = ((module as { default?: IPlotly }).default ?? module) as IPlotly;
        const value = (figure ?? {}) as IFigure;
        await plotly.newPlot(
          node,
          value.data ?? [],
          { autosize: true, margin: { t: 40, r: 24, b: 48, l: 56 }, ...(value.layout ?? {}) },
          { responsive: true, displaylogo: false }
        );
        if (live) setState('ready');
      })
      .catch((failure: unknown) => {
        if (!live) return;
        setError(failure instanceof Error ? failure.message : String(failure));
        setState('error');
      });
    return () => {
      live = false;
      if (plotly && node) plotly.purge(node);
    };
  }, [artifactId]);

  return (
    <div className="relative min-h-0 flex-1 overflow-auto p-4">
      {state === 'loading' && (
        <p className="absolute inset-0 grid place-items-center">
          <Spinner className="h-5 w-5 text-blue-600" />
        </p>
      )}
      {state === 'error' && (
        <p role="alert" className="rounded-lg border border-red-200 bg-red-100/60 p-4 text-sm text-red-700">
          {error}
        </p>
      )}
      <div ref={root} role="img" aria-label={name} className="h-full min-h-[16rem] w-full" />
    </div>
  );
}
