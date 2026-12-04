import { useState } from 'react'
import {
  Button, Card, ErrorState, FormulaNote, InvoicesTable, NewInvoiceDialog, PaymentDialog, PaymentsTable, Skeleton, StatCard,
  useInvoices, usePayments, useProjectFinancials,
} from '@/components'
import { formatAmount, formatMoney, type Project } from '@/lib'

export function FinancialsTab({ project }: { project: Project }) {
  const [creating, setCreating] = useState(false)
  const [paying, setPaying] = useState(false)
  const fin = useProjectFinancials(project.id)
  const invoices = useInvoices({ project_id: project.id, page_size: 100 })
  const payments = usePayments({ project_id: project.id, page_size: 100 })
  const f = fin.data
  const money = (amount: string) => formatAmount(amount, f?.currency ?? 'USD')

  return (
    <div className="grid gap-6">
      {fin.isError && <ErrorState message={fin.error.message} onRetry={() => void fin.refetch()} />}
      {fin.isPending && <Skeleton className="h-32" />}
      {f && (
        <Card className="grid gap-3">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="Budget" value={f.budget ? formatMoney(f.budget) : '—'} />
            <StatCard label="Invoiced" value={money(f.invoiced)} />
            <StatCard label="Received (net)" value={money(f.paid)} note={`Fees ${money(f.fees)}`} />
            <StatCard label="Outstanding" value={money(f.outstanding)} />
            <StatCard label="Expenses" value={money(f.expenses)} />
            <StatCard label="Profit" value={money(f.profit)} note={f.margin_percent === null ? undefined : `${f.margin_percent}% margin`} />
            <StatCard label="Hours tracked" value={`${f.hours} h`} />
            <StatCard label="Revenue per hour" value={f.revenue_per_hour ? money(f.revenue_per_hour) : '—'} />
          </div>
          <p className="text-xs text-muted-foreground">Amounts are in your base currency, converted with the rate stored on each payment, expense and invoice.</p>
          <FormulaNote formula={f.formula} />
        </Card>
      )}
      <section aria-label="Invoices" className="grid gap-2">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Invoices</h2><Button onClick={() => setCreating(true)}>New invoice</Button></div>
        <InvoicesTable rows={invoices.data?.items} loading={invoices.isPending} error={invoices.error} showClient={false} empty="No invoices for this project yet." />
      </section>
      <section aria-label="Payments" className="grid gap-2">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Payments</h2><Button variant="secondary" onClick={() => setPaying(true)}>Record payment</Button></div>
        <PaymentsTable rows={payments.data?.items} loading={payments.isPending} error={payments.error} showClient={false} empty="No payments for this project yet." />
      </section>
      <NewInvoiceDialog open={creating} onClose={() => setCreating(false)} clientId={project.client_id} projectId={project.id} />
      <PaymentDialog open={paying} onClose={() => setPaying(false)} projectId={project.id} />
    </div>
  )
}
