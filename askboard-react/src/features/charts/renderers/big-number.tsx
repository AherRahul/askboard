/**
 * Big Number (plan 04, section 3.13.16), the card: the label, the value large, the delta, the secondary
 * metric, a progress bar, the sparkline and the footer, in one of four layouts (compact, standard, hero,
 * split). The value font follows the card's width (container query units), so a small tile and a
 * full-screen view both read well. What it shows is worked out in big-number-model.ts.
 */
import clsx from 'clsx';
import { useMemo, type ReactElement } from 'react';
import type { IChartTheme } from '../../../shared/utils/chart-theme';
import { scaled } from '../../../shared/utils/ui-scale';
import { bigNumberModel, sparklineOption } from './big-number-model';
import type { ChartConfig, IChartReply } from './chart-view';
import { planColumns, valueColumns } from './columns';
import { EChartBox } from './echart-box';
import { readPeriodToDate, readString, valueFormatter, type IRenderContext, type Option } from './option-kit';
import { useBoxSize } from './use-box-size';

interface IBigNumberProps {
  reply: IChartReply;
  config: ChartConfig;
  theme: IChartTheme;
  locale?: string;
  currency?: string;
}

/** The value's font size per layout: it follows the card's width (cqw), between a floor and a ceiling. */
const VALUE_SIZES: Record<string, string> = {
  compact: 'clamp(1.5rem,9cqw,2.5rem)',
  standard: 'clamp(2rem,13cqw,3.75rem)',
  hero: 'clamp(2.5rem,19cqw,6rem)',
  split: 'clamp(1.75rem,9cqw,3.25rem)'
};

/** About how wide one character of the value is, as a share of the font size (digits, signs and separators). */
const CHAR_WIDTH_EM = 0.62;

/**
 * The layout's size, made smaller when the value has too many characters to fit the card at that size: a long
 * figure such as "$1,32,57,600" in the hero layout used to be cut off ("$1,32,5..."). The figure gets the
 * card's full width, or half of it in the split layout (the sparkline has the other half).
 */
function valueFontSize(layout: string, text: string): string {
  const characters = Math.max([...text].length, 4);
  const share = layout === 'split' ? 50 : 100;
  const fit = (share / (characters * CHAR_WIDTH_EM)).toFixed(2);
  return `min(${VALUE_SIZES[layout] ?? VALUE_SIZES.standard}, ${fit}cqw)`;
}

/** Shortest sparkline worth drawing, in px. */
const MIN_SPARK_HEIGHT = 28;

/**
 * The trend line takes the height left under the figures. On a short card (a small dashboard tile) there
 * may be almost none: then it is left out rather than squashed into a sliver.
 */
function Sparkline({ option, label, className }: { option: Option; label: string; className: string }) {
  const [box, size] = useBoxSize<HTMLDivElement>();
  return (
    <div ref={box} className={className}>
      {size !== null && size.height >= MIN_SPARK_HEIGHT && <EChartBox option={option} label={label} />}
    </div>
  );
}

export function BigNumber({ reply, config, theme, locale, currency }: IBigNumberProps): ReactElement {
  const ctx = useMemo<IRenderContext>(
    () => ({
      chartType: 'big_number',
      rows: reply.rows,
      columns: reply.columns,
      config,
      metricFormats: reply.metricFormats,
      labels: reply.labels,
      periodToDate: readPeriodToDate(reply.periodToDate),
      theme,
      locale,
      currency,
      px: scaled
    }),
    [reply, config, theme, locale, currency]
  );
  const model = useMemo(() => bigNumberModel(ctx), [ctx]);
  const spark = useMemo(() => {
    if (!model.spark) return null;
    const plan = planColumns('big_number', config, reply.columns);
    const format = valueFormatter(ctx, valueColumns(plan, 'y')[0]?.column, 'compact');
    return sparklineOption(ctx, model, format);
  }, [ctx, model, config, reply.columns]);

  const layout = ['compact', 'standard', 'hero', 'split'].includes(String(config.bigNumberLayout))
    ? String(config.bigNumberLayout)
    : 'standard';
  const alignment = readString(config, 'bigNumberAlignment', 'left');
  const align =
    alignment === 'center'
      ? 'items-center text-center'
      : alignment === 'right'
        ? 'items-end text-right'
        : 'items-start text-left';
  const tone = model.delta?.tone === 'good' ? theme.good : model.delta?.tone === 'bad' ? theme.bad : theme.muted;
  const valueText = model.value ?? readString(config, 'bigNumberEmptyText', '-');

  const figures = (
    <div className={clsx('flex min-w-0 flex-col gap-1', align)}>
      {/* A dashboard tile that shows its own title sets bigNumberShowLabel: false, so the name isn't said twice. */}
      {model.label && config.bigNumberShowLabel !== false && (
        <p className="max-w-full truncate text-sm font-medium" style={{ color: theme.muted }}>
          {model.label}
        </p>
      )}
      <p
        className="max-w-full truncate leading-none font-semibold tabular-nums"
        style={{ color: theme.ink, fontSize: valueFontSize(layout, valueText) }}
      >
        {valueText}
      </p>
      {model.subText && (
        <p className="text-sm" style={{ color: theme.muted }}>
          {model.subText}
        </p>
      )}
      {model.delta && (
        <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
          <span className="font-semibold tabular-nums" style={{ color: tone }}>
            {model.delta.text}
          </span>
          {model.delta.against && <span style={{ color: theme.muted }}>{model.delta.against}</span>}
        </p>
      )}
      {model.secondary && (
        <p className="text-sm" style={{ color: theme.muted }}>
          {model.secondary}
        </p>
      )}
      {model.progress && (
        <div className="mt-1 w-full max-w-xs">
          <div className="h-1.5 w-full overflow-hidden rounded-full" style={{ backgroundColor: theme.grid }}>
            <div
              className="h-full rounded-full"
              style={{ width: `${model.progress.share * 100}%`, backgroundColor: model.color }}
            />
          </div>
          <p className="mt-1 text-xs" style={{ color: theme.muted }}>
            {model.progress.text}
          </p>
        </div>
      )}
    </div>
  );
  const sparkline = spark && (
    <Sparkline
      option={spark}
      label={`${model.label || 'Value'} over time`}
      className={clsx('min-h-0', layout === 'split' ? 'h-full min-h-[3rem]' : layout === 'compact' ? 'h-10' : 'flex-1')}
    />
  );

  return (
    <div className="@container flex h-full w-full min-w-0 flex-col gap-3">
      {layout === 'split' ? (
        <div className="grid min-h-0 flex-1 grid-cols-2 items-center gap-4">
          {figures}
          {sparkline}
        </div>
      ) : (
        <>
          {figures}
          {sparkline}
        </>
      )}
      {(model.freshness || model.footer) && (
        <div className={clsx('flex flex-col gap-0.5 text-xs', align)} style={{ color: theme.muted }}>
          {model.freshness && <p>{model.freshness}</p>}
          {model.footer && <p>{model.footer}</p>}
        </div>
      )}
    </div>
  );
}
