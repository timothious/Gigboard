import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, ErrorState, Field, Input, Skeleton, Textarea } from '@/components'
import { applyApiErrors, text, type BusinessProfile } from '@/lib'
import { useBusinessProfile, useSaveBusinessProfile } from '../api'

const schema = z.object({
  name: text(160),
  address: text(500),
  tax_id: text(60),
  payment_instructions: text(1000),
  invoice_prefix: text(10),
  invoice_next_seq: z.string().regex(/^[1-9]\d{0,8}$/, 'Enter a number from 1.'),
  default_payment_terms_days: z.string().regex(/^\d{1,3}$/, 'Enter 0 to 365.').refine((v) => +v <= 365, 'Enter 0 to 365.'),
})
type Values = z.infer<typeof schema>

function ProfileForm({ profile }: { profile: BusinessProfile }) {
  const save = useSaveBusinessProfile()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { ...profile, invoice_next_seq: String(profile.invoice_next_seq), default_payment_terms_days: String(profile.default_payment_terms_days) },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await save.mutateAsync({ ...v, invoice_next_seq: Number(v.invoice_next_seq), default_payment_terms_days: Number(v.default_payment_terms_days) })
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid max-w-xl gap-4" noValidate>
      <p className="text-sm text-muted-foreground">These details appear on your invoices.</p>
      <Field label="Business name" error={errors.name?.message}><Input {...register('name')} /></Field>
      <Field label="Address" error={errors.address?.message}><Textarea className="min-h-20" {...register('address')} /></Field>
      <Field label="Tax ID" error={errors.tax_id?.message}><Input {...register('tax_id')} /></Field>
      <Field label="Payment instructions" error={errors.payment_instructions?.message}><Textarea className="min-h-20" {...register('payment_instructions')} /></Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Invoice prefix" error={errors.invoice_prefix?.message}><Input {...register('invoice_prefix')} /></Field>
        <Field label="Next number" error={errors.invoice_next_seq?.message}><Input inputMode="numeric" {...register('invoice_next_seq')} /></Field>
        <Field label="Payment terms (days)" error={errors.default_payment_terms_days?.message}><Input inputMode="numeric" {...register('default_payment_terms_days')} /></Field>
      </div>
      <div><Button type="submit" disabled={isSubmitting}>Save business profile</Button></div>
    </form>
  )
}

export function BusinessProfileTab() {
  const profile = useBusinessProfile()
  if (profile.isPending) return <Skeleton className="h-64 max-w-xl" />
  if (profile.isError) return <ErrorState message={profile.error.message} onRetry={() => void profile.refetch()} />
  return <ProfileForm profile={profile.data} />
}
