/**
 * The tile that stands for an integration: two or three letters in the heading face for a named product
 * ("Pg", "BQ", "GPT"), or a line icon for a family ("File uploads", "Any MCP client"). No third-party logos are
 * drawn, only our own neutral monograms.
 *
 * The tile's colours say which group it belongs to, so the index reads at a glance: ink for databases, an ink
 * outline for warehouses and engines, saffron-soft for apps, paper for files and APIs, saffron for the channels
 * answers go out on, and ink with saffron letters for AI. Always decorative: the name is written beside it.
 */
import clsx from 'clsx';
import { ReactElement } from 'react';
import { IIntegration, IntegrationGroupKey } from '../content/integrations';
import { SiteIcon } from './icons';

const TONES: Record<IntegrationGroupKey, string> = {
  databases: 'bg-ink text-white',
  warehouses: 'border-2 border-ink bg-white text-ink',
  apps: 'border border-saffron/60 bg-saffron-soft text-saffron-ink',
  files: 'border border-ink/15 bg-paper-deep text-ink',
  delivery: 'bg-saffron text-ink',
  ai: 'bg-ink text-saffron'
};

const SIZES = {
  sm: {
    box: 'h-10 w-10 rounded-lg',
    letters: 'text-[0.82rem]',
    three: 'text-[0.68rem]',
    icon: 'h-[1.1rem] w-[1.1rem]'
  },
  md: { box: 'h-12 w-12 rounded-xl', letters: 'text-[1rem]', three: 'text-[0.8rem]', icon: 'h-5 w-5' },
  lg: { box: 'h-16 w-16 rounded-2xl', letters: 'text-[1.4rem]', three: 'text-[1.08rem]', icon: 'h-7 w-7' }
};

export function IntegrationMark({
  item,
  size = 'md',
  className
}: {
  item: Pick<IIntegration, 'group' | 'mark'>;
  size?: keyof typeof SIZES;
  className?: string;
}): ReactElement {
  const dims = SIZES[size];
  return (
    <span
      aria-hidden="true"
      className={clsx('grid flex-none place-items-center select-none', dims.box, TONES[item.group], className)}
    >
      {'letters' in item.mark ? (
        <span
          className={clsx(
            'font-brand leading-none font-bold tracking-[-0.03em]',
            item.mark.letters.length > 2 ? dims.three : dims.letters
          )}
        >
          {item.mark.letters}
        </span>
      ) : (
        <SiteIcon name={item.mark.icon} className={dims.icon} />
      )}
    </span>
  );
}
