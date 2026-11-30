import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { Button, Field, Input, Select, Textarea } from '@/components'
import {
  applyApiErrors, emptyToNull, fromMoney, toMoney, useClientOptions, useCurrencies, usePlatforms,
  useServiceCategories, useSettings, type Proposal,
} from '@/lib'
import { useCreateProposal, useUpdateProposal } from '../api'
import { proposalSchema, type ProposalValues } from '../schema'

interface Props {
  /** Present when editing: cover letter, platform, external id and status are changed elsewhere. */
  proposal?: Proposal
  onSaved: (proposal: Proposal) => void
  onCancel?: () => void
}

export function ProposalForm({ proposal, onSaved, onCancel }: Props) {
  const settings = useSettings()
  const platforms = usePlatforms().data ?? []
  const clients = useClientOptions().data ?? []
  const categories = useServiceCategories().data ?? []
  const currencies = useCurrencies().data ?? []
  const create = useCreateProposal()
  const update = useUpdateProposal(proposal?.id ?? '')
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<ProposalValues>({
    resolver: zodResolver(proposalSchema),
    defaultValues: {
      platform_id: proposal?.platform.id ?? '',
      client_id: proposal?.client_id ?? '',
      service_category_id: proposal?.service_category_id ?? '',
      job_title: proposal?.job_title ?? '',
      job_description: proposal?.job_description ?? '',
      job_url: proposal?.job_url ?? '',
      external_id: proposal?.external_id ?? '',
      pricing_type: (proposal?.pricing_type as ProposalValues['pricing_type']) ?? 'fixed',
      ...fromMoney(proposal?.proposed_amount),
      currency: proposal?.currency ?? settings?.base_currency ?? 'USD',
      hourly_rate: proposal?.hourly_rate ?? '',
      connects_used: proposal?.connects_used?.toString() ?? '',
      cover_letter: '',
      status: 'draft',
    },
  })

  const pricingType = useWatch({ control, name: 'pricing_type' })
  const onSubmit = handleSubmit(async (v) => {
    if (!proposal && !v.cover_letter.trim()) return setError('cover_letter', { message: 'Write the cover letter.' })
    const common = {
      job_title: v.job_title,
      pricing_type: v.pricing_type,
      currency: v.currency,
      proposed_amount: toMoney(v.amount, v.currency),
      connects_used: v.connects_used ? Number(v.connects_used) : null,
      ...emptyToNull({
        client_id: v.client_id, service_category_id: v.service_category_id, job_description: v.job_description,
        job_url: v.job_url, hourly_rate: v.hourly_rate,
      }),
    }
    try {
      onSaved(
        proposal
          ? await update.mutateAsync(common)
          : await create.mutateAsync({
              ...common, platform_id: v.platform_id, cover_letter: v.cover_letter, status: v.status,
              ...emptyToNull({ external_id: v.external_id }),
            }),
      )
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Job title" error={errors.job_title?.message}><Input autoFocus {...register('job_title')} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        {!proposal && (
          <Field label="Platform" error={errors.platform_id?.message}>
            <Select {...register('platform_id')}>
              <option value="">Choose…</option>
              {platforms.filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Client">
          <Select {...register('client_id')}>
            <option value="">None yet</option>
            {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Service category">
          <Select {...register('service_category_id')}>
            <option value="">None</option>
            {categories.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Pricing">
          <Select {...register('pricing_type')}><option value="fixed">Fixed price</option><option value="hourly">Hourly</option></Select>
        </Field>
        {pricingType === 'hourly' ? (
          <Field label="Hourly rate" error={errors.hourly_rate?.message}><Input inputMode="decimal" {...register('hourly_rate')} /></Field>
        ) : (
          <Field label="Proposed amount" error={errors.amount?.message}><Input inputMode="decimal" {...register('amount')} /></Field>
        )}
        <Field label="Currency" error={errors.currency?.message}>
          <Select {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
        </Field>
        <Field label="Connects used" error={errors.connects_used?.message}><Input inputMode="numeric" {...register('connects_used')} /></Field>
        <Field label="Job URL" error={errors.job_url?.message}><Input type="url" {...register('job_url')} /></Field>
        {!proposal && <Field label="External ID" error={errors.external_id?.message} hint="e.g. the Upwork job id."><Input {...register('external_id')} /></Field>}
        {!proposal && (
          <Field label="Status">
            <Select {...register('status')}><option value="draft">Draft</option><option value="submitted">Already submitted</option></Select>
          </Field>
        )}
      </div>
      <Field label="Job description"><Textarea {...register('job_description')} /></Field>
      {!proposal && <Field label="Cover letter" error={errors.cover_letter?.message}><Textarea className="min-h-40" {...register('cover_letter')} /></Field>}
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" disabled={isSubmitting}>{proposal ? 'Save changes' : 'Create proposal'}</Button>
      </div>
    </form>
  )
}
