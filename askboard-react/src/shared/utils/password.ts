/**
 * The password rule (plan 00, 4.5), the same as the server's: at least 12 characters and at least 3 of
 * the four kinds (lowercase, uppercase, digits, symbols). The form turns the hint green once it is met; the server checks
 * again and has the last word.
 */
export const PASSWORD_RULE = 'At least 12 characters, using 3 or more of: lowercase, uppercase, digits, symbols.';

export function meetsPasswordRule(password: string, minLength = 12): boolean {
  if (password.length < minLength) return false;
  const kinds = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(password)).length;
  return kinds >= 3;
}
