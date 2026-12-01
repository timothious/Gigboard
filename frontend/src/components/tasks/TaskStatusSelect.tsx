import { useState } from 'react'
import { Button, Dialog, Field, Input, Select } from '@/components/ui'
import { ApiError, cn, humanize, toast, type Task } from '@/lib'
import { TASK_STATUSES, useChangeTaskStatus } from './api'

/** Changes a task's status. Choosing Blocked asks for the required reason first. */
export function TaskStatusSelect({ task, className }: { task: Task; className?: string }) {
  const change = useChangeTaskStatus()
  const [asking, setAsking] = useState(false)
  const [reason, setReason] = useState('')

  const apply = (to_status: string, blocked_reason?: string) =>
    change.mutateAsync({ id: task.id, to_status, blocked_reason }).then(
      () => setAsking(false),
      (e: unknown) => toast.error(e instanceof ApiError ? e.message : 'Could not change the status.'),
    )

  return (
    <>
      <Select
        aria-label={`Status of ${task.title}`}
        className={cn('h-8 w-36', className)}
        value={task.status}
        onChange={(e) => (e.target.value === 'blocked' ? setAsking(true) : void apply(e.target.value))}
      >
        {TASK_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
      </Select>
      <Dialog open={asking} onClose={() => setAsking(false)} title="Why is it blocked?">
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); void apply('blocked', reason.trim()) }}>
          <Field label="Reason"><Input autoFocus value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setAsking(false)}>Cancel</Button>
            <Button type="submit" disabled={!reason.trim() || change.isPending}>Mark as blocked</Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}
