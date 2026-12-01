import { useState } from 'react'
import { ApiError, type Task } from '@/lib'
import { ConfirmButton } from '../ConfirmButton'
import { Button, Dialog } from '../ui'
import { useDeleteTask } from './api'
import { TaskForm } from './TaskForm'

interface Props {
  open: boolean
  onClose: () => void
  /** Present when editing; absent when creating. */
  task?: Task
  projectId?: string
}

export function TaskDialog({ open, onClose, task, projectId }: Props) {
  const remove = useDeleteTask()
  const [needsConfirm, setNeedsConfirm] = useState(false)
  // A task with tracked time asks once more; its time entries are kept either way.
  const del = (confirm: boolean) =>
    remove.mutateAsync({ id: task!.id, confirm }).then(onClose, (e: unknown) => {
      if (e instanceof ApiError && e.code === 'confirmation_required') setNeedsConfirm(true)
    })
  return (
    <Dialog open={open} onClose={onClose} title={task ? 'Edit task' : 'New task'} size="lg">
      <TaskForm task={task} projectId={projectId} onSaved={onClose} onCancel={onClose} />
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
