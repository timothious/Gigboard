import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Dialog, Field, Input } from '@/components'
import type { ProposalDetail } from '@/lib'
import { useCreateProjectFromProposal, useProposalProject } from '../api'

function CreateProjectDialog({ proposal }: { proposal: ProposalDetail }) {
  const navigate = useNavigate()
  const create = useCreateProjectFromProposal(proposal.id)
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [start, setStart] = useState('')
  const [deadline, setDeadline] = useState('')
  const [error, setError] = useState<string | null>(null)

  const submit = () =>
    create
      .mutateAsync({ name: name.trim() || undefined, start_date: start || undefined, deadline: deadline || undefined })
      .then((p) => navigate(`/projects/${p.id}`), (e: Error) => setError(e.message))

  return (
    <>
      <Button onClick={() => { setError(null); setOpen(true) }}>Create project</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Create project from this proposal">
        <form className="grid gap-4" onSubmit={(e) => { e.preventDefault(); void submit() }}>
          <p className="text-sm text-muted-foreground">The client, budget, currency and platform are copied from the proposal.</p>
          <Field label="Project name" hint="Defaults to the job title."><Input autoFocus value={name} placeholder={proposal.job_title} onChange={(e) => setName(e.target.value)} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Start date"><Input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
            <Field label="Deadline"><Input type="date" value={deadline} onChange={(e) => setDeadline(e.target.value)} /></Field>
          </div>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={create.isPending}>Create project</Button>
          </div>
        </form>
      </Dialog>
    </>
  )
}

/** For an accepted proposal: link to its project, or offer to create it (FR-035). */
export function ProjectAction({ proposal }: { proposal: ProposalDetail }) {
  const project = useProposalProject(proposal.id)
  if (project.isPending) return null
  return project.data ? (
    <Link to={`/projects/${project.data.id}`} className="inline-flex h-9 items-center rounded-md border border-input bg-card px-4 text-sm font-medium hover:bg-muted">
      View project
    </Link>
  ) : (
    <CreateProjectDialog proposal={proposal} />
  )
}
