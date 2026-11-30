import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { Button, Field, Input, Select, Textarea } from '@/components'
import {
  applyApiErrors, emptyToNull, fromMoney, humanize, toMoney, useCurrencies, usePlatforms,
  useServiceCategories, useSettings, type Lead, type LeadStatus,
} from '@/lib'
import { LEAD_STATUSES, useCreateLead, useUpdateLead } from '../api'
import { leadSchema, type LeadValues } from '../schema'

interface Props {
  /** Present when editing; platform and external ids are then read-only (BR-11). */
  lead?: Lead
  onSaved: (lead: Lead) => void
  onCancel?: () => void
}

export function LeadForm({ lead, onSaved, onCancel }: Props) {
  const settings = useSettings()
  const platforms = usePlatforms().data ?? []
  const categories = useServiceCategories().data ?? []
  const currencies = useCurrencies().data ?? []
  const create = useCreateLead()
  const update = useUpdateLead(lead?.id ?? '')
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<LeadValues>({
    resolver: zodResolver(leadSchema),
    defaultValues: {
      title: lead?.title ?? '',
      platform_id: lead?.platform.id ?? '',
      company: lead?.company ?? '',
      contact_name: lead?.contact_name ?? '',
      contact_email: lead?.contact_email ?? '',
      contact_phone: lead?.contact_phone ?? '',
      description: lead?.description ?? '',
      service_category_id: lead?.service_category_id ?? '',
      ...fromMoney(lead?.potential_value),
      currency: lead?.potential_value?.currency ?? settings?.base_currency ?? 'USD',
      follow_up_date: lead?.follow_up_date ?? '',
      external_id: lead?.external_id ?? '',
      external_url: lead?.external_url ?? '',
      status: lead?.status ?? 'new',
      lost_reason: lead?.lost_reason ?? '',
    },
  })

  const status = useWatch({ control, name: 'status' })
  const onSubmit = handleSubmit(async (v) => {
    const common = {
      title: v.title,
      ...emptyToNull({
        company: v.company, contact_name: v.contact_name, contact_email: v.contact_email,
        contact_phone: v.contact_phone, description: v.description,
        service_category_id: v.service_category_id, follow_up_date: v.follow_up_date,
      }),
    }
    const potential_value = toMoney(v.amount, v.currency)
    try {
      onSaved(
        lead
          ? await update.mutateAsync({ ...common, potential_value, status: v.status as LeadStatus, lost_reason: v.lost_reason || null })
          : await create.mutateAsync({ ...common, potential_value, platform_id: v.platform_id, ...emptyToNull({ external_id: v.external_id, external_url: v.external_url }) }),
      )
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Title" error={errors.title?.message}>
        <Input autoFocus {...register('title')} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        {lead ? (
          <Field label="Status" error={errors.status?.message}>
            <Select disabled={lead.status === 'won'} {...register('status')}>
              {LEAD_STATUSES.map((s) => <option key={s} value={s} disabled={s === 'won' && lead.status !== 'won'}>{humanize(s)}{s === 'won' ? ' (use Convert)' : ''}</option>)}
            </Select>
          </Field>
        ) : (
          <Field label="Platform" error={errors.platform_id?.message}>
            <Select {...register('platform_id')}>
              <option value="">Choose…</option>
              {platforms.filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Service category">
          <Select {...register('service_category_id')}>
            <option value="">None</option>
            {categories.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
      </div>
      {status === 'lost' && (
        <Field label="Lost reason"><Input {...register('lost_reason')} /></Field>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Company" error={errors.company?.message}><Input {...register('company')} /></Field>
        <Field label="Contact name" error={errors.contact_name?.message}><Input {...register('contact_name')} /></Field>
        <Field label="Contact email" error={errors.contact_email?.message}><Input type="email" {...register('contact_email')} /></Field>
        <Field label="Contact phone" error={errors.contact_phone?.message}><Input type="tel" {...register('contact_phone')} /></Field>
        <Field label="Potential value" error={errors.amount?.message}><Input inputMode="decimal" {...register('amount')} /></Field>
        <Field label="Currency" error={errors.currency?.message}>
          <Select {...register('currency')}>
            {currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
          </Select>
        </Field>
        <Field label="Follow-up date" error={errors.follow_up_date?.message}><Input type="date" {...register('follow_up_date')} /></Field>
        {!lead && <Field label="External ID" error={errors.external_id?.message}><Input {...register('external_id')} /></Field>}
        {!lead && <Field label="Source URL" error={errors.external_url?.message}><Input type="url" {...register('external_url')} /></Field>}
      </div>
      <Field label="Description"><Textarea {...register('description')} /></Field>
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" disabled={isSubmitting}>{lead ? 'Save changes' : 'Create lead'}</Button>
      </div>
    </form>
  )
}
