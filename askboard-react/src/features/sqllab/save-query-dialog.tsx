/**
 * The "Save query" dialog (plan 02, 3.12): a name, then POST /saved-queries with the tab's database,
 * schema and whole SQL. Save stays pale until the name has text; Enter saves; a name the person already
 * used shows its error under Name.
 */
import { FormEvent, ReactElement, useEffect, useState } from 'react';
import { ApiError } from '../../shared/api/client';
import { Button } from '../../shared/ui/button';
import { TextField } from '../../shared/ui/field';
import { Dialog, DialogClose, DialogContent } from '../../shared/ui/overlays';
import { toast } from '../../shared/ui/toast';

interface ISaveQueryDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Saves; throws the server's ApiError when it refuses. */
  onSave: (name: string) => Promise<void>;
}

export default function SaveQueryDialog({ open, onOpenChange, onSave }: ISaveQueryDialogProps): ReactElement {
  const [name, setName] = useState('');
  const [error, setError] = useState<string | undefined>();
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (open) {
      setName('');
      setError(undefined);
    }
  }, [open]);

  const submit = async (event: FormEvent): Promise<void> => {
    event.preventDefault();
    if (!name.trim() || saving) return;
    setSaving(true);
    try {
      await onSave(name.trim());
      onOpenChange(false);
    } catch (failure) {
      if (failure instanceof ApiError && (failure.fields.name || failure.code === 'name_taken')) {
        setError(failure.fields.name ?? failure.message);
      } else {
        toast.error(failure);
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title="Save query"
        description="You'll find it in the Query library, along with its source and schema."
        width="max-w-[30rem]"
      >
        <form onSubmit={(event) => void submit(event)} className="flex flex-col">
          <div className="px-6 pt-5">
            <TextField
              label="Name"
              value={name}
              onChange={(event) => {
                setName(event.target.value);
                setError(undefined);
              }}
              placeholder="e.g. Monthly revenue by region"
              maxLength={255}
              autoFocus
              error={error}
            />
          </div>
          <div className="flex justify-end gap-3 px-6 pt-6 pb-6">
            <DialogClose asChild>
              <Button variant="soft">Cancel</Button>
            </DialogClose>
            <Button type="submit" disabled={!name.trim()} loading={saving}>
              Save
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
