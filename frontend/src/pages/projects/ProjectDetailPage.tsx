import { Link, useParams, useSearchParams } from 'react-router'
import {
  ActivityTimeline, AttachmentsPanel, Badge, Button, ConfirmButton, ErrorState, NotesPanel, PageHeader, PageSkeleton,
  StatusBadge, TabPanel, Tabs,
} from '@/components'
import { formatDate, formatMoney, useClientOptions } from '@/lib'
import { useArchiveProject, useProject } from './api'
import { FinancialsTab, MilestonesTab, OverviewTab, StatusDialog, TasksTab, TimeTab } from './components'

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'milestones', label: 'Milestones' },
  { id: 'tasks', label: 'Tasks' },
  { id: 'time', label: 'Time' },
  { id: 'financials', label: 'Financials' },
  { id: 'notes', label: 'Notes' },
  { id: 'files', label: 'Files' },
  { id: 'history', label: 'History' },
]

export function ProjectDetailPage() {
  const { id = '' } = useParams()
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'overview'
  const project = useProject(id)
  const archive = useArchiveProject(id)
  const clients = useClientOptions().data

  if (project.isPending) return <PageSkeleton />
  if (project.isError) return <ErrorState message={project.error.message} onRetry={() => void project.refetch()} />
  const p = project.data

  return (
    <>
      <PageHeader
        title={p.name}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={p.status} />
            {p.archived_at && <Badge>Archived</Badge>}
            <Link className="text-primary hover:underline" to={`/clients/${p.client_id}`}>{clients?.find((c) => c.id === p.client_id)?.name ?? 'Client'}</Link>
            {p.proposal_id && <Link className="text-primary hover:underline" to={`/proposals/${p.proposal_id}`}>Proposal</Link>}
            {p.deadline && <span>Due {formatDate(p.deadline)}</span>}
            {p.budget && <span>Budget {formatMoney(p.budget)}</span>}
          </span>
        }
        actions={
          <>
            <StatusDialog project={p} />
            {p.archived_at ? (
              <Button variant="secondary" onClick={() => archive.mutate(false)}>Restore</Button>
            ) : (
              <ConfirmButton title="Archive project" message="The project is hidden from default lists but stays in reports. You can restore it later." confirmLabel="Archive" onConfirm={() => archive.mutateAsync(true)}>
                Archive
              </ConfirmButton>
            )}
          </>
        }
      />
      <Tabs tabs={TABS} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="overview" value={tab}><OverviewTab project={p} /></TabPanel>
      <TabPanel id="milestones" value={tab}><MilestonesTab projectId={id} /></TabPanel>
      <TabPanel id="tasks" value={tab}><TasksTab projectId={id} /></TabPanel>
      <TabPanel id="time" value={tab}><TimeTab project={p} /></TabPanel>
      <TabPanel id="financials" value={tab}><FinancialsTab project={p} /></TabPanel>
      <TabPanel id="notes" value={tab}><NotesPanel entity="projects" id={id} /></TabPanel>
      <TabPanel id="files" value={tab}><AttachmentsPanel entity="projects" id={id} /></TabPanel>
      <TabPanel id="history" value={tab}><ActivityTimeline path={`/projects/${id}/activities`} /></TabPanel>
    </>
  )
}
