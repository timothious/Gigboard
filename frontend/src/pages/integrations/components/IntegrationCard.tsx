import { useState } from 'react'
import { Badge, Button, Card, Checkbox, ConfirmButton, Dialog, StatCard, StatusBadge } from '@/components'
import { formatDate, toast, type Integration } from '@/lib'
import { useConnect, useDisconnect, useSyncNow, useTestIntegration, useUpdateIntegration } from '../api'
import { GmailSettings } from './GmailSettings'
import { SyncLogTable } from './SyncLogTable'

export function IntegrationCard({ integration: i }: { integration: Integration }) {
  const connect = useConnect(i.id)
  const disconnect = useDisconnect(i.id)
  const test = useTestIntegration(i.id)
  const sync = useSyncNow(i.id)
  const update = useUpdateIntegration(i.id)
  const [setup, setSetup] = useState(false)
  const [dropData, setDropData] = useState(false)
  const paused = !!i.paused_until && new Date(i.paused_until) > new Date()
  const canConnect = !!i.config.client_id && i.has_client_secret

  return (
    <Card className="grid gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold">{i.name}</h2>
        <StatusBadge status={paused ? 'paused' : i.status} />
        {i.queue_size > 0 && <Badge tone="amber">{i.queue_size} to review</Badge>}
        <div className="ml-auto flex flex-wrap gap-2">
          {i.connected ? (
            <>
              <Button variant="secondary" disabled={test.isPending} onClick={() => test.mutate(undefined, { onSuccess: (r) => (r.ok ? toast.success(r.detail) : toast.error(r.detail)) })}>Test</Button>
              <Button disabled={sync.isPending || i.status === 'running' || paused} onClick={() => sync.mutate()}>Sync now</Button>
              <ConfirmButton
                title={`Disconnect ${i.name}`} confirmLabel="Disconnect" danger
                message="Access is revoked and the saved tokens are deleted. Nothing already accepted is removed."
                onConfirm={() => disconnect.mutateAsync(dropData)}
              >
                Disconnect
              </ConfirmButton>
            </>
          ) : (
            <Button disabled={!canConnect || connect.isPending} onClick={() => connect.mutate()}>Connect to Google</Button>
          )}
          <Button variant="secondary" onClick={() => setSetup(true)}>Settings</Button>
        </div>
      </div>
      {!i.connected && !canConnect && <p className="text-sm text-muted-foreground">Open Settings and enter the OAuth client from your own Google Cloud project, then connect.</p>}
      {i.status === 'needs_reauth' && <p role="alert" className="text-sm text-danger">{i.last_error ?? 'Access was revoked.'} Connect again to continue.</p>}
      {i.status === 'failed' && i.last_error && <p role="alert" className="text-sm text-danger">{i.last_error}{paused && ` Paused until ${formatDate(i.paused_until, true)}.`}</p>}
      {i.connected && (
        <>
          <div className="grid gap-3 sm:grid-cols-4">
            <StatCard label="Automatic checks" value={<span className="text-base"><Checkbox label={`Every ${i.sync_interval_minutes} min`} checked={i.is_enabled} disabled={update.isPending} onChange={(e) => update.mutate({ is_enabled: e.target.checked })} /></span>} />
            <StatCard label="Last sync" value={<span className="text-base">{formatDate(i.last_sync_at, true)}</span>} />
            <StatCard label="Last success" value={<span className="text-base">{formatDate(i.last_success_at, true)}</span>} />
            <StatCard label="Waiting for review" value={i.queue_size} />
          </div>
          <SyncLogTable integrationId={i.id} />
        </>
      )}
      <Dialog open={setup} onClose={() => setSetup(false)} title={`${i.name} settings`} size="lg">
        <div className="grid gap-4">
          <div className="rounded-md bg-muted p-3 text-sm">
            <p className="font-medium">One-time setup in Google Cloud</p>
            <ol className="mt-1 list-decimal pl-5 text-muted-foreground">
              <li>Create an OAuth client of type &quot;Web application&quot; and enable the Gmail API.</li>
              <li>Add this authorised redirect URI: <code className="break-all rounded bg-card px-1">{i.redirect_uri}</code></li>
              <li>Publish the app as &quot;In production&quot; for personal use, or re-connect every 7 days (Google expires test-mode tokens).</li>
            </ol>
            <p className="mt-1 text-muted-foreground">Gigboard only asks for read-only access to Gmail. It never sends, deletes or changes mail.</p>
          </div>
          <GmailSettings integration={i} />
          {i.connected && <Checkbox label="When disconnecting, also delete the imported emails and review items" checked={dropData} onChange={(e) => setDropData(e.target.checked)} />}
        </div>
      </Dialog>
    </Card>
  )
}
