import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Button, Checkbox, Field, Input } from '@/components'
import type { Integration } from '@/lib'
import { useUpdateIntegration } from '../api'
import { AUTO_EVENTS, gmailSchema, toList, type GmailValues } from '../schema'

const list = (value: unknown) => (Array.isArray(value) ? value.join(', ') : '')

export function GmailSettings({ integration: i }: { integration: Integration }) {
  const update = useUpdateIntegration(i.id)
  const { register, handleSubmit, formState: { errors, isDirty, isSubmitting } } = useForm<GmailValues>({
    resolver: zodResolver(gmailSchema),
    defaultValues: {
      client_id: String(i.config.client_id ?? ''), client_secret: '', senders: list(i.config.senders), labels: list(i.config.labels),
      store_body: i.config.store_body === true, sync_interval_minutes: String(i.sync_interval_minutes),
      auto_accept: Object.fromEntries(AUTO_EVENTS.map(([k]) => [k, i.auto_accept[k] === true])),
    },
  })
  const onSubmit = handleSubmit(async (v) => {
    await update.mutateAsync({
      config: { client_id: v.client_id, senders: toList(v.senders), labels: toList(v.labels), store_body: v.store_body },
      ...(v.client_secret ? { client_secret: v.client_secret } : {}),
      sync_interval_minutes: Number(v.sync_interval_minutes), auto_accept: v.auto_accept,
    }).catch(() => undefined)
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Google OAuth client ID" error={errors.client_id?.message}><Input autoComplete="off" {...register('client_id')} /></Field>
        <Field label="Google OAuth client secret" hint={i.has_client_secret ? 'Saved. Leave empty to keep it.' : 'Stored encrypted. Never shown again.'}>
          <Input type="password" autoComplete="off" {...register('client_secret')} />
        </Field>
        <Field label="Only read mail from" hint="Comma-separated domains. Empty means upwork.com and fiverr.com."><Input {...register('senders')} /></Field>
        <Field label="Only in these labels" hint="Comma-separated. Empty means all mail."><Input {...register('labels')} /></Field>
        <Field label="Check every (minutes)" error={errors.sync_interval_minutes?.message}><Input inputMode="numeric" {...register('sync_interval_minutes')} /></Field>
      </div>
      <Checkbox label="Keep the full email text (otherwise only the subject and a short snippet are stored)" {...register('store_body')} />
      <fieldset className="grid gap-2 rounded-md border border-border p-3">
        <legend className="px-1 text-sm font-medium">Accept automatically when the match is certain</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {AUTO_EVENTS.map(([key, label]) => <Checkbox key={key} label={label} {...register(`auto_accept.${key}`)} />)}
        </div>
        <p className="text-xs text-muted-foreground">Everything else waits in the review inbox. Updates need a confident match to an existing proposal.</p>
      </fieldset>
      <div className="flex justify-end"><Button type="submit" disabled={isSubmitting || !isDirty}>Save settings</Button></div>
    </form>
  )
}
