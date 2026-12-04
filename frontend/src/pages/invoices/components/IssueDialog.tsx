import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Button, Dialog, Field, Input, useIssueInvoice } from '@/components'
import { applyApiErrors, omitEmpty, useSettings, type Invoice } from '@/lib'
import { issueSchema, type IssueValues } from '../schema'

export function IssueDialog({ invoice, open, onClose }: { invoice: Invoice; open: boolean; onClose: () => void }) {
  const base = useSettings()?.base_currency
  const issue = useIssueInvoice(invoice.id)
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<IssueValues>({
    resolver: zodResolver(issueSchema),
    defaultValues: { issue_date: '', due_date: '', fx_rate_to_base: '' },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await issue.mutateAsync(omitEmpty(v))
      onClose()
    } catch (e) {
      if (!applyApiErrors(e, setError)) setError('root', { message: e instanceof Error ? e.message : 'Could not issue.' })
    }
  })
  return (
    <Dialog open={open} onClose={onClose} title="Issue invoice">
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        <p className="text-sm text-muted-foreground">
          Issuing assigns the next invoice number, locks the amounts and creates the PDF. To fix a mistake later you void the invoice and issue a new one.
        </p>
        <Field label="Issue date" hint="Leave empty for today."><Input type="date" {...register('issue_date')} /></Field>
        <Field label="Due date" error={errors.due_date?.message} hint="Leave empty to use your default payment terms."><Input type="date" {...register('due_date')} /></Field>
        {invoice.currency !== base && (
          <Field label={`Rate ${invoice.currency} → ${base}`} error={errors.fx_rate_to_base?.message} hint="Leave empty to use the latest stored rate.">
            <Input inputMode="decimal" {...register('fx_rate_to_base')} />
          </Field>
        )}
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={isSubmitting}>Issue invoice</Button>
        </div>
      </form>
    </Dialog>
  )
}
