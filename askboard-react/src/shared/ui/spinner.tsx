import clsx from 'clsx';
import { ReactElement } from 'react';

/** A small turning ring for buttons and inline loading. */
export function Spinner({ className }: { className?: string }): ReactElement {
  return (
    <span
      role="status"
      aria-label="Loading"
      className={clsx('inline-block animate-spin rounded-full border-2 border-current border-r-transparent', className)}
    />
  );
}

/** A grey block that stands in for content while it loads. */
export function Skeleton({ className }: { className?: string }): ReactElement {
  return <span aria-hidden className={clsx('block animate-pulse rounded-md bg-gray-200/70', className)} />;
}
