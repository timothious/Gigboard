import { Checkbox } from '../ui'
import { Badge, Skeleton } from '../ui'
import { cn, formatDate, humanize, toast, type Task } from '@/lib'
import { EmptyState, ErrorState } from '../StateViews'
import { TimerButton } from '../time'
import { useChangeTaskStatus } from './api'
import { TaskMeta } from './TaskMeta'
import { TaskStatusSelect } from './TaskStatusSelect'

const PRIORITY_TONE = { urgent: 'red', high: 'amber', medium: 'blue', low: 'neutral' } as const

interface Props {
  tasks?: Task[]
  loading?: boolean
  error?: Error | null
  empty: string
  onOpen: (task: Task) => void
}

export function TaskList({ tasks, loading, error, empty, onOpen }: Props) {
  const change = useChangeTaskStatus()
  if (loading) return <Skeleton className="h-24" />
  if (error) return <ErrorState message={error.message} />
  if (!tasks?.length) return <EmptyState title={empty} />
  return (
    <ul className="grid gap-2">
      {tasks.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center gap-3 rounded-md border border-border bg-card px-3 py-2 text-sm">
          <Checkbox
            label=""
            aria-label={`Mark "${t.title}" ${t.status === 'completed' ? 'not done' : 'done'}`}
            checked={t.status === 'completed'}
            onChange={(e) =>
              change.mutate(
                { id: t.id, to_status: e.target.checked ? 'completed' : 'todo' },
                { onError: () => toast.error('Could not update the task.') },
              )
            }
          />
          <button type="button" onClick={() => onOpen(t)} className={cn('min-w-0 flex-1 truncate text-left font-medium hover:underline', t.status === 'completed' && 'text-muted-foreground line-through')}>
            {t.title}
          </button>
          <TaskMeta task={t} />
          <Badge tone={PRIORITY_TONE[t.priority as keyof typeof PRIORITY_TONE]}>{humanize(t.priority)}</Badge>
          {t.due_date && (
            <span className={cn('tabular-nums', t.overdue && 'font-medium text-danger')}>
              {formatDate(t.due_date)}{t.overdue && ' (overdue)'}
            </span>
          )}
          {t.actual_hours > 0 && <span className="tabular-nums text-muted-foreground">{t.actual_hours}h</span>}
          <TaskStatusSelect task={t} />
          <TimerButton task={t} />
        </li>
      ))}
    </ul>
  )
}
