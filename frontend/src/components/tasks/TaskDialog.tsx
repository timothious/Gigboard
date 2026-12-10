import { useState } from 'react'
import { ApiError, type Task } from '@/lib'
import { ConfirmButton } from '../ConfirmButton'
import { Button, Dialog } from '../ui'
import { useDeleteTask } from './api'
import { Checklist, Subtasks } from './TaskExtras'
import { TaskForm } from './TaskForm'

interface Props {
  open: boolean
  onClose: () => void
  /** Present when editing; absent when creating. */
  task?: Task
  projectId?: string
  /** Creating a subtask of this task. */
  parent?: Task
}

export function TaskDialog({ open, onClose, task, projectId, parent }: Props) {
  const remove = useDeleteTask()
  const [needsConfirm, setNeedsConfirm] = useState(false)
  const [subtask, setSubtask] = useState<Task | 'new' | null>(null)
  // A task with tracked time asks once more; its time entries are kept either way.
  const del = (confirm: boolean) =>
    remove.mutateAsync({ id: task!.id, confirm }).then(onClose, (e: unknown) => {
      if (e instanceof ApiError && e.code === 'confirmation_required') setNeedsConfirm(true)
    })
  return (
    <Dialog open={open} onClose={onClose} title={task ? (task.parent_task_id ? 'Edit subtask' : 'Edit task') : parent ? 'New subtask' : 'New task'} size="lg">
      {parent && <p className="mb-3 text-sm text-muted-foreground">Subtask of <strong>{parent.title}</strong>. It follows the parent's project and milestone.</p>}
      <TaskForm task={task} parent={parent} projectId={projectId} onSaved={onClose} onCancel={onClose} />
      {task && (
        <div className="mt-4 grid gap-5 border-t border-border pt-4">
          <Checklist task={task} />
          {!task.parent_task_id && <Subtasks task={task} onOpen={setSubtask} onCreate={() => setSubtask('new')} />}
        </div>
      )}
      {task && subtask === 'new' && <TaskDialog open onClose={() => setSubtask(null)} parent={task} />}
      {task && subtask && subtask !== 'new' && <TaskDialog open onClose={() => setSubtask(null)} task={subtask} />}
      {task && (
        <div className="mt-4 border-t border-border pt-4">
          {needsConfirm ? (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span>This task has tracked time. The time entries are kept.</span>
              <Button variant="danger" size="sm" onClick={() => void del(true)}>Delete anyway</Button>
            </div>
          ) : (
            <ConfirmButton danger title="Delete task" message="The task is removed from lists. Any tracked time is kept." confirmLabel="Delete" onConfirm={() => del(false)}>
              Delete task
            </ConfirmButton>
          )}
        </div>
      )}
    </Dialog>
  )
}
