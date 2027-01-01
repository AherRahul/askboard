/**
 * User Settings (plan 00, 3.19), opened from the Account menu over the current page.
 *
 *   1. Account form: FULL NAME, MOBILE NUMBER, NEW PASSWORD (OPTIONAL). Typing a new password shows
 *      the rule hint, CURRENT PASSWORD and CONFIRM NEW PASSWORD. Cancel / Save Changes.
 *   2. Two-step sign-in card and the signed-in devices list (phase 07: features/two-step).
 *   3. Team chat notifications card (plan 13, 3.7: features/chat/chat-preferences-card.tsx).
 *
 * Save sends PATCH /me, then POST /me/password when a new password was typed. Changing the password
 * signs the person out on every other device.
 */
import { FormEvent, ReactElement, ReactNode, useEffect, useId, useRef, useState } from 'react';
import { api, ApiError, unwrap } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldError, FieldHelp, PasswordInput, TextInput } from '../../shared/ui/field';
import { Dialog, DialogContent, DialogClose } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';
import { meetsPasswordRule, PASSWORD_RULE } from '../../shared/utils/password';
import { fullName } from '../../shared/utils/people';
import ChatPreferencesCard from '../chat/chat-preferences-card';
import { useSession } from '../session/session';
import SignedInDevices from '../two-step/signed-in-devices';
import TwoStepCard from '../two-step/two-step-card';

const NO_MATCH = "The passwords don't match.";

/** "Rahul Kumar Aher" -> first "Rahul", last "Kumar Aher": split at the first space. */
export function splitFullName(value: string): { first_name: string; last_name: string } {
  const trimmed = value.trim().replace(/\s+/g, ' ');
  const space = trimmed.indexOf(' ');
  return space === -1 ? { first_name: trimmed, last_name: '' } : { first_name: trimmed.slice(0, space), last_name: trimmed.slice(space + 1) };
}

function SmallLabel({ htmlFor, children }: { htmlFor: string; children: ReactNode }): ReactElement {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 block text-xs font-bold tracking-wide text-gray-700 uppercase">
      {children}
    </label>
  );
}

export default function UserSettingsDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }): ReactElement {
  const { me, setMe } = useSession();
  const ids = useId();
  const nameRef = useRef<HTMLInputElement>(null);

  const [name, setName] = useState('');
  const [mobile, setMobile] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [currentPassword, setCurrentPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);

  // Each opening starts from the saved values.
  useEffect(() => {
    if (!open) return;
    setName(fullName(me.user));
    setMobile(me.user.mobile_number ?? '');
    setNewPassword('');
    setCurrentPassword('');
    setConfirmPassword('');
    setErrors({});
  }, [open, me.user]);

  const changingPassword = newPassword.length > 0;

  const save = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!name.trim()) found.first_name = 'This field is required.';
    if (changingPassword) {
      if (!currentPassword) found.current_password = 'This field is required.';
      if (confirmPassword !== newPassword) found.confirm_password = NO_MATCH;
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSaving(true);
    try {
      const updated = await unwrap(
        api.PATCH('/api/v2/me', { body: { ...splitFullName(name), mobile_number: mobile.trim() || null } })
      );
      if (changingPassword) {
        await unwrap(api.POST('/api/v2/me/password', { body: { current_password: currentPassword, new_password: newPassword } }));
      }
      setMe(updated);
      toast.success('Your settings were saved.');
      onOpenChange(false);
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fields).length > 0) setErrors(error.fields);
      else toast.error(error);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title="User Settings"
        description="Change your account details, your password and two-step sign-in."
        onOpenAutoFocus={(event) => {
          // FULL NAME starts focused and selected.
          event.preventDefault();
          nameRef.current?.focus();
          nameRef.current?.select();
        }}
      >
        <div className="min-h-0 overflow-y-auto px-6 pt-5 pb-6">
          {/* Part 1: the account form */}
          <form onSubmit={(event) => void save(event)} noValidate className="space-y-4">
            <div>
              <SmallLabel htmlFor={`${ids}-name`}>Full name</SmallLabel>
              <TextInput ref={nameRef} id={`${ids}-name`} value={name} onChange={(e) => setName(e.target.value)} invalid={Boolean(errors.first_name || errors.last_name)} autoComplete="name" />
              <FieldError>{errors.first_name || errors.last_name}</FieldError>
            </div>
            <div>
              <SmallLabel htmlFor={`${ids}-mobile`}>Mobile number</SmallLabel>
              <TextInput id={`${ids}-mobile`} value={mobile} onChange={(e) => setMobile(e.target.value)} invalid={Boolean(errors.mobile_number)} inputMode="tel" autoComplete="tel" placeholder="+919876543210" />
              {errors.mobile_number ? (
                <FieldError>{errors.mobile_number}</FieldError>
              ) : (
                <FieldHelp>Include the country code. Sign-in codes from the mobile app go to this number when needed.</FieldHelp>
              )}
            </div>
            <div>
              <SmallLabel htmlFor={`${ids}-new`}>New password (optional)</SmallLabel>
              <PasswordInput id={`${ids}-new`} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="Leave blank to keep current" autoComplete="new-password" invalid={Boolean(errors.new_password)} />
              {errors.new_password ? <FieldError>{errors.new_password}</FieldError> : changingPassword && <FieldHelp good={meetsPasswordRule(newPassword)}>{PASSWORD_RULE}</FieldHelp>}
            </div>
            {changingPassword && (
              <>
                <div>
                  <SmallLabel htmlFor={`${ids}-current`}>Current password</SmallLabel>
                  <PasswordInput id={`${ids}-current`} value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} placeholder="Confirm it's you" autoComplete="current-password" invalid={Boolean(errors.current_password)} />
                  <FieldError>{errors.current_password}</FieldError>
                </div>
                <div>
                  <SmallLabel htmlFor={`${ids}-confirm`}>Confirm new password</SmallLabel>
                  <PasswordInput id={`${ids}-confirm`} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} placeholder="Confirm new password" autoComplete="new-password" invalid={Boolean(errors.confirm_password)} />
                  <FieldError>{errors.confirm_password}</FieldError>
                </div>
              </>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <DialogClose asChild>
                <Button variant="soft">Cancel</Button>
              </DialogClose>
              <Button type="submit" loading={saving}>
                Save Changes
              </Button>
            </div>
          </form>

          {/* Part 2: two-step sign-in and the signed-in devices (phase 07, 3.23 and 4.12) */}
          <TwoStepCard />
          <SignedInDevices />

          {/* Part 3: chat notifications (plan 13, 3.7): hidden without Read Team chat */}
          <ChatPreferencesCard />
        </div>
      </DialogContent>
    </Dialog>
  );
}
