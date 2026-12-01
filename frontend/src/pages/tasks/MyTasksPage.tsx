import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { Button, PageHeader, Select, TaskBoard, TaskDialog, useTask } from '@/components'
import { humanize, useProjectOptions, type Task } from '@/lib'
import { PRIORITIES } from '@/components'
import { QuickAdd, TaskSection } from './components'

const SECTIONS = [
  ['overdue', 'Overdue'],
  ['today', 'Today'],
  ['upcoming', 'Upcoming (7 days)'],
  ['no_date', 'No date'],
  ['recent', 'Completed recently'],
]

export function MyTasksPage() {
  const [search, setSearch] = useSearchParams()
  const [view, setView] = useState<'list' | 'board'>('list')
  const [projectId, setProjectId] = useState('')
  const [priority, setPriority] = useState('')
  const [creating, setCreating] = useState(false)
  const projects = useProjectOptions().data ?? []
  // ?task=ID (from search) opens that task; otherwise a task is opened from a click.
  const [clicked, setClicked] = useState<Task | undefined>()
  const linked = useTask(search.get('task')).data
  const editing = clicked ?? linked
  const close = () => {
    setClicked(undefined)
    setSearch((prev) => (prev.delete('task'), prev), { replace: true })
  }
  const filters = { project_id: projectId || undefined, priority__in: priority || undefined }

  return (
    <>
      <PageHeader title="My Tasks" description="What needs doing, in the order it matters." actions={<Button onClick={() => setCreating(true)}>New task</Button>} />
      <div className="mb-4 grid gap-3">
        <QuickAdd />
        <div className="flex flex-wrap items-center gap-3">
          <Select aria-label="Filter by project" className="w-48" value={projectId} onChange={(e) => setProjectId(e.target.value)}>
            <option value="">All projects</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
          <Select aria-label="Filter by priority" className="w-40" value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="">Any priority</option>
            {PRIORITIES.map((p) => <option key={p} value={p}>{humanize(p)}</option>)}
          </Select>
          <div role="group" aria-label="View" className="ml-auto flex gap-1">
            {(['list', 'board'] as const).map((v) => (
              <Button key={v} size="sm" variant={view === v ? 'primary' : 'secondary'} aria-pressed={view === v} onClick={() => setView(v)}>
                {v === 'list' ? 'List' : 'Board'}
              </Button>
            ))}
          </div>
        </div>
      </div>
      {view === 'list' ? (
        <div className="grid gap-6">
          {SECTIONS.map(([section, title]) => <TaskSection key={section} section={section} title={title} filters={filters} onOpen={setClicked} />)}
        </div>
      ) : (
        <TaskBoard projectId={projectId || undefined} onOpen={setClicked} />
      )}
      <TaskDialog key={editing?.id ?? 'edit'} open={!!editing} onClose={close} task={editing} />
      <TaskDialog key="new" open={creating} onClose={() => setCreating(false)} />
    </>
  )
}
