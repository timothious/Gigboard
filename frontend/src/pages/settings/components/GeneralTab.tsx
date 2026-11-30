import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, Field, Input, Select } from '@/components'
import { applyApiErrors, applyTheme, TIME_ZONES, useCurrencies, type Settings } from '@/lib'
import { useUpdateSettings } from '../api'

const schema = z.object({
  theme: z.enum(['light', 'dark', 'system']),
  timezone: z.string().refine((v) => TIME_ZONES.includes(v), 'Choose a valid timezone.'),
  base_currency: z.string().min(1),
  date_format: z.enum(['YYYY-MM-DD', 'DD/MM/YYYY', 'MM/DD/YYYY']),
  week_start: z.enum(['monday', 'sunday']),
  proposal_ttl_days: z.string().regex(/^\d{1,3}$/, 'Enter a whole number of days.').refine((v) => +v >= 1 && +v <= 365, 'Use 1 to 365 days.'),
})
type Values = z.infer<typeof schema>

export function GeneralTab({ settings }: { settings: Settings }) {
  const currencies = useCurrencies().data ?? []
  const save = useUpdateSettings()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { ...settings, proposal_ttl_days: String(settings.proposal_ttl_days) },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await save.mutateAsync({ ...v, proposal_ttl_days: Number(v.proposal_ttl_days) })
      applyTheme(v.theme)
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid max-w-xl gap-4" noValidate>
      <Field label="Theme">
        <Select {...register('theme')}><option value="system">Follow system</option><option value="light">Light</option><option value="dark">Dark</option></Select>
      </Field>
      <Field label="Timezone" error={errors.timezone?.message} hint="Due dates and reports use this timezone.">
        <Input list="settings-timezones" {...register('timezone')} />
      </Field>
      <datalist id="settings-timezones">{TIME_ZONES.map((z) => <option key={z} value={z} />)}</datalist>
      <Field label="Base currency" hint="Reports are shown in this currency.">
        <Select {...register('base_currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code} · {c.name}</option>)}</Select>
      </Field>
      <Field label="Date format">
        <Select {...register('date_format')}><option>YYYY-MM-DD</option><option>DD/MM/YYYY</option><option>MM/DD/YYYY</option></Select>
      </Field>
      <Field label="Week starts on">
        <Select {...register('week_start')}><option value="monday">Monday</option><option value="sunday">Sunday</option></Select>
      </Field>
      <Field label="Proposal expiry (days)" error={errors.proposal_ttl_days?.message} hint="Submitted proposals with no response expire after this long.">
        <Input inputMode="numeric" {...register('proposal_ttl_days')} />
      </Field>
      <div><Button type="submit" disabled={isSubmitting}>Save settings</Button></div>
    </form>
  )
}
