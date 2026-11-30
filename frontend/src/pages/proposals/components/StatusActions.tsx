import { useState } from 'react'
import { useNavigate } from 'react-router'
import { Button, ConfirmButton, Dialog, Field, Select, Textarea } from '@/components'
import { humanize, type ProposalDetail } from '@/lib'
import { useChangeStatus, useDuplicate, useReopen } from '../api'
import { ALLOWED, REOPENABLE } from '../transitions'

function StatusDialog({ proposal }: { proposal: ProposalDetail }) {
  const options = ALLOWED[proposal.status]
  const [open, setOpen] = useState(false)
  const [to, setTo] = useState(options[0])
  const [notes, setNotes] = useState('')
  const [reason, setReason] = useState('')
  const change = useChangeStatus(proposal.id)

  const submit = async () => {
    await change.mutateAsync({
      to_status: to,
      notes: notes.trim() || undefined,
      reason: ['rejected', 'withdrawn'].includes(to) ? reason.trim() || undefined : undefined,
    })
    setOpen(false)
    setNotes('')
    setReason('')
  }

  return (
    <>
      <Button onClick={() => { setTo(options[0]); setOpen(true) }}>Change status</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Change status">
        <div className="grid gap-4">
          <Field label="Move to">
            <Select value={to} onChange={(e) => setTo(e.target.value)}>
              {options.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
            </Select>
          </Field>
          {['rejected', 'withdrawn'].includes(to) && (
            <Field label="Reason"><Textarea className="min-h-16" value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          )}
          <Field label="Notes"><Textarea className="min-h-16" value={notes} onChange={(e) => setNotes(e.target.value)} /></Field>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button disabled={change.isPending} onClick={() => void submit().catch(() => undefined)}>Update status</Button>
          </div>
        </div>
      </Dialog>
    </>
  )
}

export function StatusActions({ proposal }: { proposal: ProposalDetail }) {
  const navigate = useNavigate()
  const reopen = useReopen(proposal.id)
  const duplicate = useDuplicate(proposal.id)
  return (
    <>
      {ALLOWED[proposal.status].length > 0 && <StatusDialog proposal={proposal} />}
      {REOPENABLE.includes(proposal.status) && (
        <ConfirmButton title="Reopen proposal" message="The proposal goes back to Submitted and the reopening is logged." confirmLabel="Reopen" onConfirm={() => reopen.mutateAsync()}>
          Reopen
        </ConfirmButton>
      )}
      <Button variant="secondary" onClick={() => void duplicate.mutateAsync().then((p) => navigate(`/proposals/${p.id}`))}>
        Duplicate
      </Button>
    </>
  )
}
