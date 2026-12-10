import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'
import { Button, Field, Input, Select, Textarea } from '@/components/ui'
import { applyApiErrors, emptyToNull, humanize, text, useMilestones, useProjectOptions, type Task } from '@/lib'
import { PRIORITIES, useCreateTask, useUpdateTask } from './api'

const schema = z
  .object({
    title: text(300).min(1, 'Enter a title.'),
    description: z.string(),
    project_id: z.string(),
    milestone_id: z.string(),
    priority: z.enum(['low', 'medium', 'high', 'urgent']),
    start_date: z.string(),
    due_date: z.string(),
    estimated_hours: z.union([z.literal(''), z.string().regex(/^\d{1,5}(\.\d{1,2})?$/, 'Use a number like 6 or 6.5.')]),
    repeat_unit: z.enum(['', 'day', 'week', 'month']),
    repeat_every: z.string().regex(/^\d{1,3}$/, 'Use a whole number.').refine((v) => +v >= 1 && +v <= 365, 'Use 1 to 365.'),
  })
  .refine((v) => !v.start_date || !v.due_date || v.due_date >= v.start_date, {
    path: ['due_date'],
    message: 'The due date cannot be before the start date.',
  })
type Values = z.infer<typeof schema>

interface Props {
  task?: Task
  /** Creating a subtask: the project and milestone come from the parent. */
  parent?: Task
  /** Pre-selects the project when creating from a project page. */
  projectId?: string
  onSaved: (task: Task) => void
  onCancel?: () => void
}

export function TaskForm({ task, parent, projectId, onSaved, onCancel }: Props) {
  const projects = useProjectOptions().data ?? []
  const create = useCreateTask()
  const update = useUpdateTask(task?.id ?? '')
  const { register, handleSubmit, setError, setValue, control, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: task?.title ?? '', description: task?.description ?? '', project_id: task?.project_id ?? projectId ?? '',
      milestone_id: task?.milestone_id ?? '', priority: (task?.priority as Values['priority']) ?? 'medium',
      start_date: task?.start_date ?? '', due_date: task?.due_date ?? '',
      estimated_hours: task?.estimated_hours?.toString() ?? '',
      repeat_unit: task?.recurrence?.unit ?? '', repeat_every: String(task?.recurrence?.every ?? 1),
    },
  })
  const project = useWatch({ control, name: 'project_id' })
  const milestones = useMilestones(project || undefined).data ?? []

  const repeats = useWatch({ control, name: 'repeat_unit' })
  const isSubtask = !!parent || !!task?.parent_task_id
  const lockedProject = isSubtask || (task?.subtasks_total ?? 0) > 0

  const onSubmit = handleSubmit(async ({ title, priority, estimated_hours, repeat_unit, repeat_every, project_id, milestone_id, ...rest }) => {
    const body = {
      title, priority, estimated_hours: estimated_hours ? Number(estimated_hours) : null, ...emptyToNull(rest),
      recurrence: repeat_unit ? { unit: repeat_unit, every: Number(repeat_every) } : null,
      // A subtask follows its parent, and a task that has subtasks keeps its project.
      ...(lockedProject && task ? {} : parent ? { parent_task_id: parent.id } : emptyToNull({ project_id, milestone_id })),
    }
    try {
      onSaved(task ? await update.mutateAsync(body as never) : await create.mutateAsync(body as never))
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <Field label="Title" error={errors.title?.message}><Input autoFocus {...register('title')} /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        {!isSubtask && (
          <>
            <Field label="Project" hint={lockedProject ? 'A task with subtasks keeps its project.' : 'Leave empty for a personal task.'}>
              <Select disabled={lockedProject} {...register('project_id', { onChange: () => setValue('milestone_id', '') })}>
                <option value="">Personal task</option>
                {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </Field>
            <Field label="Milestone" error={errors.milestone_id?.message}>
              <Select disabled={!project || lockedProject} {...register('milestone_id')}>
                <option value="">None</option>
                {milestones.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
              </Select>
            </Field>
          </>
        )}
        <Field label="Priority">
          <Select {...register('priority')}>{PRIORITIES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}</Select>
        </Field>
        <Field label="Estimated hours" error={errors.estimated_hours?.message}><Input inputMode="decimal" {...register('estimated_hours')} /></Field>
        <Field label="Start date"><Input type="date" {...register('start_date')} /></Field>
        <Field label="Due date" error={errors.due_date?.message}><Input type="date" {...register('due_date')} /></Field>
        {!isSubtask && (
          <>
            <Field label="Repeats" hint={repeats ? 'Finishing it creates the next one.' : undefined}>
              <Select {...register('repeat_unit')}>
                <option value="">Does not repeat</option>
                <option value="day">Daily</option>
                <option value="week">Weekly</option>
                <option value="month">Monthly</option>
              </Select>
            </Field>
            {repeats && <Field label={`Every how many ${repeats}s`} error={errors.repeat_every?.message}><Input inputMode="numeric" {...register('repeat_every')} /></Field>}
          </>
        )}
      </div>
      <Field label="Description"><Textarea {...register('description')} /></Field>
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" disabled={isSubmitting}>{task ? 'Save changes' : 'Create task'}</Button>
      </div>
    </form>
  )
}
