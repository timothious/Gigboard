import { useState, type ReactNode } from 'react'
import { Button, Dialog, Field, Textarea } from './ui'

interface Props {
  children: ReactNode
  title: string
  message: string
  confirmLabel: string
  onSubmit: (reason: string) => Promise<unknown>
}

/** A button for voiding or reversing: financial records are never deleted, so a reason is required (BR-13). */
export function ReasonButton({ children, title, message, confirmLabel, onSubmit }: Props) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true)
    try {
      await onSubmit(reason.trim())
      setOpen(false)
      setReason('')
    } catch {
      /* the mutation cache already showed the error */
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Button variant="secondary" onClick={() => setOpen(true)}>{children}</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title={title}>
        <p className="mb-3 text-sm text-muted-foreground">{message}</p>
        <Field label="Reason">
          <Textarea autoFocus value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
        </Field>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant="danger" disabled={busy || !reason.trim()} onClick={() => void submit()}>{confirmLabel}</Button>
        </div>
      </Dialog>
    </>
  )
}
