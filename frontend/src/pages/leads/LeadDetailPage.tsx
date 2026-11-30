import { Link, useParams, useSearchParams } from 'react-router'
import {
  ActivityTimeline, AttachmentsPanel, Badge, Button, ConfirmButton, ErrorState, NotesPanel, PageHeader,
  PageSkeleton, StatusBadge, TabPanel, Tabs,
} from '@/components'
import { useArchiveLead, useLead } from './api'
import { ConvertDialog, LeadForm } from './components'

const TABS = [
  { id: 'details', label: 'Details' },
  { id: 'notes', label: 'Notes' },
  { id: 'files', label: 'Files' },
  { id: 'history', label: 'History' },
]

export function LeadDetailPage() {
  const { id = '' } = useParams()
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'details'
  const lead = useLead(id)
  const archive = useArchiveLead(id)

  if (lead.isPending) return <PageSkeleton />
  if (lead.isError) return <ErrorState message={lead.error.message} onRetry={() => void lead.refetch()} />
  const l = lead.data

  return (
    <>
      <PageHeader
        title={l.title}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={l.status} />
            {l.archived_at && <Badge>Archived</Badge>}
            {l.client_id && <Link className="text-primary hover:underline" to={`/clients/${l.client_id}`}>View client</Link>}
          </span>
        }
        actions={
          <>
            {l.status !== 'won' && <ConvertDialog lead={l} />}
            {l.archived_at ? (
              <Button variant="secondary" onClick={() => archive.mutate(false)}>Restore</Button>
            ) : (
              <ConfirmButton title="Archive lead" message="The lead is hidden from default lists. You can restore it later." confirmLabel="Archive" onConfirm={() => archive.mutateAsync(true)}>
                Archive
              </ConfirmButton>
            )}
          </>
        }
      />
      <Tabs tabs={TABS} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="details" value={tab}>
        <LeadForm key={l.version} lead={l} onSaved={() => undefined} />
      </TabPanel>
      <TabPanel id="notes" value={tab}><NotesPanel entity="leads" id={id} /></TabPanel>
      <TabPanel id="files" value={tab}><AttachmentsPanel entity="leads" id={id} /></TabPanel>
      <TabPanel id="history" value={tab}><ActivityTimeline path={`/leads/${id}/activities`} /></TabPanel>
    </>
  )
}
