import { useState } from 'react'
import { DataTable, Pagination, type Column } from '@/components'
import { formatDate, humanize, type AuditEntry } from '@/lib'
import { useAuditLog } from '../api'

const EVENTS: Record<string, string> = {
  totp_enabled: 'Two-step sign-in turned on', totp_disabled: 'Two-step sign-in turned off', backup_code_used: 'Backup code used',
}

const columns: Column<AuditEntry>[] = [
  { key: 'when', header: 'When', cell: (a) => formatDate(a.occurred_at, true) },
  { key: 'event', header: 'Event', cell: (a) => EVENTS[a.event] ?? humanize(a.event) },
  { key: 'from', header: 'From', cell: (a) => a.ip ?? 'System' },
  { key: 'details', header: 'Details', cell: (a) => (a.details ? Object.entries(a.details).map(([k, v]) => `${humanize(k)}: ${String(v)}`).join(', ') : '') },
]

export function AuditLogSection() {
  const [page, setPage] = useState(1)
  const log = useAuditLog(page)
  return (
    <section aria-labelledby="audit-h" className="grid gap-3">
      <h2 id="audit-h" className="font-semibold">Security log</h2>
      <DataTable caption="Security log" columns={columns} rows={log.data?.items} rowKey={(a) => a.id} loading={log.isPending} error={log.error} empty="Nothing logged yet." />
      {log.data && <Pagination page={page} totalPages={log.data.total_pages} total={log.data.total} onPage={setPage} />}
    </section>
  )
}
