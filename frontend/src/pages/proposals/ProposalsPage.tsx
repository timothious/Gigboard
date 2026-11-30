import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Checkbox, DataTable, Dialog, PageHeader, Pagination, SearchInput, Select, StatusBadge, type Column } from '@/components'
import { formatDate, formatMoney, humanize, useListParams, usePlatforms, type Proposal } from '@/lib'
import { useProposals } from './api'
import { ConversionStrip, ProposalForm } from './components'
import { PROPOSAL_STATUSES } from './transitions'

const columns: Column<Proposal>[] = [
  {
    key: 'title', header: 'Job', sortKey: 'job_title',
    cell: (p) => (
      <Link to={`/proposals/${p.id}`} className="font-medium hover:underline">
        {p.job_title}
        {p.archived_at && <span className="ml-2 text-xs font-normal text-muted-foreground">(archived)</span>}
      </Link>
    ),
  },
  { key: 'platform', header: 'Platform', cell: (p) => p.platform.name },
  { key: 'status', header: 'Status', sortKey: 'status', cell: (p) => <StatusBadge status={p.status} /> },
  {
    key: 'amount', header: 'Amount', sortKey: 'proposed_amount', align: 'right',
    cell: (p) => (p.pricing_type === 'hourly' && p.hourly_rate ? `${formatMoney({ amount: p.hourly_rate, currency: p.currency })}/h` : formatMoney(p.proposed_amount)),
  },
  { key: 'submitted', header: 'Submitted', sortKey: 'submitted_at', cell: (p) => formatDate(p.submitted_at) },
  { key: 'expires', header: 'Expires', cell: (p) => formatDate(p.expires_at) },
]

export function ProposalsPage() {
  const navigate = useNavigate()
  const { params, set, page } = useListParams()
  const [creating, setCreating] = useState(false)
  const platforms = usePlatforms().data ?? []
  const proposals = useProposals({ ...params, page_size: 25 })

  return (
    <>
      <PageHeader title="Proposals" description="Bids you have written, with their full history." actions={<Button onClick={() => setCreating(true)}>New proposal</Button>} />
      <ConversionStrip />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search proposals" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by status" className="w-44" value={params.status__in ?? ''} onChange={(e) => set({ status__in: e.target.value })}>
          <option value="">All statuses</option>
          {PROPOSAL_STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </Select>
        <Select aria-label="Filter by platform" className="w-40" value={params.platform_id ?? ''} onChange={(e) => set({ platform_id: e.target.value })}>
          <option value="">All platforms</option>
          {platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
        </Select>
        <Checkbox label="Show archived" checked={params.include_archived === 'true'} onChange={(e) => set({ include_archived: e.target.checked ? 'true' : undefined })} />
      </div>
      <DataTable
        caption="Proposals"
        columns={columns}
        rows={proposals.data?.items}
        rowKey={(p) => p.id}
        loading={proposals.isPending}
        error={proposals.error}
        onRetry={() => void proposals.refetch()}
        sort={params.sort}
        onSort={(sort) => set({ sort })}
        onRowClick={(p) => void navigate(`/proposals/${p.id}`)}
        empty="Write your first proposal to start tracking your pipeline."
      />
      {proposals.data && <Pagination page={page} totalPages={proposals.data.total_pages} total={proposals.data.total} onPage={(p) => set({ page: String(p) })} />}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New proposal" size="lg">
        <ProposalForm onCancel={() => setCreating(false)} onSaved={(p) => void navigate(`/proposals/${p.id}`)} />
      </Dialog>
    </>
  )
}
