import { CSSProperties, FC, ReactElement, ReactNode, useState } from 'react';
import { SERIES_COLORS, TOOLTIP_BG } from '../../../shared/utils/chart-theme';
import { IPreviewExample } from './preview-examples';

/*
 * The small bar and line charts on the site's example boards (the home hero, the feature stages), drawn in
 * HTML and SVG so they stay crisp at any width and can animate in. They follow the same rules as the app's
 * charts: one series in the brand cobalt, thin marks, recessive gridlines, text in the ink colours (never the
 * series colour), and a hover read-out on every mark. Each chart is also summed up for screen readers in its
 * aria-label.
 */

const COBALT = SERIES_COLORS[0];

/** every example chart is drawn in a body this tall, so switching examples never makes the page jump */
export const PREVIEW_CHART_HEIGHT = 'h-44';

/** where a tooltip sits against its mark: centred, or pinned to one side at the plot's edges */
type TipAlign = 'start' | 'center' | 'end';

const tipAlignFor = (index: number, total: number): TipAlign => {
  if (index === 0) return 'start';
  if (index === total - 1) return 'end';
  return 'center';
};

const TIP_SHIFT: Record<TipAlign, string> = {
  start: '-translate-x-3',
  center: '-translate-x-1/2',
  end: '-translate-x-[calc(100%_-_0.75rem)]'
};

interface IChartTip {
  label: string;
  value: string;
  align: TipAlign;
  style: CSSProperties;
}

/** the read-out shown while a mark is hovered: an ink panel, the label muted, the value white */
const ChartTip: FC<IChartTip> = ({ label, value, align, style }): ReactElement => (
  <span
    className={`pointer-events-none absolute z-10 rounded-md px-2 py-1 text-[0.6875rem] leading-tight whitespace-nowrap text-white ${TIP_SHIFT[align]}`}
    style={{ background: TOOLTIP_BG, ...style }}
  >
    <span className="block text-white/70">{label}</span>
    <span className="block font-semibold tabular-nums">{value}</span>
  </span>
);

interface IChartFrame {
  max: number;
  ticks: number[];
  format: (value: number) => string;
  children: ReactNode;
  xLabels: ReactNode;
}

/** the y-axis labels and gridlines that the bar and line examples share */
const ChartFrame: FC<IChartFrame> = ({ max, ticks, format, children, xLabels }): ReactElement => (
  <div className="grid grid-cols-[2.75rem_minmax(0,1fr)] gap-x-2 pt-2">
    <div className="relative h-36">
      {ticks.map((tick) => (
        <span
          key={tick}
          className="absolute right-0 translate-y-1/2 text-[0.625rem] text-gray-500 tabular-nums"
          style={{ bottom: `${(tick / max) * 100}%` }}
        >
          {format(tick)}
        </span>
      ))}
    </div>
    <div className="relative h-36">
      {ticks.map((tick) => (
        <span
          key={tick}
          aria-hidden="true"
          className={`absolute inset-x-0 h-px ${tick === 0 ? 'bg-gray-300' : 'bg-gray-100'}`}
          style={{ bottom: `${(tick / max) * 100}%` }}
        />
      ))}
      {children}
    </div>
    <span />
    <div className="mt-1.5 h-4">{xLabels}</div>
  </div>
);

/** a plain-language summary of the chart for screen readers */
const summarise = (example: IPreviewExample): string =>
  `${example.title}. ${example.points.map((point) => `${point.label}: ${example.format(point.value)}`).join(', ')}.`;

interface IPreviewChart {
  example: IPreviewExample;
}

