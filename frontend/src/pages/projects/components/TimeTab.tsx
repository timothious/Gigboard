import { useState } from 'react'
import { Download, Play } from 'lucide-react'
import {
  Badge, Button, clock, ConfirmButton, DataTable, Dialog, Pagination, TimeEntryForm, useDeleteEntry, useStartTimer,
  useTimeEntries, useTimer, type Column,
} from '@/components'
import { formatDate, type Project, type TimeEntry } from '@/lib'

export function TimeTab({ project }: { project: Project }) {
  const [page, setPage] = useState(1)
  const [logging, setLogging] = useState(false)
  const entries = useTimeEntries({ project_id: project.id, page, page_size: 25 })
  const remove = useDeleteEntry()
  const timer = useTimer().data
  const start = useStartTimer()

  const columns: Column<TimeEntry>[] = [
    { key: 'when', header: 'Started', cell: (e) => formatDate(e.started_at, true) },
    { key: 'duration', header: 'Duration', align: 'right', cell: (e) => (e.is_running ? <Badge tone="blue">Running</Badge> : clock(e.duration_seconds ?? 0)) },
    { key: 'billable', header: 'Billable', cell: (e) => (e.billable ? 'Yes' : 'No') },
    { key: 'note', header: 'Note', cell: (e) => e.note ?? '—' },
    {
      key: 'actions', header: '',
      cell: (e) => !e.is_running && (
        <ConfirmButton danger title="Delete time entry" message="This entry is removed from the project's time." confirmLabel="Delete" onConfirm={() => remove.mutateAsync(e.id)}>Delete</ConfirmButton>
      ),
    },
  ]
  const year = new Date()
  const from = new Date(year.getTime() - 364 * 86400_000).toISOString().slice(0, 10)

  return (
    <div className="grid gap-4">
      <p className="text-sm">Tracked so far: <strong className="tabular-nums">{project.progress.actual_hours} h</strong>
        {project.progress.estimated_hours > 0 && <> of {project.progress.estimated_hours} h estimated</>}</p>
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setLogging(true)}>Log time</Button>
        {timer ? (
          <ConfirmButton title="Switch timer" message="Another timer is running. Stop it and start timing this project?" confirmLabel="Switch" onConfirm={() => start.mutateAsync({ project_id: project.id, stop_current: true })}>
            <Play className="size-4" aria-hidden /> Start project timer
          </ConfirmButton>
        ) : (
          <Button variant="secondary" onClick={() => start.mutate({ project_id: project.id })}><Play className="size-4" aria-hidden /> Start project timer</Button>
        )}
        <a href={`/api/v1/time/export.csv?from=${from}&to=${new Date().toISOString().slice(0, 10)}`} className="ml-auto inline-flex items-center gap-1 text-sm text-primary hover:underline">
          <Download className="size-4" aria-hidden /> Export last 12 months (CSV)
        </a>
      </div>
      <DataTable caption="Time entries" columns={columns} rows={entries.data?.items} rowKey={(e) => e.id} loading={entries.isPending} error={entries.error} empty="Log time by hand or start a timer from a task." />
      {entries.data && <Pagination page={page} totalPages={entries.data.total_pages} total={entries.data.total} onPage={setPage} />}
      <Dialog open={logging} onClose={() => setLogging(false)} title="Log time">
        <TimeEntryForm projectId={project.id} onDone={() => setLogging(false)} />
      </Dialog>
    </div>
  )
}
