/**
 * Before the end-to-end run: clear every rate-limit counter and sign-in lockout (see limits.ts).
 */
import { clearLimits } from './limits';

export default function globalSetup(): void {
  clearLimits(['rl:*', 'lock:login:*']);
}
