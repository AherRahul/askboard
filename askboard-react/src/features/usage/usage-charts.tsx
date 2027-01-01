/**
 * The two small charts of board usage (plan 13 3.16):
 *
 * - OpensChart: "Opens per day" in the usage dialog, two 2px lines (Members, Public link and embed) on one
 *   axis, slots 1 and 2 of the validated series palette in order, a legend naming both, a crosshair tooltip
 *   with the date and both counts, and a hidden table with the same numbers for screen readers.
 * - Sparkline: tiny bars of opens per day (the workspace usage table and the public link card). Each bar
 *   names its day and count on hover; the whole sparkline has a text label.
 *
 * Colours follow the app's light or dark look (the appearance setting puts `color-scheme: dark` on <html>).
 */
import { LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { SVGRenderer } from 'echarts/renderers';
import { ReactElement, useEffect, useMemo, useRef } from 'react';
import { chartTheme, CHART_FONT, IChartTheme } from '../../shared/utils/chart-theme';
import { scaled } from '../../shared/utils/ui-scale';
import { dayDate, sparkBars } from './usage-logic';

echarts.use([LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

/** The chart colours for the look in use right now. */
function currentChartTheme(): IChartTheme {
  const dark = document.documentElement.style.getPropertyValue('color-scheme') === 'dark';
  return chartTheme(dark ? 'dark' : 'light');
}

const shortDay = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const longDay = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric'
});

export interface IOpensDay {
  day: string;
  opens: number;
  public_opens: number;
}

const LINES = [
  { label: 'Members', value: (d: IOpensDay) => d.opens - d.public_opens },
  { label: 'Public link and embed', value: (d: IOpensDay) => d.public_opens }
];

export function OpensChart({ series }: { series: IOpensDay[] }): ReactElement {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const instance = echarts.init(box.current, undefined, { renderer: 'svg' });
    chart.current = instance;
    const observer = new ResizeObserver(() => instance.resize());
    observer.observe(box.current);
    return () => {
      observer.disconnect();
      instance.dispose();
      chart.current = null;
    };
  }, []);

  const option = useMemo(() => {
    const colors = currentChartTheme();
    const max = Math.max(1, ...series.map((d) => d.opens));
    return {
      animationDuration: 300,
      textStyle: { fontFamily: CHART_FONT, color: colors.muted },
      grid: { left: 8, right: 16, top: 12, bottom: 36, containLabel: true },
      legend: {
        bottom: 0,
        selectedMode: false,
        itemWidth: 22,
        itemHeight: 10,
        textStyle: { color: colors.muted, fontSize: scaled(12) },
        data: LINES.map((l) => l.label)
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: colors.tooltipBg,
        borderWidth: 0,
        textStyle: { color: colors.tooltipText, fontSize: scaled(12) },
        axisPointer: { type: 'line', lineStyle: { color: colors.muted, type: 'dashed' } },
        formatter: (params: { dataIndex: number; seriesName: string; value: number; color: string }[]) => {
          const day = series[params[0]?.dataIndex ?? 0];
          if (!day) return '';
          const rows = params
            .map(
              (p) =>
                `<div style="display:flex;gap:16px;justify-content:space-between"><span><span style="display:inline-block;width:8px;height:8px;border-radius:9px;margin-right:6px;background:${p.color}"></span>${p.seriesName}</span><b>${p.value}</b></div>`
            )
            .join('');
          return `<div style="font-weight:600;margin-bottom:4px">${longDay.format(dayDate(day.day))}</div>${rows}`;
        }
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: series.map((d) => shortDay.format(dayDate(d.day))),
        axisLine: { lineStyle: { color: colors.axis } },
        axisTick: { show: false },
        axisLabel: { color: colors.muted, fontSize: scaled(11) }
      },
      yAxis: {
        type: 'value',
        min: 0,
        max: max <= 4 ? 4 : undefined,
        minInterval: 1,
        splitLine: { lineStyle: { color: colors.grid } },
        axisLabel: { color: colors.muted, fontSize: scaled(11) }
      },
      series: LINES.map((line, i) => ({
        name: line.label,
        type: 'line',
        data: series.map(line.value),
        lineStyle: { width: 2, color: colors.series[i] },
        itemStyle: { color: colors.series[i], borderColor: colors.surface, borderWidth: 2 },
        symbol: 'circle',
        symbolSize: 8,
        // Dots only for a week or less: on 30+ days they crowd the line; the hover crosshair marks the day.
        showSymbol: series.length <= 7,
        emphasis: { scale: 1.25 }
      }))
    };
  }, [series]);

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true });
  }, [option]);

  const total = series.reduce((sum, d) => sum + d.opens, 0);
  return (
    <>
      <div
        ref={box}
        className="h-56 w-full"
        role="img"
        aria-label={`Opens per day: ${total} opens over ${series.length} days.`}
      />
      <table className="sr-only">
        <caption>Opens per day</caption>
        <thead>
          <tr>
            <th scope="col">Day</th>
            {LINES.map((l) => (
              <th key={l.label} scope="col">
                {l.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {series.map((d) => (
            <tr key={d.day}>
              <th scope="row">{longDay.format(dayDate(d.day))}</th>
              {LINES.map((l) => (
                <td key={l.label}>{l.value(d)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** Opens per day as tiny bars; `days` are the matching dates ("2026-12-25"), oldest first. */
export function Sparkline({
  values,
  days,
  width = 96,
  height = 24,
  label
}: {
  values: number[];
  days?: string[];
  width?: number;
  height?: number;
  label: string;
}): ReactElement {
  const colors = currentChartTheme();
  const bars = sparkBars(values, width, height);
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={label}
      className="block"
    >
      {bars.map((bar, i) => (
        <rect
          key={i}
          x={bar.x}
          y={bar.y}
          width={bar.width}
          height={bar.height}
          rx={Math.min(1, bar.width / 2)}
          fill={bar.value === 0 ? colors.grid : colors.series[0]}
        >
          <title>
            {days?.[i] ? `${shortDay.format(dayDate(days[i]))}: ` : ''}
            {bar.value} {bar.value === 1 ? 'open' : 'opens'}
          </title>
        </rect>
      ))}
    </svg>
  );
}
