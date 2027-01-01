import { describe, expect, it } from 'vitest';
import { navItemFor, visibleGroups } from './nav';

/** The "Access rules" row as a session holding these codes sees it, or undefined. */
function securityItem(codes: string[]) {
  const can = (code: string): boolean => codes.includes(code);
  return visibleGroups(can)
    .flatMap((group) => group.items)
    .find((item) => item.label === 'Access rules');
}

describe('the Access rules item', () => {
  it('opens Access rules when the viewer can read the rules', () => {
    expect(securityItem(['security_policies.read', 'audit_logs.read'])?.path).toBe('/app/security-policies');
  });

  it('still shows, on the first tab the viewer can open, when access rules are off or not granted', () => {
    expect(securityItem(['audit_logs.read'])?.path).toBe('/app/audit-logs');
    expect(securityItem(['roles.read'])?.path).toBe('/app/audit-logs');
    expect(securityItem(['key_management.read'])?.path).toBe('/app/key-management');
  });

  it('is hidden when no tab opens', () => {
    expect(securityItem(['charts.read'])).toBeUndefined();
  });

  it('stays the active item on every tab', () => {
    for (const path of ['/app/security-policies', '/app/audit-logs', '/app/ai-activity', '/app/key-management/x']) {
      expect(navItemFor(path)?.label).toBe('Access rules');
    }
  });
});
