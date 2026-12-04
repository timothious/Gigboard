import { useState } from 'react'
import { Button, Field, Input, PageHeader, PaymentDialog, PaymentsTable, Pagination, Select, usePayments } from '@/components'
import { useClientOptions, useListParams } from '@/lib'

export function PaymentsPage() {
  const { params, set, page } = useListParams()
  const [recording, setRecording] = useState(false)
  const clients = useClientOptions().data ?? []
  const payments = usePayments({ ...params, page_size: 25 })

  return (
    <>
      <PageHeader title="Payments" description="Money received, with platform fees and the exchange rate used." actions={<Button onClick={() => setRecording(true)}>Record payment</Button>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select aria-label="Filter by client" className="w-48" value={params.client_id ?? ''} onChange={(e) => set({ client_id: e.target.value })}>
          <option value="">All clients</option>
          {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
        <Select aria-label="Filter by status" className="w-40" value={params.status ?? ''} onChange={(e) => set({ status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="received">Received</option>
          <option value="reversed">Reversed</option>
        </Select>
        <Field label="From"><Input type="date" value={params.date_from ?? ''} onChange={(e) => set({ date_from: e.target.value })} /></Field>
        <Field label="To"><Input type="date" value={params.date_to ?? ''} onChange={(e) => set({ date_to: e.target.value })} /></Field>
      </div>
      <PaymentsTable
        rows={payments.data?.items} loading={payments.isPending} error={payments.error} onRetry={() => void payments.refetch()}
        sort={params.sort} onSort={(sort) => set({ sort })} empty="Record a payment when money arrives."
      />
      {payments.data && <Pagination page={page} totalPages={payments.data.total_pages} total={payments.data.total} onPage={(p) => set({ page: String(p) })} />}
      <PaymentDialog open={recording} onClose={() => setRecording(false)} />
    </>
  )
}
