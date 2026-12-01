import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { applyApiErrors } from '@/lib'
import { Button, Checkbox, Field, Input } from '../ui'
import { useCreateEntry } from './api'

const schema = z.object({
  started_at: z.string().min(1, 'Choose when you started.'),
  minutes: z.string().regex(/^\d{1,4}$/, 'Enter whole minutes.').refine((v) => +v >= 1 && +v <= 1440, 'Use 1 to 1440 minutes.'),
  billable: z.boolean(),
  note: z.string(),
})
type Values = z.infer<typeof schema>

/** Logs time by hand against a project (FR-081). */
export function TimeEntryForm({ projectId, onDone }: { projectId: string; onDone: () => void }) {
  const create = useCreateEntry()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { started_at: '', minutes: '', billable: true, note: '' },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await create.mutateAsync({
        project_id: projectId, started_at: new Date(v.started_at).toISOString(),
        duration_seconds: Number(v.minutes) * 60, billable: v.billable, note: v.note || null,
      })
      onDone()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Started" error={errors.started_at?.message}><Input autoFocus type="datetime-local" {...register('started_at')} /></Field>
      <Field label="Duration (minutes)" error={errors.minutes?.message}><Input inputMode="numeric" {...register('minutes')} /></Field>
      <Field label="Note"><Input {...register('note')} /></Field>
      <Checkbox label="Billable" {...register('billable')} />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Log time</Button>
      </div>
    </form>
  )
}
