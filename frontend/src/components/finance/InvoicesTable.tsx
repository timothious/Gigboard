import { Link, useNavigate } from 'react-router'
import { formatAmount, formatDate, type Invoice } from '@/lib'
import { DataTable, type Column } from '../DataTable'
import { StatusBadge } from '../StatusBadge'

interface Props {
  rows?: Invoice[]
  loading: boolean
  error?: Error | null
  onRetry?: () => void
  sort?: string
  onSort?: (sort: string) => void
  empty: string
  showClient?: boolean
}

export function InvoicesTable({ rows, loading, error, onRetry, sort, onSort, empty, showClient = true }: Props) {
  const navigate = useNavigate()
  const columns: Column<Invoice>[] = [
    {
      key: 'number', header: 'Invoice', sortKey: 'number',
      cell: (i) => <Link to={`/invoices/${i.id}`} className="font-medium hover:underline">{i.number ?? 'Draft'}</Link>,
    },
    ...(showClient ? [{ key: 'client', header: 'Client', cell: (i: Invoice) => i.client_name }] : []),
    {
      key: 'status', header: 'Status', sortKey: 'status',
      cell: (i) => <StatusBadge status={i.overdue ? 'overdue' : i.status} />,
    },
    { key: 'issued', header: 'Issued', sortKey: 'issue_date', cell: (i) => formatDate(i.issue_date) },
    { key: 'due', header: 'Due', sortKey: 'due_date', cell: (i) => formatDate(i.due_date) },
    { key: 'total', header: 'Total', sortKey: 'total', align: 'right', cell: (i) => formatAmount(i.total, i.currency) },
    { key: 'balance', header: 'Balance', align: 'right', cell: (i) => (i.status === 'draft' ? '—' : formatAmount(i.balance, i.currency)) },
  ]
  return (
    <DataTable
      caption="Invoices" columns={columns} rows={rows} rowKey={(i) => i.id} loading={loading} error={error}
      onRetry={onRetry} sort={sort} onSort={onSort} empty={empty} onRowClick={(i) => void navigate(`/invoices/${i.id}`)}
    />
  )
}