/** one series, so every bar is cobalt; only the leader carries a value until a bar is hovered */
export const PreviewBarChart: FC<IPreviewChart> = ({ example }): ReactElement => {
  const [hovered, setHovered] = useState<number | null>(null);
  const { points, format } = example;
  const max = example.scale?.max ?? 450;
  const leader = points.reduce((best, point, index) => (point.value > points[best].value ? index : best), 0);

  return (
    <div role="img" aria-label={summarise(example)}>
      <ChartFrame
        max={max}
        ticks={example.scale?.ticks ?? [0, 150, 300, 450]}
        format={(tick) => (tick === 0 ? '0' : format(tick))}
        xLabels={
          <div className="flex gap-3 px-2">
            {points.map((point) => (
              <span key={point.label} className="min-w-0 flex-1 truncate text-center text-[0.625rem] text-gray-500">
                {point.label}
              </span>
            ))}
          </div>
        }
      >
        <div className="absolute inset-0 flex items-end gap-3 px-2" onMouseLeave={() => setHovered(null)}>
          {points.map((point, index) => {
            const height = `${(point.value / max) * 100}%`;
            return (
              // the whole column is the hover target, so thin bars are easy to hit
              <div
                key={point.label}
                className="relative flex h-full min-w-0 flex-1 items-end justify-center"
                onMouseEnter={() => setHovered(index)}
              >
                <div
                  className="ai-anim-grow w-full max-w-9 rounded-t-[0.25rem] transition-colors"
                  style={{
                    height,
                    background: hovered === index ? '#0034bb' : COBALT,
                    animationDelay: `${index * 70}ms`
                  }}
                />
                {hovered === index && (
                  <ChartTip
                    label={point.label}
                    value={format(point.value)}
                    align={tipAlignFor(index, points.length)}
                    style={{ bottom: `calc(${height} + 8px)`, left: '50%' }}
                  />
                )}
                {hovered === null && index === leader && (
                  <span
                    className="ai-anim-fade absolute text-[0.6875rem] font-semibold text-gray-900 tabular-nums"
                    style={{ bottom: `calc(${height} + 4px)`, animationDelay: '500ms' }}
                  >
                    {format(point.value)}
                  </span>
                )}
              </div>
            );
          })}
        </div>
      </ChartFrame>
    </div>
  );
};

/** a 2px cobalt line revealed from the left, 8px markers with a white ring, and a crosshair on hover */
export const PreviewLineChart: FC<IPreviewChart> = ({ example }): ReactElement => {
  const [hovered, setHovered] = useState<number | null>(null);
  const { points, format } = example;
  const max = example.scale?.max ?? 1200;
  const step = 100 / (points.length - 1);
  const xOf = (index: number): number => index * step;
  const yOf = (value: number): number => (value / max) * 100;
  const path = points
    .map((point, index) => `${index === 0 ? 'M' : 'L'}${xOf(index)},${100 - yOf(point.value)}`)
    .join(' ');
  const last = points.length - 1;

  return (
    <div role="img" aria-label={summarise(example)}>
      <ChartFrame
        max={max}
        ticks={example.scale?.ticks ?? [0, 400, 800, 1200]}
        format={format}
        xLabels={
          <div className="relative mx-3 h-full">
            {points.map((point, index) => (
              <span
                key={point.label}
                className="absolute -translate-x-1/2 text-[0.625rem] text-gray-500"
                style={{ left: `${xOf(index)}%` }}
              >
                {/* each quarter's first month and December, so the labels never crowd on a phone */}
                {index % 3 === 0 || index === last ? point.label : ''}
              </span>
            ))}
          </div>
        }
      >
        <div className="absolute inset-0 mx-3" onMouseLeave={() => setHovered(null)}>
          {hovered !== null && (
            <span
              aria-hidden="true"
              className="absolute inset-y-0 w-px bg-gray-300"
              style={{ left: `${xOf(hovered)}%` }}
            />
          )}
          <svg
            className="ai-anim-reveal absolute inset-0 h-full w-full overflow-visible"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            <path
              d={path}
              fill="none"
              stroke={COBALT}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          {points.map((point, index) => (
            <span
              key={point.label}
              aria-hidden="true"
              className={`ai-anim-fade absolute -translate-x-1/2 translate-y-1/2 rounded-full ring-2 ring-white ${
                hovered === index ? 'h-3 w-3' : 'h-2 w-2'
              }`}
              style={{
                left: `${xOf(index)}%`,
                bottom: `${yOf(point.value)}%`,
                background: COBALT,
                animationDelay: `${250 + index * 45}ms`
              }}
            />
          ))}
          {/* the latest value is labelled at the end of the line until another point is hovered */}
          {hovered === null && (
            <span
              className="ai-anim-fade absolute -translate-x-full text-[0.6875rem] font-semibold text-gray-900 tabular-nums"
              style={{ left: '100%', bottom: `calc(${yOf(points[last].value)}% + 8px)`, animationDelay: '900ms' }}
            >
              {format(points[last].value)}
            </span>
          )}
          {points.map((point, index) => (
            // a hit area one step wide around each point, so the nearest point answers the pointer
            <span
              key={point.label}
              className="absolute inset-y-0"
              style={{ left: `${xOf(index) - step / 2}%`, width: `${step}%` }}
              onMouseEnter={() => setHovered(index)}
            />
          ))}
          {hovered !== null && (
            <ChartTip
              label={points[hovered].label}
              value={format(points[hovered].value)}
              align={tipAlignFor(hovered, points.length)}
              style={{ left: `${xOf(hovered)}%`, bottom: `calc(${yOf(points[hovered].value)}% + 12px)` }}
            />
          )}
        </div>
      </ChartFrame>
    </div>
  );
};
