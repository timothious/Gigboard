import { ListChecks, ListTree, Repeat } from 'lucide-react'
import type { Task } from '@/lib'

/** Small progress markers shown on list rows and board cards. */
export function TaskMeta({ task: t }: { task: Task }) {
  const every = t.recurrence ? `Repeats every ${t.recurrence.every === 1 ? '' : `${t.recurrence.every} `}${t.recurrence.unit}${t.recurrence.every === 1 ? '' : 's'}` : null
  return (
    <>
      {t.subtasks_total > 0 && (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground" title={`${t.subtasks_done} of ${t.subtasks_total} subtasks done`}>
          <ListTree className="size-3.5" aria-hidden /><span className="sr-only">Subtasks </span>{t.subtasks_done}/{t.subtasks_total}
        </span>
      )}
      {t.checklist_total > 0 && (
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground" title={`${t.checklist_done} of ${t.checklist_total} checklist items done`}>
          <ListChecks className="size-3.5" aria-hidden /><span className="sr-only">Checklist </span>{t.checklist_done}/{t.checklist_total}
        </span>
      )}
      {every && <Repeat className="size-3.5 text-muted-foreground" aria-label={every} role="img"><title>{every}</title></Repeat>}
    </>
  )
}
