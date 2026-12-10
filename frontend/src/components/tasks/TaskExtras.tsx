import { useState } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { cn, formatDate, type Task } from '@/lib'
import { Button, Checkbox, Input } from '../ui'
import { useAddChecklistItem, useChangeTaskStatus, useChecklist, useDeleteChecklistItem, useSubtasks, useUpdateChecklistItem } from './api'

function AddLine({ label, onAdd }: { label: string; onAdd: (value: string) => Promise<unknown> }) {
  const [value, setValue] = useState('')
  const submit = async () => {
    const v = value.trim()
    if (!v) return
    await onAdd(v).then(() => setValue(''), () => undefined)
  }
  return (
    <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); void submit() }}>
      <Input aria-label={label} placeholder={label} value={value} onChange={(e) => setValue(e.target.value)} />
      <Button type="submit" variant="secondary" disabled={!value.trim()}><Plus className="mr-1 size-4" aria-hidden />Add</Button>
    </form>
  )
}

export function Checklist({ task }: { task: Task }) {
  const items = useChecklist(task.id)
  const add = useAddChecklistItem(task.id)
  const update = useUpdateChecklistItem(task.id)
  const remove = useDeleteChecklistItem(task.id)
  return (
    <section aria-label="Checklist" className="grid gap-2">
      <h3 className="font-medium">Checklist{task.checklist_total > 0 && <span className="ml-2 text-xs font-normal text-muted-foreground">{task.checklist_done}/{task.checklist_total}</span>}</h3>
      <ul className="grid gap-1">
        {items.data?.map((i) => (
          <li key={i.id} className="flex items-center gap-2 text-sm">
            <Checkbox label="" aria-label={`${i.title}: ${i.done ? 'done' : 'not done'}`} checked={i.done} onChange={(e) => update.mutate({ id: i.id, done: e.target.checked })} />
            <span className={cn('min-w-0 flex-1 break-words', i.done && 'text-muted-foreground line-through')}>{i.title}</span>
            <Button variant="ghost" size="sm" aria-label={`Remove ${i.title}`} onClick={() => remove.mutate(i.id)}><Trash2 className="size-4" aria-hidden /></Button>
          </li>
        ))}
      </ul>
      <AddLine label="Add a checklist item" onAdd={(title) => add.mutateAsync(title)} />
    </section>
  )
}

interface SubtasksProps {
  task: Task
  onOpen: (task: Task) => void
  /** Creating a subtask opens the new-task dialog; the parent supplies the project. */
  onCreate: () => void
}

export function Subtasks({ task, onOpen, onCreate }: SubtasksProps) {
  const subtasks = useSubtasks(task.id)
  const change = useChangeTaskStatus()
  return (
    <section aria-label="Subtasks" className="grid gap-2">
      <div className="flex items-center justify-between">
        <h3 className="font-medium">Subtasks{task.subtasks_total > 0 && <span className="ml-2 text-xs font-normal text-muted-foreground">{task.subtasks_done}/{task.subtasks_total}</span>}</h3>
        <Button variant="secondary" size="sm" onClick={onCreate}><Plus className="mr-1 size-4" aria-hidden />Add subtask</Button>
      </div>
      <ul className="grid gap-1">
        {subtasks.data?.map((s) => (
          <li key={s.id} className="flex items-center gap-2 text-sm">
            <Checkbox label="" aria-label={`Mark "${s.title}" ${s.status === 'completed' ? 'not done' : 'done'}`} checked={s.status === 'completed'} onChange={(e) => change.mutate({ id: s.id, to_status: e.target.checked ? 'completed' : 'todo' })} />
            <button type="button" onClick={() => onOpen(s)} className={cn('min-w-0 flex-1 truncate text-left hover:underline', s.status === 'completed' && 'text-muted-foreground line-through')}>{s.title}</button>
            {s.due_date && <span className={cn('tabular-nums text-xs', s.overdue && 'text-danger')}>{formatDate(s.due_date)}</span>}
          </li>
        ))}
        {subtasks.data?.length === 0 && <li className="text-sm text-muted-foreground">No subtasks yet.</li>}
      </ul>
    </section>
  )
}
