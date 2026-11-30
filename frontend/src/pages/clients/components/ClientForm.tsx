import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Button, Field, Input, Select, Textarea } from '@/components'
import { applyApiErrors, emptyToNull, TIME_ZONES, useCurrencies, usePlatforms, type ClientDetail } from '@/lib'
import { useCreateClient, useUpdateClient } from '../api'
import { clientSchema, type ClientValues } from '../schema'

interface Props {
  client?: ClientDetail
  onSaved: (client: ClientDetail) => void
  onCancel?: () => void
}

export function ClientForm({ client, onSaved, onCancel }: Props) {
  const platforms = usePlatforms().data ?? []
  const currencies = useCurrencies().data ?? []
  const create = useCreateClient()
  const update = useUpdateClient(client?.id ?? '')
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<ClientValues>({
    resolver: zodResolver(clientSchema),
    defaultValues: {
      name: client?.name ?? '',
      company: client?.company ?? '',
      country: client?.country ?? '',
      timezone: client?.timezone ?? '',
      website: client?.website ?? '',
      acquisition_platform_id: client?.acquisition_platform_id ?? '',
      acquisition_note: client?.acquisition_note ?? '',
      default_currency: client?.default_currency ?? '',
      status: (client?.status as ClientValues['status']) ?? 'active',
    },
  })

  const onSubmit = handleSubmit(async ({ name, status, ...optional }) => {
    const body = { name, status, ...emptyToNull(optional) }
    try {
      onSaved(client ? await update.mutateAsync(body) : await create.mutateAsync(body))
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" error={errors.name?.message}><Input autoFocus {...register('name')} /></Field>
        <Field label="Company" error={errors.company?.message}><Input {...register('company')} /></Field>
        <Field label="Country code" error={errors.country?.message}><Input maxLength={2} {...register('country')} /></Field>
        <Field label="Timezone" error={errors.timezone?.message}>
          <Input list="timezones" {...register('timezone')} />
        </Field>
        <Field label="Website" error={errors.website?.message}><Input type="url" {...register('website')} /></Field>
        <Field label="Status">
          <Select {...register('status')}><option value="active">Active</option><option value="inactive">Inactive</option></Select>
        </Field>
        <Field label="Acquired via">
          <Select {...register('acquisition_platform_id')}>
            <option value="">Unknown</option>
            {platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
        </Field>
        <Field label="Default currency">
          <Select {...register('default_currency')}>
            <option value="">None</option>
            {currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}
          </Select>
        </Field>
      </div>
      <datalist id="timezones">{TIME_ZONES.map((z) => <option key={z} value={z} />)}</datalist>
      <Field label="How you found them"><Textarea {...register('acquisition_note')} /></Field>
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" disabled={isSubmitting}>{client ? 'Save changes' : 'Create client'}</Button>
      </div>
    </form>
  )
}
