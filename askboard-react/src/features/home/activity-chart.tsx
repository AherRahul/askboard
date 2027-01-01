/**
 * "Query activity" on Home (plan 00, 3.20 item 5): queries run each day of the last 30, by outcome.
 *
 * One point per day that had queries (quiet days are left out rather than drawn as zeros, so the line
 * only joins real readings), a 2 px line per outcome with hollow dots, a dashed grid, the y axis from the smallest to the
 * largest count, and a tooltip with the date and both counts. Colours are the first two slots of the
 * validated series palette, in order. A hidden table gives screen readers the same numbers.
 */
import { LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import * as echarts from 'echarts/core';
import { SVGRenderer } from 'echarts/renderers';
import { ReactElement, useEffect, useMemo, useRef } from 'react';
import { Schemas } from '../../shared/api/client';
import { scaled } from '../../shared/utils/ui-scale';
import { appChartMode, CHART_FONT, chartTheme, SERIES_COLORS } from '../../shared/utils/chart-theme';
import { activityRange, localDate } from './home-logic';

echarts.use([LineChart, GridComponent, LegendComponent, TooltipComponent, SVGRenderer]);

export type ActivityDay = Schemas['ActivityDay'];

export const OUTCOMES = [
  { key: 'success', label: 'Succeeded', color: SERIES_COLORS[0] },
  { key: 'failed', label: 'Failed', color: SERIES_COLORS[1] }
] as const;

export type Outcome = (typeof OUTCOMES)[number]['key'];

const shortDay = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const longDay = new Intl.DateTimeFormat(undefined, {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric'
});

export default function ActivityChart({
  activity,
  shown
}: {
  activity: ActivityDay[];
  shown: Record<Outcome, boolean>;
}): ReactElement {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  // Draw once, then follow the box's size.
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
    const visible = OUTCOMES.filter((outcome) => shown[outcome.key]);
    const range = activityRange(activity.flatMap((day) => visible.map((outcome) => day[outcome.key])));
    // light or dark chart colours by the app's look (a dark theme drew bright grid lines and dim labels before)
    const colors = chartTheme(appChartMode());
    return {
      animationDuration: 400,
      textStyle: { fontFamily: CHART_FONT, color: colors.muted },
      grid: { left: 8, right: 16, top: 16, bottom: 40, containLabel: true },
      legend: {
        bottom: 0,
        selectedMode: false,
        // a line series' default key is its line with a dot on it
        itemWidth: 22,
        itemHeight: 10,
        textStyle: { color: colors.muted, fontSize: scaled(12) },
        data: visible.map((outcome) => outcome.label)
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: colors.tooltipBg,
        borderWidth: 0,
        textStyle: { color: colors.tooltipText, fontSize: scaled(12) },
        axisPointer: { type: 'line', lineStyle: { color: colors.muted, type: 'dashed' } },
        formatter: (params: { dataIndex: number; seriesName: string; value: number; color: string }[]) => {
          const day = activity[params[0]?.dataIndex ?? 0];
          if (!day) return '';
          const rows = params
            .map(
              (point) =>
                `<div style="display:flex;gap:16px;justify-content:space-between"><span><span style="display:inline-block;width:8px;height:8px;border-radius:9px;margin-right:6px;background:${point.color}"></span>${point.seriesName}</span><b>${point.value}</b></div>`
            )
            .join('');
          return `<div style="font-weight:600;margin-bottom:4px">${longDay.format(localDate(day.date))}</div>${rows}`;
        }
      },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: activity.map((day) => shortDay.format(localDate(day.date))),
        axisLine: { lineStyle: { color: colors.grid } },
        axisTick: { show: false },
        axisLabel: { color: colors.muted, fontSize: scaled(11) }
      },
      yAxis: {
        type: 'value',
        min: range.min,
        max: range.max,
        // counts of queries: whole numbers only (an empty month drew 0, 0.2, 0.4... up to 1)
        minInterval: 1,
        splitLine: { lineStyle: { color: colors.grid, type: 'dashed' } },
        axisLabel: { color: colors.muted, fontSize: scaled(11) }
      },
      series: visible.map((outcome) => {
        // the same palette slot as outcome.color, re-stepped for a dark card when the look is dark
        const color = colors.series[OUTCOMES.indexOf(outcome)];
        return {
          name: outcome.label,
          type: 'line',
          data: activity.map((day) => day[outcome.key]),
          lineStyle: { width: 2, color },
          itemStyle: { color: colors.surface, borderColor: color, borderWidth: 2 },
          symbol: 'circle',
          symbolSize: 8,
          emphasis: { scale: 1.25 }
        };
      })
    };
  }, [activity, shown]);

  useEffect(() => {
    chart.current?.setOption(option, { notMerge: true });
  }, [option]);

  const total = activity.reduce((sum, day) => sum + day.count, 0);
  return (
    <>
      <div
        ref={box}
        className="h-64 w-full"
        role="img"
        aria-label={`Query activity: ${total} queries over ${activity.length} days with queries.`}
      />
      <table className="sr-only">
        <caption>Each day's queries, the ones that worked and the ones that failed</caption>
        <thead>
          <tr>
            <th scope="col">Day</th>
            <th scope="col">Succeeded</th>
            <th scope="col">Failed</th>
          </tr>
        </thead>
        <tbody>
          {activity.map((day) => (
            <tr key={day.date}>
              <th scope="row">{longDay.format(localDate(day.date))}</th>
              <td>{day.success}</td>
              <td>{day.failed}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
