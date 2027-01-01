/**
 * The box a chart is drawn in: it starts an ECharts instance, keeps it sized to its parent, applies each
 * new option in full and disposes of the instance when it goes away. A click on a mark is reported with
 * the mark's name and value (dashboards turn it into a cross-filter).
 */
import clsx from 'clsx';
import { useEffect, useRef, type ReactElement } from 'react';
import { echarts, type EChart } from './echarts-setup';
import type { Option } from './option-kit';

export type { EChart };

/** A clicked mark: its category or region name, its series, its raw value, and whether Ctrl/Cmd was held. */
export interface IChartPick {
  name: string;
  seriesName?: string;
  value?: unknown;
  additive: boolean;
}

interface IEChartBoxProps {
  option: Option;
  /** what the chart shows, for screen readers (the data itself is in a hidden table next to it) */
  label: string;
  className?: string;
  /** the chart instance once it exists (and null once it is gone), for controls such as map zoom */
  onChart?: (chart: EChart | null) => void;
  onPick?: (pick: IChartPick) => void;
}

interface IClickParams {
  name?: unknown;
  seriesName?: unknown;
  value?: unknown;
  event?: { event?: { ctrlKey?: boolean; metaKey?: boolean } };
}

export function EChartBox({ option, label, className, onChart, onPick }: IEChartBoxProps): ReactElement {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<EChart | null>(null);
  const report = useRef(onChart);
  const pick = useRef(onPick);
  useEffect(() => {
    report.current = onChart;
    pick.current = onPick;
  });

  useEffect(() => {
    if (!box.current) return;
    const instance = echarts.init(box.current, undefined, { renderer: 'svg' });
    chart.current = instance;
    report.current?.(instance);
    instance.on('click', (raw) => {
      const params = raw as IClickParams;
      const native = params.event?.event;
      pick.current?.({
        name: String(params.name ?? ''),
        seriesName: typeof params.seriesName === 'string' ? params.seriesName : undefined,
        value: params.value,
        additive: !!(native?.ctrlKey || native?.metaKey)
      });
    });
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => instance.resize());
    observer?.observe(box.current);
    return () => {
      observer?.disconnect();
      instance.dispose();
      chart.current = null;
      report.current?.(null);
    };
  }, []);

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true, lazyUpdate: true });
  }, [option]);

  return (
    <div
      ref={box}
      className={clsx('h-full w-full', onPick && 'cursor-pointer', className)}
      role="img"
      aria-label={label}
    />
  );
}
