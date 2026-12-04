import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { Button, Checkbox, DataTable, Dialog, PageHeader, Pagination, SearchInput, Select, StatusBadge, type Column } from '@/components'
import { formatAmount, formatDate, useListParams, useSettings, type ClientRow } from '@/lib'
import { useClients } from './api'
import { ClientForm } from './components'

const columns = (base: string): Column<ClientRow>[] => [
  {
    key: 'name', header: 'Name', sortKey: 'name',
    cell: (c) => (
      <Link to={`/clients/${c.id}`} className="font-medium hover:underline">
        {c.name}
        {c.archived_at && <span className="ml-2 text-xs font-normal text-muted-foreground">(archived)</span>}
      </Link>
    ),
  },
  { key: 'company', header: 'Company', sortKey: 'company', cell: (c) => c.company ?? '—' },
  { key: 'country', header: 'Country', cell: (c) => c.country ?? '—' },
  { key: 'status', header: 'Status', cell: (c) => <StatusBadge status={c.status} /> },
  { key: 'projects', header: 'Projects', align: 'right', cell: (c) => c.project_count },
  { key: 'revenue', header: 'Revenue', align: 'right', cell: (c) => formatAmount(c.total_revenue, base) },
  { key: 'outstanding', header: 'Outstanding', align: 'right', cell: (c) => formatAmount(c.outstanding, base) },
  { key: 'created', header: 'Added', sortKey: 'created_at', cell: (c) => formatDate(c.created_at) },
]

export function ClientsPage() {
  const navigate = useNavigate()
  const { params, set, page } = useListParams()
  const [creating, setCreating] = useState(false)
  const base = useSettings()?.base_currency ?? 'USD'
  const clients = useClients({ ...params, page_size: 25 })

  return (
    <>
      <PageHeader title="Clients" description="The people and companies you work for." actions={<Button onClick={() => setCreating(true)}>New client</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search clients" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by status" className="w-40" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </Select>
        <Checkbox label="Show archived" checked={params.include_archived === 'true'} onChange={(e) => set({ include_archived: e.target.checked ? 'true' : undefined })} />
      </div>
      <DataTable
        caption="Clients"
        columns={columns(base)}
        rows={clients.data?.items}
        rowKey={(c) => c.id}
        loading={clients.isPending}
        error={clients.error}
        onRetry={() => void clients.refetch()}
        sort={params.sort}
        onSort={(sort) => set({ sort })}
        onRowClick={(c) => void navigate(`/clients/${c.id}`)}
        empty="Add a client, or convert a lead into one."
      />
      {clients.data && <Pagination page={page} totalPages={clients.data.total_pages} total={clients.data.total} onPage={(p) => set({ page: String(p) })} />}
      <Dialog open={creating} onClose={() => setCreating(false)} title="New client" size="lg">
        <ClientForm onCancel={() => setCreating(false)} onSaved={(c) => void navigate(`/clients/${c.id}`)} />
      </Dialog>
    </>
  )
}
