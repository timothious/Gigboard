import { useState } from 'react'
import { Button, Dialog, Field, Select } from '@/components'
import { ApiError, humanize, type Project } from '@/lib'
import { PROJECT_STATUSES, useChangeProjectStatus } from '../api'

export function StatusDialog({ project }: { project: Project }) {
  const change = useChangeProjectStatus(project.id)
  const [open, setOpen] = useState(false)
  const [to, setTo] = useState(project.status)
  const [warning, setWarning] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const submit = (override = false) =>
    change.mutateAsync({ to_status: to, override }).then(
      () => setOpen(false),
      (e: unknown) => {
        // BR-20: open work needs an explicit override before completing.
        if (e instanceof ApiError && e.code === 'needs_override') setWarning(e.message)
        else setError(e instanceof Error ? e.message : 'Could not change the status.')
      },
    )

  return (
    <>
      <Button onClick={() => { setTo(project.status); setWarning(null); setError(null); setOpen(true) }}>Change status</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Change project status">
        <div className="grid gap-4">
          <Field label="Status">
            <Select value={to} onChange={(e) => { setTo(e.target.value); setWarning(null) }}>
              {PROJECT_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </Select>
          </Field>
          {warning && <p role="alert" className="text-sm text-danger">{warning}</p>}
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            {warning ? (
              <Button variant="danger" disabled={change.isPending} onClick={() => void submit(true)}>Complete anyway</Button>
            ) : (
              <Button disabled={to === project.status || change.isPending} onClick={() => void submit()}>Update status</Button>
            )}
          </div>
        </div>
      </Dialog>
    </>
  )
}
