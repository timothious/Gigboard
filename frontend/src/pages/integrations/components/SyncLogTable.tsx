import { DataTable, StatusBadge, type Column } from '@/components'
import { formatDate, type SyncLog } from '@/lib'
import { useSyncLogs } from '../api'

const columns: Column<SyncLog>[] = [
  { key: 'started', header: 'Started', cell: (l) => formatDate(l.started_at, true) },
  { key: 'trigger', header: 'Trigger', cell: (l) => l.trigger },
  { key: 'status', header: 'Result', cell: (l) => <StatusBadge status={l.status === 'success' ? 'active' : l.status} /> },
  { key: 'fetched', header: 'Fetched', align: 'right', cell: (l) => l.items_fetched },
  { key: 'created', header: 'New', align: 'right', cell: (l) => l.items_created },
  { key: 'skipped', header: 'Seen before', align: 'right', cell: (l) => l.items_skipped },
  { key: 'failed', header: 'Failed', align: 'right', cell: (l) => l.items_failed },
  { key: 'error', header: 'Message', cell: (l) => l.error_message ?? '' },
]

export function SyncLogTable({ integrationId }: { integrationId: string }) {
  const logs = useSyncLogs(integrationId)
  return (
    <DataTable
      caption="Recent syncs" columns={columns} rows={logs.data?.items} rowKey={(l) => l.id} loading={logs.isPending}
      error={logs.error} onRetry={() => void logs.refetch()} empty="No syncs yet."
    />
  )
}
