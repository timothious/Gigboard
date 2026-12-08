import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Badge, Button, ConfirmButton, Field, Input, Select, Skeleton } from '@/components'
import { applyApiErrors, formatDate, MIN_PASSWORD_LENGTH, useSettings } from '@/lib'
import { useChangePassword, useRevokeSession, useSessions, useUpdateSettings } from '../api'
import { AuditLogSection } from './AuditLogSection'
import { TwoStepSection } from './TwoStepSection'

const schema = z
  .object({
    current_password: z.string().min(1, 'Enter your current password.'),
    new_password: z.string().min(MIN_PASSWORD_LENGTH, `Use at least ${MIN_PASSWORD_LENGTH} characters.`),
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, { path: ['confirm'], message: 'Passwords do not match.' })
type Values = z.infer<typeof schema>

function PasswordForm() {
  const change = useChangePassword()
  const { register, handleSubmit, setError, reset, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema) })
  const onSubmit = handleSubmit(async ({ current_password, new_password }) => {
    try {
      await change.mutateAsync({ current_password, new_password })
      reset()
    } catch (e) {
      if (!applyApiErrors(e, setError)) setError('current_password', { message: (e as Error).message })
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid max-w-sm gap-4" noValidate>
      <h2 className="font-semibold">Change password</h2>
      <Field label="Current password" error={errors.current_password?.message}><Input type="password" autoComplete="current-password" {...register('current_password')} /></Field>
      <Field label="New password" error={errors.new_password?.message}><Input type="password" autoComplete="new-password" {...register('new_password')} /></Field>
      <Field label="Repeat new password" error={errors.confirm?.message}><Input type="password" autoComplete="new-password" {...register('confirm')} /></Field>
      <div><Button type="submit" disabled={isSubmitting}>Change password</Button></div>
    </form>
  )
}

const LOCK_CHOICES = [0, 5, 15, 30, 60, 120]

function AutoLock() {
  const settings = useSettings()
  const save = useUpdateSettings()
  return (
    <section aria-labelledby="lock-h" className="grid max-w-sm gap-2">
      <h2 id="lock-h" className="font-semibold">Auto-lock</h2>
      <Field label="Sign out after no activity for" hint="Applies to this browser and every other one.">
        <Select value={settings?.auto_lock_minutes ?? 0} onChange={(e) => save.mutate({ auto_lock_minutes: Number(e.target.value) })}>
          {LOCK_CHOICES.map((m) => <option key={m} value={m}>{m === 0 ? 'Never' : `${m} minutes`}</option>)}
        </Select>
      </Field>
    </section>
  )
}

export function SecurityTab() {
  const sessions = useSessions()
  const revoke = useRevokeSession()
  return (
    <div className="grid gap-8">
      <PasswordForm />
      <TwoStepSection />
      <AutoLock />
      <section aria-labelledby="sess-h" className="grid gap-3">
        <h2 id="sess-h" className="font-semibold">Active sessions</h2>
        {sessions.isPending && <Skeleton className="h-16" />}
        <ul className="grid gap-2">
          {sessions.data?.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-card px-3 py-2 text-sm">
              <div className="min-w-0 flex-1">
                <p className="truncate">{s.user_agent ?? 'Unknown device'} {s.current && <Badge tone="blue">This session</Badge>}</p>
                <p className="text-xs text-muted-foreground">{s.ip} · started {formatDate(s.created_at, true)}</p>
              </div>
              {!s.current && <ConfirmButton danger title="Revoke session" message="That device will be signed out." confirmLabel="Revoke" onConfirm={() => revoke.mutateAsync(s.id)}>Revoke</ConfirmButton>}
            </li>
          ))}
        </ul>
      </section>
      <AuditLogSection />
    </div>
  )
}
