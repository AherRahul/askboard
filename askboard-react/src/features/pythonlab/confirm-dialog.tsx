/**
 * A short yes/no question (closing a tab with unsaved changes, deleting a saved script or an environment).
 */
import { ReactElement, ReactNode } from 'react';
import { Button } from '../../shared/ui/button';
import { Dialog, DialogContent } from '../../shared/ui/overlays';

interface IConfirmDialogProps {
  open: boolean;
  title: string;
  description?: ReactNode;
  confirmLabel: string;
  danger?: boolean;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export default function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  danger = false,
  busy = false,
  onConfirm,
  onCancel
}: IConfirmDialogProps): ReactElement {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && !busy && onCancel()}>
      <DialogContent role="alertdialog" title={title} description={description} width="max-w-[26rem]">
        <div className="flex justify-end gap-2 px-6 pt-5 pb-6">
          <Button variant="outline" onClick={onCancel} disabled={busy}>
            Cancel
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm} loading={busy}>
            {confirmLabel}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
