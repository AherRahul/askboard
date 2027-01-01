/**
 * Small helpers about people and keyboards, shared by the shell, Home and the dialogs.
 */

/** "RA" for Rahul Aher: first letter of the first name and of the last name, upper case. */
export function initials(firstName: string, lastName: string): string {
  const first = firstName.trim().charAt(0);
  const last = lastName.trim().charAt(0);
  const both = `${first}${last}`.toUpperCase();
  return both || '?';
}

export function fullName(person: { first_name: string; last_name: string }): string {
  return `${person.first_name} ${person.last_name}`.trim();
}

/** Mac keyboards show ⌘ where others show Ctrl. */
export function isMac(): boolean {
  return typeof navigator !== 'undefined' && /Mac|iPhone|iPad/i.test(navigator.platform || navigator.userAgent);
}

export function modKeyLabel(): string {
  return isMac() ? '⌘' : 'Ctrl';
}
