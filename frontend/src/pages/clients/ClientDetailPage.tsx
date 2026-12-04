import { useParams, useSearchParams } from 'react-router'
import {
  ActivityTimeline, AttachmentsPanel, Badge, Button, ErrorState, NotesPanel, PageHeader,
  PageSkeleton, StatusBadge, TabPanel, Tabs,
} from '@/components'
import { useArchiveClient, useClient, useClientLeads, useClientProjects, useClientProposals } from './api'
import { ArchiveClientButton, ClientForm, ContactsTab, FinanceTab, RelatedList } from './components'

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'contacts', label: 'Contacts' },
  { id: 'proposals', label: 'Proposals' },
  { id: 'projects', label: 'Projects' },
  { id: 'finance', label: 'Finance' },
  { id: 'leads', label: 'Leads' },
  { id: 'notes', label: 'Notes' },
  { id: 'files', label: 'Files' },
  { id: 'timeline', label: 'Timeline' },
]

export function ClientDetailPage() {
  const { id = '' } = useParams()
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'overview'
  const client = useClient(id)
  const archive = useArchiveClient(id)
  const proposals = useClientProposals(id)
  const leads = useClientLeads(id)
  const projects = useClientProjects(id)

  if (client.isPending) return <PageSkeleton />
  if (client.isError) return <ErrorState message={client.error.message} onRetry={() => void client.refetch()} />
  const c = client.data

  return (
    <>
      <PageHeader
        title={c.name}
        description={<span className="flex items-center gap-2"><StatusBadge status={c.status} />{c.archived_at && <Badge>Archived</Badge>}{c.company}</span>}
        actions={
          c.archived_at ? (
            <Button variant="secondary" onClick={() => archive.mutate({ archive: false })}>Restore</Button>
          ) : (
            <ArchiveClientButton clientId={id} />
          )
        }
      />
      <Tabs tabs={TABS} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="overview" value={tab}><ClientForm key={c.version} client={c} onSaved={() => undefined} /></TabPanel>
      <TabPanel id="contacts" value={tab}><ContactsTab clientId={id} contacts={c.contacts} /></TabPanel>
      <TabPanel id="proposals" value={tab}>
        <RelatedList
          loading={proposals.isPending} error={proposals.error} empty="No proposals for this client yet."
          items={proposals.data?.items.map((p) => ({ id: p.id, to: `/proposals/${p.id}`, title: p.job_title, status: p.status, date: p.submitted_at }))}
        />
      </TabPanel>
      <TabPanel id="projects" value={tab}>
        <RelatedList
          loading={projects.isPending} error={projects.error} empty="No projects for this client yet."
          items={projects.data?.items.map((p) => ({ id: p.id, to: `/projects/${p.id}`, title: p.name, status: p.status, date: p.deadline }))}
        />
      </TabPanel>
      <TabPanel id="finance" value={tab}><FinanceTab client={c} /></TabPanel>
      <TabPanel id="leads" value={tab}>
        <RelatedList
          loading={leads.isPending} error={leads.error} empty="No leads linked to this client."
          items={leads.data?.items.map((l) => ({ id: l.id, to: `/leads/${l.id}`, title: l.title, status: l.status, date: l.created_at }))}
        />
      </TabPanel>
      <TabPanel id="notes" value={tab}><NotesPanel entity="clients" id={id} /></TabPanel>
      <TabPanel id="files" value={tab}><AttachmentsPanel entity="clients" id={id} /></TabPanel>
      <TabPanel id="timeline" value={tab}><ActivityTimeline path={`/clients/${id}/timeline`} /></TabPanel>
    </>
  )
}
