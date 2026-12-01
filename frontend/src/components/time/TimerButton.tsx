import { Play, Square } from 'lucide-react'
import type { Task } from '@/lib'
import { ConfirmButton } from '../ConfirmButton'
import { Button } from '../ui'
import { useStartTimer, useStopTimer, useTimer } from './api'

/** Start, stop or switch the timer for a task. Hidden for personal tasks, which have no project. */
export function TimerButton({ task }: { task: Task }) {
  const timer = useTimer().data
  const start = useStartTimer()
  const stop = useStopTimer()
  if (!task.project_id) return null
  if (timer?.task_id === task.id) {
    return (
      <Button variant="secondary" size="sm" aria-label={`Stop timer for ${task.title}`} onClick={() => stop.mutate()}>
        <Square className="size-3.5 fill-current" />
      </Button>
    )
  }
  if (timer) {
    return (
      <ConfirmButton
        title="Switch timer"
        message="Another timer is running. Stop it and start timing this task?"
        confirmLabel="Switch"
        onConfirm={() => start.mutateAsync({ task_id: task.id, stop_current: true })}
      >
        <Play className="size-3.5" aria-label={`Switch timer to ${task.title}`} />
      </ConfirmButton>
    )
  }
  return (
    <Button variant="secondary" size="sm" aria-label={`Start timer for ${task.title}`} onClick={() => start.mutate({ task_id: task.id })}>
      <Play className="size-3.5" />
    </Button>
  )
}
