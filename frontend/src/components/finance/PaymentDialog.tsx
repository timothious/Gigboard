import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { Button, Dialog, Field, Input, Select } from '@/components/ui'
import {
  applyApiErrors, omitEmpty, todayInTimeZone, useClientOptions, useCurrencies, usePlatforms, useProjectOptions,
  useSettings, type Invoice,
} from '@/lib'
import { useRecordPayment } from './api'
import { paymentSchema, type PaymentValues } from './schema'

interface Props {
  open: boolean
  onClose: () => void
  /** Paying a specific invoice fixes its client, project and currency. */
  invoice?: Invoice
  projectId?: string
}

export function PaymentDialog({ open, onClose, invoice, projectId }: Props) {
  return (
    <Dialog open={open} onClose={onClose} title={invoice ? `Payment for ${invoice.number}` : 'Record payment'} size="lg">
      <PaymentForm invoice={invoice} projectId={projectId} onClose={onClose} />
    </Dialog>
  )
}

function PaymentForm({ invoice, projectId, onClose }: Omit<Props, 'open'>) {
  const base = useSettings()?.base_currency ?? 'USD'
  const clients = useClientOptions().data ?? []
  const projects = useProjectOptions().data ?? []
  const platforms = usePlatforms().data ?? []
  const currencies = useCurrencies().data ?? []
  const record = useRecordPayment()
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<PaymentValues>({
    resolver: zodResolver(paymentSchema),
    defaultValues: {
      client_id: '', project_id: projectId ?? '', platform_id: '', amount: invoice?.balance ?? '',
      currency: invoice?.currency ?? base, platform_fee: '', received_date: todayInTimeZone(), method: '',
      reference: '', fx_rate_to_base: '',
    },
  })
  const currency = useWatch({ control, name: 'currency' })

  const onSubmit = handleSubmit(async (v) => {
    const body = omitEmpty({
      invoice_id: invoice?.id ?? '', project_id: v.project_id, client_id: invoice ? '' : v.client_id,
      platform_id: v.platform_id, platform_fee: v.platform_fee, received_date: v.received_date,
      method: v.method, reference: v.reference, fx_rate_to_base: v.fx_rate_to_base,
    })
    try {
      await record.mutateAsync({ ...body, amount: { amount: v.amount, currency: v.currency } } as never)
      onClose()
    } catch (e) {
      if (!applyApiErrors(e, setError)) setError('amount', { message: e instanceof Error ? e.message : 'Could not save.' })
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        {!invoice && (
          <>
            <Field label="Client" error={errors.client_id?.message} hint="Optional when you pick a project.">
              <Select {...register('client_id')}>
                <option value="">Choose…</option>
                {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </Select>
            </Field>
            <Field label="Project" error={errors.project_id?.message}>
              <Select {...register('project_id')}>
                <option value="">None</option>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </Field>
          </>
        )}
        <Field label="Amount received (gross)" error={errors.amount?.message}><Input autoFocus inputMode="decimal" {...register('amount')} /></Field>
        <Field label="Currency" error={errors.currency?.message}>
          <Select disabled={!!invoice} {...register('currency')}>
            {currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
          </Select>
        </Field>
        <Field label="Platform fee withheld" error={errors.platform_fee?.message}><Input inputMode="decimal" {...register('platform_fee')} /></Field>
        <Field label="Date received" error={errors.received_date?.message}><Input type="date" {...register('received_date')} /></Field>
        {currency !== base && (
          <Field label={`Rate ${currency} → ${base}`} error={errors.fx_rate_to_base?.message} hint="Leave empty to use the latest stored rate.">
            <Input inputMode="decimal" {...register('fx_rate_to_base')} />
          </Field>
        )}
        <Field label="Method" error={errors.method?.message}><Input placeholder="Bank, Payoneer, PayPal…" {...register('method')} /></Field>
        <Field label="Reference" error={errors.reference?.message}><Input {...register('reference')} /></Field>
        <Field label="Platform">
          <Select {...register('platform_id')}>
            <option value="">From the project</option>
            {platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
        </Field>
      </div>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Record payment</Button>
      </div>
    </form>
  )
}
