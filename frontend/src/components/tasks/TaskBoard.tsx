import { useState } from 'react'
import { cn, formatDate, humanize, type Task } from '@/lib'
import { ErrorState } from '../StateViews'
import { TimerButton } from '../time'
import { Skeleton } from '../ui'
import { useBoard, useMoveTask } from './api'
import { TaskMeta } from './TaskMeta'
import { TaskStatusSelect } from './TaskStatusSelect'

interface Props {
  projectId?: string
  onOpen: (task: Task) => void
}

/**
 * Kanban board (FR-073). Cards can be dragged; every card also has a status select, which is
 * the keyboard-accessible way to move it between columns.
 */
export function TaskBoard({ projectId, onOpen }: Props) {
  const board = useBoard(projectId)
  const move = useMoveTask()
  const [dragging, setDragging] = useState<string | null>(null)

  if (board.isPending) return <Skeleton className="h-64" />
  if (board.isError) return <ErrorState message={board.error.message} onRetry={() => void board.refetch()} />

  const drop = (status: string, tasks: Task[], before?: Task) => {
    if (!dragging || dragging === before?.id) return
    const others = tasks.filter((t) => t.id !== dragging)
    const index = before ? others.findIndex((t) => t.id === before.id) : others.length
    move.mutate({ id: dragging, status, after_id: others[index - 1]?.id, before_id: others[index]?.id })
    setDragging(null)
  }

  return (
    <div className="grid gap-3 overflow-x-auto md:grid-cols-5">
      {board.data.map((col) => (
        <section
          key={col.status}
          aria-label={`${humanize(col.status)}, ${col.tasks.length} tasks`}
          onDragOver={(e) => e.preventDefault()}
          onDrop={() => drop(col.status, col.tasks)}
          className="min-h-40 min-w-48 rounded-lg bg-muted p-2"
        >
          <h3 className="mb-2 flex justify-between px-1 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            {humanize(col.status)} <span>{col.tasks.length}</span>
          </h3>
          <ul className="grid gap-2">
            {col.tasks.map((t) => (
              <li
                key={t.id}
                draggable
                onDragStart={() => setDragging(t.id)}
                onDragEnd={() => setDragging(null)}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => { e.stopPropagation(); drop(col.status, col.tasks, t) }}
                className={cn('grid gap-2 rounded-md border border-border bg-card p-2 text-sm', dragging === t.id && 'opacity-50')}
              >
                <button type="button" onClick={() => onOpen(t)} className="text-left font-medium hover:underline">{t.title}</button>
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span>{humanize(t.priority)}</span>
                  <TaskMeta task={t} />
                  {t.due_date && <span className={cn(t.overdue && 'font-medium text-danger')}>{formatDate(t.due_date)}{t.overdue && ' (overdue)'}</span>}
                </div>
                <div className="flex items-center gap-2">
                  <TaskStatusSelect task={t} className="w-auto min-w-0 flex-1" />
                  <TimerButton task={t} />
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
