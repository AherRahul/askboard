/**
 * Save Python Script (plan 11, 3.15): Script Name and Description; Save Script stays disabled until a name.
 * The page does the saving (POST /python-lab/scripts); a name another script has comes back as a field error.
 */
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { FieldLabel, TextField } from '../../shared/ui/field';
import { Dialog, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';

export const NAME_TAKEN = 'A script with this name already exists.';

interface ISaveScriptDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Starts filled ("Save as..." from a saved script). */
  initialName?: string;
  onSave: (name: string, description: string | null) => Promise<void>;
}

export default function SaveScriptDialog({
  open,
  onOpenChange,
  initialName = '',
  onSave
}: ISaveScriptDialogProps): ReactElement {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(initialName);
    setDescription('');
    setError(null);
    // each opening starts fresh
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    const clean = name.trim();
    if (!clean || saving) return;
    setSaving(true);
    try {
      await onSave(clean, description.trim() || null);
      onOpenChange(false);
    } catch (failure) {
      if (
        failure instanceof ApiError &&
        (failure.status === 409 || failure.code === 'name_taken' || failure.fields.name)
      ) {
        setError(failure.fields.name ?? NAME_TAKEN);
      } else {
        toast.error(failure);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => !saving && onOpenChange(next)}>
      <DialogContent title="Save Python Script" width="max-w-[30rem]">
        <form onSubmit={(event) => void submit(event)} className="flex min-h-0 flex-col">
          <div className="min-h-0 space-y-4 overflow-y-auto px-6 pt-4 pb-2">
            <TextField
              label="Script Name"
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                setError(null);
              }}
              placeholder="e.g. Daily Revenue Transformation"
              maxLength={255}
              autoFocus
              error={error ?? undefined}
            />
            <div>
              <FieldLabel htmlFor="pylab-script-description">Description</FieldLabel>
              <textarea
                id="pylab-script-description"
                rows={3}
                maxLength={2000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Optional notes or business context"
                className="w-full resize-y text-sm"
              />
            </div>
          </div>
          <div className="flex flex-none justify-end gap-2 px-6 pt-4 pb-6">
            <Button variant="outline" onClick={() => onOpenChange(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim()} loading={saving}>
              Save Script
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
