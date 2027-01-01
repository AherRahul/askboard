import clsx from 'clsx';
import { FC, ReactElement } from 'react';
import { LOGO_SRC, PRODUCT_NAME } from '../brand';

interface IBrandLogo {
  /** 'light' on white surfaces (the website header, the app chrome), 'dark' on navy surfaces */
  tone?: 'light' | 'dark';
  /** 'md' for the website and the sign-in pages, 'sm' for the app's sidebar and phone menu */
  size?: 'sm' | 'md';
  className?: string;
}

/**
 * The product's mark: the Askboard icon (a question bubble holding a small bar chart) and the "Askboard"
 * wordmark in the ink. The maker's byline ("by AlgoInsight") is not part of the logo: it appears once, in
 * the footers (PRODUCT_FULL_NAME).
 */
const BrandLogo: FC<IBrandLogo> = ({ tone = 'light', size = 'md', className }): ReactElement => (
  // `flex`, not `inline-flex`: inside a link an inline box sits on the text baseline, and the room the line keeps
  // for descenders below it pushed the logo ~3px above the centre line of the headers.
  <span className={clsx('flex min-w-0 items-center', size === 'md' ? 'gap-2.5' : 'gap-2', className)}>
    {/* the wordmark beside it names the product, so the icon itself is decorative. On a dark band a faint ring
        keeps the ink tile's edge (23.4% is the tile's corner, 15 of 64). */}
    <img
      src={LOGO_SRC}
      alt=""
      className={clsx(
        'flex-none',
        size === 'md' ? 'h-8 w-8' : 'h-7 w-7',
        tone === 'dark' && 'rounded-[23.4%] ring-1 ring-white/20'
      )}
    />
    <span
      className={clsx(
        'truncate font-display font-extrabold tracking-tight',
        size === 'md' ? 'text-lg' : 'text-base',
        tone === 'dark' ? 'text-white' : 'text-gray-900'
      )}
    >
      {PRODUCT_NAME}
    </span>
  </span>
);

export default BrandLogo;
