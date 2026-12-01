import { useState } from 'react'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { Button, ConfirmButton, Dialog, EmptyState, ErrorState, Field, Input, ProgressBar, Select, Skeleton, Textarea } from '@/components'
import { applyApiErrors, cn, emptyToNull, formatDate, humanize, useMilestones, type Milestone } from '@/lib'
import { MILESTONE_STATUSES, useDeleteMilestone, useReorderMilestones, useSaveMilestone } from '../api'
import { milestoneSchema, type MilestoneValues } from '../schema'

function MilestoneForm({ projectId, milestone, onDone }: { projectId: string; milestone?: Milestone; onDone: () => void }) {
  const save = useSaveMilestone(projectId, milestone?.id)
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<MilestoneValues>({
    resolver: zodResolver(milestoneSchema),
    defaultValues: { title: milestone?.title ?? '', description: milestone?.description ?? '', due_date: milestone?.due_date ?? '', amount: milestone?.amount ?? '' },
  })
  const onSubmit = handleSubmit(async ({ title, ...rest }) => {
    try {
      await save.mutateAsync({ title, ...emptyToNull(rest) })
      onDone()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })
  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Title" error={errors.title?.message}><Input autoFocus {...register('title')} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Due date"><Input type="date" {...register('due_date')} /></Field>
        <Field label="Amount (optional)" error={errors.amount?.message}><Input inputMode="decimal" {...register('amount')} /></Field>
      </div>
      <Field label="Description"><Textarea className="min-h-20" {...register('description')} /></Field>
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onDone}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>Save milestone</Button>
      </div>
    </form>
  )
}

export function MilestonesTab({ projectId }: { projectId: string }) {
  // undefined = closed, null = new, Milestone = editing
  const [editing, setEditing] = useState<Milestone | null | undefined>()
  const milestones = useMilestones(projectId)
  const patch = useSaveMilestone(projectId)
  const reorder = useReorderMilestones(projectId)
  const remove = useDeleteMilestone()

  const move = (index: number, step: number) => {
    const ids = milestones.data!.map((m) => m.id)
    ;[ids[index], ids[index + step]] = [ids[index + step], ids[index]]
    reorder.mutate(ids)
  }

  return (
    <div className="grid gap-4">
      <div><Button onClick={() => setEditing(null)}>Add milestone</Button></div>
      {milestones.isPending && <Skeleton className="h-24" />}
      {milestones.isError && <ErrorState message={milestones.error.message} onRetry={() => void milestones.refetch()} />}
      {milestones.data && (milestones.data.length ? (
        <ol className="grid gap-2">
          {milestones.data.map((m, i, all) => (
            <li key={m.id} className="grid gap-2 rounded-md border border-border bg-card p-3 text-sm">
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex flex-col">
                  <button type="button" aria-label={`Move ${m.title} up`} disabled={i === 0} onClick={() => move(i, -1)} className="rounded p-0.5 hover:bg-muted disabled:opacity-30"><ArrowUp className="size-3.5" /></button>
                  <button type="button" aria-label={`Move ${m.title} down`} disabled={i === all.length - 1} onClick={() => move(i, 1)} className="rounded p-0.5 hover:bg-muted disabled:opacity-30"><ArrowDown className="size-3.5" /></button>
                </div>
                <span className="min-w-0 flex-1 font-medium">{m.title}</span>
                {m.due_date && <span className={cn('tabular-nums', m.overdue && 'font-medium text-danger')}>{formatDate(m.due_date)}{m.overdue && ' (overdue)'}</span>}
                <Select aria-label={`Status of ${m.title}`} className="h-8 w-36" value={m.status} onChange={(e) => patch.mutate({ status: e.target.value })} data-milestone={m.id}>
                  {MILESTONE_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
                </Select>
                <Button size="sm" variant="secondary" onClick={() => setEditing(m)}>Edit</Button>
                <ConfirmButton danger title="Delete milestone" message="Its tasks are kept and simply lose the milestone." confirmLabel="Delete" onConfirm={() => remove.mutateAsync(m.id)}>Delete</ConfirmButton>
              </div>
              <ProgressBar percent={m.progress_percent} label={`Progress of ${m.title}`} />
              <p className="text-xs text-muted-foreground">
                {m.tasks_completed} of {m.tasks_total} tasks done
                {m.tasks_total > 0 && m.progress_percent === 100 && m.status !== 'completed' && (
                  <> · All tasks are done. <button type="button" className="text-primary hover:underline" onClick={() => patch.mutate({ status: 'completed' })}>Mark milestone completed</button></>
                )}
              </p>
            </li>
          ))}
        </ol>
      ) : <EmptyState title="No milestones yet">Split the project into stages with their own due dates.</EmptyState>)}
      <Dialog open={editing !== undefined} onClose={() => setEditing(undefined)} title={editing ? 'Edit milestone' : 'Add milestone'}>
        <MilestoneForm projectId={projectId} milestone={editing ?? undefined} onDone={() => setEditing(undefined)} />
      </Dialog>
    </div>
  )
}
