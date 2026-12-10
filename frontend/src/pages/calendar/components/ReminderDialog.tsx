import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'
import { Button, ConfirmButton, Dialog, Field, Input, Skeleton, Textarea } from '@/components'
import { applyApiErrors, text } from '@/lib'
import { useCompleteReminder, useDeleteReminder, useReminder, useSaveReminder } from '../api'

const schema = z.object({
  title: text(200).min(1, 'Enter what to be reminded of.'),
  notes: z.string(),
  remind_on: z.string().min(1, 'Choose a date.'),
  remind_time: z.string(),
})
type Values = z.infer<typeof schema>

interface Props {
  /** Editing when set; otherwise a new reminder starts on `date`. */
  id?: string
  date?: string
  onClose: () => void
}

function ReminderForm({ id, date, onClose }: Props) {
  const existing = useReminder(id)
  const save = useSaveReminder(id)
  const complete = useCompleteReminder()
  const remove = useDeleteReminder()
  const r = existing.data
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: r?.title ?? '', notes: r?.notes ?? '', remind_on: r?.remind_on ?? date ?? '', remind_time: r?.remind_time?.slice(0, 5) ?? '' },
  })
  const onSubmit = handleSubmit(async (v) => {
    try {
      await save.mutateAsync({ title: v.title, notes: v.notes || null, remind_on: v.remind_on, remind_time: v.remind_time || null })
      onClose()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Remind me to" error={errors.title?.message}><Input autoFocus {...register('title')} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Date" error={errors.remind_on?.message}><Input type="date" {...register('remind_on')} /></Field>
        <Field label="Time" hint="Leave empty for an all-day reminder."><Input type="time" {...register('remind_time')} /></Field>
      </div>
      <Field label="Notes"><Textarea {...register('notes')} /></Field>
      <div className="flex flex-wrap justify-end gap-2">
        {r && (
          <>
            <ConfirmButton danger title="Delete reminder" message="The reminder is removed." confirmLabel="Delete" onConfirm={() => remove.mutateAsync(r.id).then(onClose)}>Delete</ConfirmButton>
            <Button variant="secondary" onClick={() => complete.mutate({ id: r.id, done: !r.done }, { onSuccess: onClose })}>{r.done ? 'Reopen' : 'Mark done'}</Button>
          </>
        )}
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Save</Button>
      </div>
    </form>
  )
}

export function ReminderDialog(props: Props) {
  const existing = useReminder(props.id)
  return (
    <Dialog open onClose={props.onClose} title={props.id ? 'Reminder' : 'New reminder'}>
      {props.id && existing.isPending ? <Skeleton className="h-40" /> : <ReminderForm {...props} />}
    </Dialog>
  )
}
