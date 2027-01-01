/**
 * The workspace's own logo (Settings > Appearance & branding, "Logo URL"; plan 07, 3.20) in the sidebar header in
 * place of our logo mark. With no logo set, or one that doesn't load, the caller's fallback (our logo) shows.
 */
import clsx from 'clsx';
import { ReactElement, useState } from 'react';
import { useWorkspaceAppearance } from './use-appearance';

export default function WorkspaceLogo({
  className,
  fallback
}: {
  className?: string;
  fallback: ReactElement;
}): ReactElement {
  const { data } = useWorkspaceAppearance();
  const url = data?.brand_logo_url ?? '';
  const [broken, setBroken] = useState<string | null>(null);
  if (!url || broken === url) return fallback;
  return (
    <img
      src={url}
      alt="Workspace logo"
      // The admin's image host learns nothing about which page asked for it.
      referrerPolicy="no-referrer"
      onError={() => setBroken(url)}
      className={clsx('object-contain', className)}
    />
  );
}
