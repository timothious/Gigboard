import { useState } from 'react'
import { Button, InvoicesTable, NewInvoiceDialog, PageHeader, Pagination, Select, SearchInput, useInvoices } from '@/components'
import { humanize, useClientOptions, useListParams } from '@/lib'

const STATUSES = ['draft', 'sent', 'partially_paid', 'paid', 'void']

export function InvoicesPage() {
  const { params, set, page } = useListParams()
  const [creating, setCreating] = useState(false)
  const clients = useClientOptions().data ?? []
  const invoices = useInvoices({ ...params, page_size: 25 })

  return (
    <>
      <PageHeader title="Invoices" description="Draft, issue and track what clients owe you." actions={<Button onClick={() => setCreating(true)}>New invoice</Button>} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <SearchInput label="Search by invoice number" value={params.q ?? ''} onChange={(q) => set({ q })} />
        <Select aria-label="Filter by status" className="w-44" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
        </Select>
        <Select aria-label="Filter by client" className="w-48" value={params.client_id ?? ''} onChange={(e) => set({ client_id: e.target.value })}>
          <option value="">All clients</option>
          {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="Filter by due" className="w-40" value={params.overdue ?? ''} onChange={(e) => set({ overdue: e.target.value })}>
          <option value="">Any due date</option>
          <option value="true">Overdue</option>
        </Select>
      </div>
      <InvoicesTable
        rows={invoices.data?.items} loading={invoices.isPending} error={invoices.error} onRetry={() => void invoices.refetch()}
        sort={params.sort} onSort={(sort) => set({ sort })} empty="Create a draft invoice for a client to get started."
      />
      {invoices.data && <Pagination page={page} totalPages={invoices.data.total_pages} total={invoices.data.total} onPage={(p) => set({ page: String(p) })} />}
      <NewInvoiceDialog open={creating} onClose={() => setCreating(false)} />
    </>
  )
}
