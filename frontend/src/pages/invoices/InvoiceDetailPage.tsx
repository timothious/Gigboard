import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import {
  ActivityTimeline, AttachmentsPanel, Button, Card, ConfirmButton, ErrorState, Field, PageHeader, PageSkeleton,
  PaymentDialog, PaymentsTable, ReasonButton, StatusBadge, TabPanel, Tabs, Textarea, useDeleteInvoice, useInvoice,
  usePayments, useUpdateInvoice, useVoidInvoice,
} from '@/components'
import { formatAmount, formatDate, type Invoice } from '@/lib'
import { InvoiceForm, InvoiceTotals, IssueDialog } from './components'

const PDF_BASE = '/api/v1/invoices'

function IssuedView({ invoice }: { invoice: Invoice }) {
  const update = useUpdateInvoice(invoice.id)
  const { register, handleSubmit, formState: { isDirty } } = useForm({ defaultValues: { notes: invoice.notes ?? '' } })
  return (
    <div className="grid gap-4">
      <Card className="grid gap-3">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">Invoice lines</caption>
            <thead className="text-left text-muted-foreground"><tr><th className="py-1 font-medium">Description</th><th className="py-1 text-right font-medium">Qty</th><th className="py-1 text-right font-medium">Unit price</th><th className="py-1 text-right font-medium">Amount</th></tr></thead>
            <tbody>
              {invoice.items.map((i) => (
                <tr key={i.position} className="border-t border-border">
                  <td className="py-2">{i.description}{i.milestone_title && <span className="block text-xs text-muted-foreground">Milestone: {i.milestone_title}</span>}</td>
                  <td className="py-2 text-right tabular-nums">{Number(i.quantity)}</td>
                  <td className="py-2 text-right tabular-nums">{formatAmount(i.unit_price, invoice.currency)}</td>
                  <td className="py-2 text-right tabular-nums">{formatAmount(i.amount, invoice.currency)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <InvoiceTotals invoice={invoice} />
        {invoice.overpaid && <p role="status" className="text-sm text-amber-700 dark:text-amber-300">Payments exceed the invoice total.</p>}
        {invoice.status === 'void' && <p className="text-sm text-muted-foreground">Voided {formatDate(invoice.voided_at)}: {invoice.void_reason}</p>}
      </Card>
      <form onSubmit={handleSubmit((v) => update.mutateAsync({ notes: v.notes || null }).catch(() => undefined))} className="grid gap-2">
        <Field label="Notes" hint="Notes are the only thing you can still edit on an issued invoice. They do not change the PDF."><Textarea {...register('notes')} /></Field>
        <div className="flex justify-end"><Button type="submit" disabled={!isDirty}>Save notes</Button></div>
      </form>
    </div>
  )
}

export function InvoiceDetailPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'details'
  const [issuing, setIssuing] = useState(false)
  const [paying, setPaying] = useState(false)
  const invoice = useInvoice(id)
  const payments = usePayments({ invoice_id: id, page_size: 100 })
  const remove = useDeleteInvoice(id)
  const voidInvoice = useVoidInvoice(id)

  if (invoice.isPending) return <PageSkeleton />
  if (invoice.isError) return <ErrorState message={invoice.error.message} onRetry={() => void invoice.refetch()} />
  const i = invoice.data
  const draft = i.status === 'draft'
  const pdf = (
    <a className="inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted" href={`${PDF_BASE}/${id}/pdf`} target="_blank" rel="noreferrer">
      {draft ? 'Download draft PDF' : 'Download PDF'}
    </a>
  )
  const tabs = [{ id: 'details', label: 'Details' }, ...(draft ? [] : [{ id: 'payments', label: 'Payments' }, { id: 'files', label: 'Files' }]), { id: 'history', label: 'History' }]

  return (
    <>
      <PageHeader
        title={i.number ? `Invoice ${i.number}` : 'Draft invoice'}
        description={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={i.overdue ? 'overdue' : i.status} />
            <Link className="text-primary hover:underline" to={`/clients/${i.client_id}`}>{i.client_name}</Link>
            {i.project_id && <Link className="text-primary hover:underline" to={`/projects/${i.project_id}`}>Project</Link>}
            {i.due_date && <span>Due {formatDate(i.due_date)}</span>}
            <span>{formatAmount(i.total, i.currency)}</span>
          </span>
        }
        actions={
          <>
            {pdf}
            {draft ? (
              <>
                <ConfirmButton danger title="Delete draft" message="This draft is removed. Drafts have no invoice number, so nothing is lost from your sequence." confirmLabel="Delete" onConfirm={async () => { await remove.mutateAsync(); void navigate('/invoices') }}>
                  Delete
                </ConfirmButton>
                <Button onClick={() => setIssuing(true)}>Issue</Button>
              </>
            ) : (
              i.status !== 'void' && (
                <>
                  <Button onClick={() => setPaying(true)}>Record payment</Button>
                  <ReasonButton title="Void invoice" confirmLabel="Void invoice" message="A voided invoice keeps its number and PDF but no longer counts as owed. Reverse any payments first." onSubmit={(reason) => voidInvoice.mutateAsync(reason)}>
                    Void
                  </ReasonButton>
                </>
              )
            )}
          </>
        }
      />
      <Tabs tabs={tabs} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="details" value={tab}>
        {draft ? (
          <div className="grid gap-4 lg:grid-cols-[1fr_16rem]">
            <InvoiceForm key={i.version} invoice={i} />
            <Card className="h-fit"><h2 className="mb-2 font-semibold">Saved totals</h2><InvoiceTotals invoice={i} /></Card>
          </div>
        ) : (
          <IssuedView key={i.version} invoice={i} />
        )}
      </TabPanel>
      <TabPanel id="payments" value={tab}>
        <PaymentsTable rows={payments.data?.items} loading={payments.isPending} error={payments.error} showClient={false} empty="No payments recorded for this invoice yet." />
      </TabPanel>
      <TabPanel id="files" value={tab}><AttachmentsPanel entity="invoices" id={id} /></TabPanel>
      <TabPanel id="history" value={tab}><ActivityTimeline path={`/invoices/${id}/activities`} /></TabPanel>
      {draft && <IssueDialog invoice={i} open={issuing} onClose={() => setIssuing(false)} />}
      {!draft && <PaymentDialog open={paying} onClose={() => setPaying(false)} invoice={i} />}
    </>
  )
}
