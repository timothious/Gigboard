import { useState, type ReactNode } from 'react'
import { Button, Dialog } from './ui'

interface Props {
  children: ReactNode
  title: string
  message: string
  confirmLabel?: string
  danger?: boolean
  onConfirm: () => Promise<unknown> | void
}

/** A button that asks before acting (UI-04). */
export function ConfirmButton({ children, title, message, confirmLabel = 'Confirm', danger, onConfirm }: Props) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try {
      await onConfirm()
      setOpen(false)
    } catch {
      /* the mutation cache already showed the error */
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button variant={danger ? 'danger' : 'secondary'} onClick={() => setOpen(true)}>
        {children}
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} title={title}>
        <p className="text-sm text-muted-foreground">{message}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} disabled={busy} onClick={run}>
            {confirmLabel}
          </Button>
        </div>
      </Dialog>
    </>
  )
}
