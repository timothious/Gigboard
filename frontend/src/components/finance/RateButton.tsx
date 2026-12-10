import { useState } from 'react'
import { Button, Dialog, Field, Input, Textarea } from '../ui'
import { optionalRate } from '@/lib'

interface Props {
  currency: string
  base: string
  rate: string
  /** Runs the logged recalculation; rejects when the server refuses (the form keeps its input). */
  onSubmit: (rate: string, reason: string) => Promise<unknown>
}

/** Corrects the exchange rate stored on a payment or expense. It is an explicit, logged action (BR-07). */
export function RateButton({ currency, base, rate, onSubmit }: Props) {
  const [open, setOpen] = useState(false)
  const [value, setValue] = useState(String(Number(rate)))
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const valid = optionalRate.safeParse(value).success && value !== '' && Number(value) > 0
  const submit = async () => {
    setBusy(true)
    try {
      await onSubmit(value, reason.trim())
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
      <Button variant="ghost" onClick={() => setOpen(true)}>Change rate</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Change the exchange rate">
        <p className="mb-3 text-sm text-muted-foreground">Rates are saved on each record when it is entered, so reports stay stable. Changing one recalculates this record in {base} and is written to its history.</p>
        <div className="grid gap-3">
          <Field label={`Rate ${currency} → ${base}`} error={value && !valid ? 'Use a number like 1.0850.' : undefined}>
            <Input autoFocus inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} />
          </Field>
          <Field label="Reason"><Textarea value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} /></Field>
        </div>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          <Button disabled={busy || !valid || !reason.trim()} onClick={() => void submit()}>Recalculate</Button>
        </div>
      </Dialog>
    </>
  )
}
