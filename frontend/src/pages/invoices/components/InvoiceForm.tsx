import { zodResolver } from '@hookform/resolvers/zod'
import { Plus, Trash2 } from 'lucide-react'
import { useFieldArray, useForm } from 'react-hook-form'
import { Button, Card, Field, Input, Select, Textarea, useUpdateInvoice } from '@/components'
import { applyApiErrors, useCurrencies, useProjectOptions, type Invoice } from '@/lib'
import { invoiceSchema, type InvoiceValues } from '../schema'

const EMPTY_LINE = { description: '', quantity: '1', unit_price: '' }

/** The draft editor. Totals are always computed by the server, so they appear after saving. */
export function InvoiceForm({ invoice }: { invoice: Invoice }) {
  const currencies = useCurrencies().data ?? []
  const projects = (useProjectOptions().data ?? []).filter((p) => p.client_id === invoice.client_id)
  const update = useUpdateInvoice(invoice.id)
  const { register, control, handleSubmit, setError, formState: { errors, isSubmitting, isDirty } } = useForm<InvoiceValues>({
    resolver: zodResolver(invoiceSchema),
    defaultValues: {
      currency: invoice.currency, project_id: invoice.project_id ?? '',
      discount_amount: Number(invoice.discount_amount) ? invoice.discount_amount : '', tax_percent: invoice.tax_percent,
      notes: invoice.notes ?? '',
      items: invoice.items.length
        ? invoice.items.map((i) => ({ description: i.description, quantity: i.quantity, unit_price: i.unit_price }))
        : [EMPTY_LINE],
    },
  })
  const { fields, append, remove } = useFieldArray({ control, name: 'items' })

  const onSubmit = handleSubmit(async (v) => {
    try {
      await update.mutateAsync({
        currency: v.currency, project_id: v.project_id || null, discount_amount: v.discount_amount || '0',
        tax_percent: v.tax_percent, notes: v.notes || null, items: v.items,
      })
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Card className="grid gap-4 sm:grid-cols-2">
        <Field label="Project">
          <Select {...register('project_id')}>
            <option value="">None</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
        </Field>
        <Field label="Currency" error={errors.currency?.message}>
          <Select {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
        </Field>
      </Card>
      <Card className="grid gap-3">
        <h2 className="font-semibold">Lines</h2>
        {fields.map((f, i) => (
          <div key={f.id} className="grid gap-3 sm:grid-cols-[1fr_6rem_8rem_auto] sm:items-start">
            <Field label={`Description ${i + 1}`} error={errors.items?.[i]?.description?.message}><Input {...register(`items.${i}.description`)} /></Field>
            <Field label="Qty" error={errors.items?.[i]?.quantity?.message}><Input inputMode="decimal" {...register(`items.${i}.quantity`)} /></Field>
            <Field label="Unit price" error={errors.items?.[i]?.unit_price?.message}><Input inputMode="decimal" {...register(`items.${i}.unit_price`)} /></Field>
            <Button variant="ghost" className="sm:mt-6" aria-label={`Remove line ${i + 1}`} onClick={() => remove(i)}><Trash2 className="size-4" aria-hidden /></Button>
          </div>
        ))}
        <div><Button variant="secondary" onClick={() => append(EMPTY_LINE)}><Plus className="mr-1 size-4" aria-hidden />Add line</Button></div>
      </Card>
      <Card className="grid gap-4 sm:grid-cols-2">
        <Field label="Discount" error={errors.discount_amount?.message}><Input inputMode="decimal" {...register('discount_amount')} /></Field>
        <Field label="Tax %" error={errors.tax_percent?.message}><Input inputMode="decimal" {...register('tax_percent')} /></Field>
        <div className="sm:col-span-2"><Field label="Notes (shown on the invoice)"><Textarea {...register('notes')} /></Field></div>
      </Card>
      <div className="flex justify-end">
        <Button type="submit" disabled={isSubmitting || !isDirty}>Save draft</Button>
      </div>
    </form>
  )
}
