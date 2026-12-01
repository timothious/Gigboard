import { useState } from 'react'
import { Button, TaskBoard, TaskDialog, TaskList, useTasks } from '@/components'
import type { Task } from '@/lib'

export function TasksTab({ projectId }: { projectId: string }) {
  const [view, setView] = useState<'list' | 'board'>('list')
  // undefined = closed, null = new task, Task = editing
  const [editing, setEditing] = useState<Task | null | undefined>()
  const tasks = useTasks({ project_id: projectId, page_size: 100 })
  const open = (t: Task) => setEditing(t)
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <Button onClick={() => setEditing(null)}>New task</Button>
        <div role="group" aria-label="View" className="ml-auto flex gap-1">
          {(['list', 'board'] as const).map((v) => (
            <Button key={v} size="sm" variant={view === v ? 'primary' : 'secondary'} aria-pressed={view === v} onClick={() => setView(v)}>
              {v === 'list' ? 'List' : 'Board'}
            </Button>
          ))}
        </div>
      </div>
      {view === 'list' ? (
        <TaskList tasks={tasks.data?.items} loading={tasks.isPending} error={tasks.error} empty="No tasks yet. Add the first one." onOpen={open} />
      ) : (
        <TaskBoard projectId={projectId} onOpen={open} />
      )}
      <TaskDialog key={editing?.id ?? 'new'} open={editing !== undefined} onClose={() => setEditing(undefined)} task={editing ?? undefined} projectId={projectId} />
    </div>
  )
}
