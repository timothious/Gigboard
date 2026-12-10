import { Link } from 'react-router'
import { formatAmount, formatDate, useClientOptions, useSettings, type Payment } from '@/lib'
import { DataTable, type Column } from '../DataTable'
import { ReasonButton } from '../ReasonButton'
import { StatusBadge } from '../StatusBadge'
import { useRecalculatePayment, useReversePayment } from './api'
import { RateButton } from './RateButton'

interface Props {
  rows?: Payment[]
  loading: boolean
  error?: Error | null
  onRetry?: () => void
  sort?: string
  onSort?: (sort: string) => void
  empty: string
  /** Hide the client column where it is already obvious. */
  showClient?: boolean
}

export function PaymentsTable({ rows, loading, error, onRetry, sort, onSort, empty, showClient = true }: Props) {
  const reverse = useReversePayment()
  const recalculate = useRecalculatePayment()
  const base = useSettings()?.base_currency ?? 'USD'
  const clients = new Map(useClientOptions().data?.map((c) => [c.id, c.name]))
  const columns: Column<Payment>[] = [
    { key: 'date', header: 'Received', sortKey: 'received_date', cell: (p) => formatDate(p.received_date) },
    ...(showClient
      ? [{ key: 'client', header: 'Client', cell: (p: Payment) => <Link className="hover:underline" to={`/clients/${p.client_id}`}>{clients.get(p.client_id) ?? '—'}</Link> }]
      : []),
    { key: 'invoice', header: 'For', cell: (p) => (p.invoice_id ? <Link className="hover:underline" to={`/invoices/${p.invoice_id}`}>Invoice</Link> : p.reference ?? '—') },
    { key: 'status', header: 'Status', cell: (p) => <StatusBadge status={p.status} /> },
    { key: 'amount', header: 'Amount', sortKey: 'amount', align: 'right', cell: (p) => formatAmount(p.amount, p.currency) },
    { key: 'fee', header: 'Fee', align: 'right', cell: (p) => formatAmount(p.platform_fee, p.currency) },
    { key: 'net', header: `Net (${base})`, align: 'right', cell: (p) => formatAmount(p.base_amount, base) },
    {
      key: 'actions', header: '', align: 'right',
      cell: (p) =>
        p.status === 'received' && (
          <span className="inline-flex flex-wrap justify-end gap-1">
            {p.currency !== base && (
              <RateButton
                currency={p.currency} base={base} rate={p.fx_rate_to_base}
                onSubmit={(rate, reason) => recalculate.mutateAsync({ id: p.id, fx_rate_to_base: rate, reason })}
              />
            )}
          <ReasonButton
            title="Reverse payment" confirmLabel="Reverse"
            message="The payment stops counting towards revenue and the invoice balance. It stays on record."
            onSubmit={(reason) => reverse.mutateAsync({ id: p.id, reason })}
          >
            Reverse
          </ReasonButton>
          </span>
        ),
    },
  ]
  return <DataTable caption="Payments" columns={columns} rows={rows} rowKey={(p) => p.id} loading={loading} error={error} onRetry={onRetry} sort={sort} onSort={onSort} empty={empty} />
}
