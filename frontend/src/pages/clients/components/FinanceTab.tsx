import { useState } from 'react'
import { Button, InvoicesTable, NewInvoiceDialog, PaymentDialog, PaymentsTable, StatCard, useInvoices, usePayments } from '@/components'
import { formatAmount, useSettings, type ClientDetail } from '@/lib'

export function FinanceTab({ client }: { client: ClientDetail }) {
  const base = useSettings()?.base_currency ?? 'USD'
  const [creating, setCreating] = useState(false)
  const [paying, setPaying] = useState(false)
  const invoices = useInvoices({ client_id: client.id, page_size: 100 })
  const payments = usePayments({ client_id: client.id, page_size: 100 })
  return (
    <div className="grid gap-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard label="Revenue received" value={formatAmount(client.total_revenue, base)} note="Net of platform fees" />
        <StatCard label="Outstanding" value={formatAmount(client.outstanding, base)} note="Unpaid, issued invoices" />
        <StatCard label="Projects" value={client.project_count} />
      </div>
      <section aria-label="Invoices" className="grid gap-2">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Invoices</h2><Button onClick={() => setCreating(true)}>New invoice</Button></div>
        <InvoicesTable rows={invoices.data?.items} loading={invoices.isPending} error={invoices.error} showClient={false} empty="No invoices for this client yet." />
      </section>
      <section aria-label="Payments" className="grid gap-2">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Payments</h2><Button variant="secondary" onClick={() => setPaying(true)}>Record payment</Button></div>
        <PaymentsTable rows={payments.data?.items} loading={payments.isPending} error={payments.error} showClient={false} empty="No payments from this client yet." />
      </section>
      <NewInvoiceDialog open={creating} onClose={() => setCreating(false)} clientId={client.id} />
      <PaymentDialog open={paying} onClose={() => setPaying(false)} />
    </div>
  )
}
