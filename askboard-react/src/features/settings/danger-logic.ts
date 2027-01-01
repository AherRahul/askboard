/**
 * Settings > Danger zone (plan 07, 3.21 and 4.16): the confirmation rules both dialogs share, the same ones the
 * server checks (POST /workspace/suspend and /workspace/delete): the workspace's exact name, case and all, and a
 * reason of 10 to 500 characters.
 */

export const REASON_MIN = 10;
export const REASON_MAX = 500;
export const REASON_PROBLEM = `Give a reason of ${REASON_MIN} to ${REASON_MAX} characters.`;
export const NAME_PROBLEM = 'Type the workspace name exactly as shown.';

export interface IDangerForm {
  name: string;
  reason: string;
}

export interface IDangerProblems {
  name?: string;
  reason?: string;
}

/** What's still wrong with the form; empty when the red button may be pressed. */
export function dangerProblems(form: IDangerForm, workspaceName: string): IDangerProblems {
  const problems: IDangerProblems = {};
  const reason = form.reason.trim().length;
  if (reason < REASON_MIN || reason > REASON_MAX) problems.reason = REASON_PROBLEM;
  if (form.name !== workspaceName) problems.name = NAME_PROBLEM;
  return problems;
}

export const canConfirm = (form: IDangerForm, workspaceName: string): boolean =>
  Object.keys(dangerProblems(form, workspaceName)).length === 0;

/** The note on the sign-in page after suspending (everyone, this person included, is signed out). */
export const suspendedNote = (name: string): string =>
  `${name} is suspended. Everyone was signed out, and nobody can sign in until Askboard support reactivates it.`;
