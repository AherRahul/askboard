/** The approval countdown (plan 08, 3.9 and 3.16), shared by the chat's approval card and the approval page. */
import { useEffect, useState } from 'react';

/** The seconds left until `expiresAt`, ticking once a second. */
export function useCountdown(expiresAt: string | null | undefined): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!expiresAt) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt]);
  return expiresAt ? Math.max(0, Date.parse(expiresAt) - now) : 0;
}
