import { Square, Timer } from 'lucide-react'
import { Link } from 'react-router'
import { Button } from '../ui'
import { useStopTimer, useTimer } from './api'
import { clock, useElapsed } from './elapsed'

function Running({ id, projectId, startedAt }: { id: string; projectId: string; startedAt: string }) {
  const stop = useStopTimer()
  const elapsed = useElapsed(startedAt)
  return (
    <div className="flex items-center gap-1 rounded-md border border-border px-2 py-1 text-sm" data-timer={id}>
      <Timer className="size-4 text-primary" aria-hidden />
      <Link to={`/projects/${projectId}`} className="tabular-nums hover:underline" aria-label={`Timer running ${clock(elapsed)}, open project`}>
        {clock(elapsed)}
      </Link>
      <Button variant="ghost" size="sm" aria-label="Stop timer" disabled={stop.isPending} onClick={() => stop.mutate()}>
        <Square className="size-4 fill-current" />
      </Button>
    </div>
  )
}

/** Shows the running timer in the top bar (BR-18: only one can run). */
export function TimerWidget() {
  const timer = useTimer().data
  return timer ? <Running id={timer.id} projectId={timer.project_id} startedAt={timer.started_at} /> : null
}
