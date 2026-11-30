import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Checkbox, DataTable, Dialog, PageHeader, Pagination, SearchInput, Select, StatusBadge, type Column } from '@/components'
import { cn, formatDate, formatMoney, humanize, todayInTimeZone, useListParams, type Lead } from '@/lib'
import { CLOSED, LEAD_STATUSES, useLeads } from './api'
import { LeadForm } from './components'

export function LeadsPage() {
  const navigate = useNavigate()
  const { params, set, page } = useListParams()
  const [creating, setCreating] = useState(false)
  const leads = useLeads({ ...params, page_size: 25 })
  const today = todayInTimeZone()

  const columns: Column<Lead>[] = [
    {
      key: 'title', header: 'Title', sortKey: 'title',
      cell: (l) => (
        <Link to={`/leads/${l.id}`} className="font-medium hover:underline">
          {l.title}
          {l.archived_at && <span className="ml-2 text-xs font-normal text-muted-foreground">(archived)</span>}
        </Link>
      ),
    },
    { key: 'company', header: 'Company', sortKey: 'company', cell: (l) => l.company ?? '—' },
    { key: 'platform', header: 'Platform', cell: (l) => l.platform.name },
    { key: 'status', header: 'Status', sortKey: 'status', cell: (l) => <StatusBadge status={l.status} /> },
    { key: 'value', header: 'Value', sortKey: 'potential_value', align: 'right', cell: (l) => formatMoney(l.potential_value) },
    {
      key: 'follow', header: 'Follow-up', sortKey: 'follow_up_date',
      cell: (l) => {
        const overdue = !!l.follow_up_date && l.follow_up_date < today && !CLOSED.includes(l.status)
        return <span className={cn(overdue && 'font-medium text-danger')}>{formatDate(l.follow_up_date)}{overdue && ' (overdue)'}</span>
      },
    },
  ]

  return (
    <>
      <PageHeader title="Leads" description="Opportunities before they become clients." actions={<Button onClick={() => setCreating(true)}>New lead</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search leads" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by status" className="w-44" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          {LEAD_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </Select>
        <Checkbox label="Overdue follow-ups" checked={params.overdue === 'true'} onChange={(e) => set({ overdue: e.target.checked ? 'true' : undefined })} />
        <Checkbox label="Show archived" checked={params.include_archived === 'true'} onChange={(e) => set({ include_archived: e.target.checked ? 'true' : undefined })} />
      </div>
      <DataTable
        caption="Leads"
        columns={columns}
        rows={leads.data?.items}
        rowKey={(l) => l.id}
        loading={leads.isPending}
        error={leads.error}
        onRetry={() => void leads.refetch()}
        sort={params.sort}
        onSort={(sort) => set({ sort })}
        onRowClick={(l) => void navigate(`/leads/${l.id}`)}
        empty="Create a lead to start tracking an opportunity."
      />
      {leads.data && <Pagination page={page} totalPages={leads.data.total_pages} total={leads.data.total} onPage={(p) => set({ page: String(p) })} />}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New lead" size="lg">
        <LeadForm onCancel={() => setCreating(false)} onSaved={(l) => void navigate(`/leads/${l.id}`)} />
      </Dialog>
    </>
  )
}
