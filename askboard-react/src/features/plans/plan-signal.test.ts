import { afterEach, describe, expect, it, vi } from 'vitest';
import { ApiError, onPlanSignal, PlanSignal, requestJson } from '../../shared/api/client';

// Absolute: the test DOM's Request can't resolve a path against the page.
const SETTINGS_URL = 'http://localhost:5173/api/v2/workspace/settings';

/** A 403 reply in the server's error envelope. */
function refused(code: string): Response {
  return new Response(JSON.stringify({ success: false, error: { code, message: 'Refused.', details: {} } }), {
    status: 403,
    headers: { 'Content-Type': 'application/json' }
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('plan signals from any request (plan 12, 3.4 and 3.5)', () => {
  it('announces workspace_locked and plan_limit_reached, and nothing for other 403s', async () => {
    const heard: PlanSignal[] = [];
    const stop = onPlanSignal((signal) => heard.push(signal));
    const replies = [refused('workspace_locked'), refused('plan_limit_reached'), refused('permission_denied')];
    vi.stubGlobal(
      'fetch',
      vi.fn(() => Promise.resolve(replies.shift() as Response))
    );
    for (let index = 0; index < 3; index += 1) {
      // The caller still gets the refusal to show.
      await expect(requestJson('GET', SETTINGS_URL)).rejects.toBeInstanceOf(ApiError);
    }
    await vi.waitFor(() => expect(heard).toEqual(['workspace_locked', 'plan_limit_reached']));
    stop();
  });
});
