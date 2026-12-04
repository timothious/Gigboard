import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { Button, Dialog, Field, Select } from '@/components/ui'
import { applyApiErrors, emptyToNull, useClientOptions, useCurrencies, useProjectOptions } from '@/lib'
import { useCreateInvoice } from './api'
import { newInvoiceSchema, type NewInvoiceValues } from './schema'

export function NewInvoiceDialog({
  open, onClose, clientId, projectId,
}: { open: boolean; onClose: () => void; clientId?: string; projectId?: string }) {
  const navigate = useNavigate()
  const clients = useClientOptions().data ?? []
  const projects = useProjectOptions().data ?? []
  const currencies = useCurrencies().data ?? []
  const create = useCreateInvoice()
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<NewInvoiceValues>({
    resolver: zodResolver(newInvoiceSchema),
    defaultValues: { client_id: clientId ?? '', project_id: projectId ?? '', currency: '' },
  })
  const client = useWatch({ control, name: 'client_id' })
  const onSubmit = handleSubmit(async (v) => {
    try {
      const invoice = await create.mutateAsync({ client_id: v.client_id, ...emptyToNull({ project_id: v.project_id, currency: v.currency }) } as never)
      onClose()
      void navigate(`/invoices/${invoice.id}`)
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <Dialog open={open} onClose={onClose} title="New invoice">
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        <Field label="Client" error={errors.client_id?.message}>
          <Select autoFocus {...register('client_id')}>
            <option value="">Choose…</option>
            {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Project" hint="Optional.">
          <Select {...register('project_id')}>
            <option value="">None</option>
            {projects.filter((p) => p.client_id === client).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
        </Field>
        <Field label="Currency" hint="Defaults to the project's, then the client's, then your base currency.">
          <Select {...register('currency')}>
            <option value="">Default</option>
            {currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
          </Select>
        </Field>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button type="submit" disabled={isSubmitting}>Create draft</Button>
        </div>
      </form>
    </Dialog>
  )
}
