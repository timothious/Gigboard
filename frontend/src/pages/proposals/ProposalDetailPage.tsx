import { Link, useParams, useSearchParams } from 'react-router'
import {
  ActivityTimeline, AttachmentsPanel, Badge, Button, ConfirmButton, ErrorState, NotesPanel, PageHeader, PageSkeleton,
  TabPanel, Tabs,
} from '@/components'
import { formatDate } from '@/lib'
import { useArchiveProposal, useProposal } from './api'
import { EventsTab, ProjectAction, ProposalForm, StatusActions, StatusStepper, VersionsTab } from './components'

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'versions', label: 'Versions' },
  { id: 'events', label: 'Events' },
  { id: 'notes', label: 'Notes' },
  { id: 'files', label: 'Files' },
  { id: 'history', label: 'History' },
]

export function ProposalDetailPage() {
  const { id = '' } = useParams()
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'overview'
  const proposal = useProposal(id)
  const archive = useArchiveProposal(id)

  if (proposal.isPending) return <PageSkeleton />
  if (proposal.isError) return <ErrorState message={proposal.error.message} onRetry={() => void proposal.refetch()} />
  const p = proposal.data

  return (
    <>
      <PageHeader
        title={p.job_title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            {p.platform.name}
            {p.client_id && <Link className="text-primary hover:underline" to={`/clients/${p.client_id}`}>View client</Link>}
            {p.submitted_at && <span>Submitted {formatDate(p.submitted_at)}</span>}
            {p.expires_at && <span>Expires {formatDate(p.expires_at)}</span>}
            {p.archived_at && <Badge>Archived</Badge>}
          </span>
        }
        actions={
          <>
            {p.status === 'accepted' && <ProjectAction proposal={p} />}
            <StatusActions proposal={p} />
            {p.archived_at ? (
              <Button variant="secondary" onClick={() => archive.mutate(false)}>Restore</Button>
            ) : (
              <ConfirmButton title="Archive proposal" message="The proposal is hidden from default lists. You can restore it later." confirmLabel="Archive" onConfirm={() => archive.mutateAsync(true)}>
                Archive
              </ConfirmButton>
            )}
          </>
        }
      />
      <StatusStepper proposal={p} />
      {p.closed_reason && <p className="mb-4 text-sm"><span className="font-medium">Closed because:</span> {p.closed_reason}</p>}
      <Tabs tabs={TABS} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="overview" value={tab}><ProposalForm key={p.version} proposal={p} onSaved={() => undefined} /></TabPanel>
      <TabPanel id="versions" value={tab}><VersionsTab proposal={p} /></TabPanel>
      <TabPanel id="events" value={tab}><EventsTab proposal={p} /></TabPanel>
      <TabPanel id="notes" value={tab}><NotesPanel entity="proposals" id={id} /></TabPanel>
      <TabPanel id="files" value={tab}><AttachmentsPanel entity="proposals" id={id} /></TabPanel>
      <TabPanel id="history" value={tab}><ActivityTimeline path={`/proposals/${id}/activities`} /></TabPanel>
    </>
  )
}
