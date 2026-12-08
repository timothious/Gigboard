import { useRef, useState } from 'react'
import { Badge, Button, Card, Checkbox, DataTable, Dialog, Field, Input, StatusBadge, type Column } from '@/components'
import { formatDate, humanize, toast, useSettings, type Backup } from '@/lib'
import { useBackups, useCreateBackup, useRestoreBackup, useUpdateSettings, useUploadBackup, useVerifyBackup, useWipe } from '../api'

const ENTITIES = ['clients', 'leads', 'proposals', 'projects', 'tasks', 'time_entries', 'invoices', 'payments', 'expenses']
const size = (bytes?: number | null) => (bytes == null ? '—' : bytes < 1024 ** 2 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 ** 2).toFixed(1)} MB`)
const link = 'inline-flex h-9 items-center rounded-md border border-border px-3 text-sm font-medium hover:bg-muted'

/** Restore asks twice: first what it does, then the typed phrase (FR-145). */
function RestoreDialog({ backup, onClose }: { backup: Backup; onClose: () => void }) {
  const [phrase, setPhrase] = useState('')
  const restore = useRestoreBackup()
  const run = () =>
    restore.mutate(backup.id, {
      onSuccess: (r) => {
        toast.success(`Restored. The state before the restore was saved as ${r.snapshot}.${r.missing_attachments ? ` ${r.missing_attachments} files are missing.` : ''}`)
        setTimeout(() => window.location.assign('/'), 1500) // the restored data may hold other sessions
      },
    })
  return (
    <Dialog open onClose={onClose} title="Restore this backup?">
      <div className="grid gap-3 text-sm">
        <p>Everything in Gigboard is replaced by the backup from <strong>{formatDate(backup.created_at, true)}</strong>. Changes made after it are lost.</p>
        <p className="text-muted-foreground">A backup of the current state is taken first, so you can undo this. You may need to sign in again afterwards.</p>
        <Field label="Type RESTORE to confirm"><Input autoFocus value={phrase} onChange={(e) => setPhrase(e.target.value)} /></Field>
        {restore.error && <p role="alert" className="text-danger">{restore.error.message}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="danger" disabled={phrase !== 'RESTORE' || restore.isPending} onClick={run}>{restore.isPending ? 'Restoring…' : 'Restore'}</Button>
        </div>
      </div>
    </Dialog>
  )
}

function WipeDialog({ onClose }: { onClose: () => void }) {
  const [phrase, setPhrase] = useState('')
  const [password, setPassword] = useState('')
  const wipe = useWipe()
  return (
    <Dialog open onClose={onClose} title="Delete all business data?">
      <div className="grid gap-3 text-sm">
        <p>All clients, leads, proposals, projects, tasks, time, invoices, payments, expenses, files and imported emails are deleted. Your account, settings and reference lists stay.</p>
        <p className="text-muted-foreground">A backup is taken first. You can restore it from this page.</p>
        <Field label="Your password"><Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
        <Field label="Type DELETE ALL DATA to confirm"><Input value={phrase} onChange={(e) => setPhrase(e.target.value)} /></Field>
        {wipe.error && <p role="alert" className="text-danger">{wipe.error.message}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="danger" disabled={phrase !== 'DELETE ALL DATA' || !password || wipe.isPending} onClick={() => wipe.mutate(password, { onSuccess: onClose })}>Delete everything</Button>
        </div>
      </div>
    </Dialog>
  )
}

export function DataTab() {
  const settings = useSettings()
  const backups = useBackups()
  const create = useCreateBackup()
  const verify = useVerifyBackup()
  const upload = useUploadBackup()
  const save = useUpdateSettings()
  const file = useRef<HTMLInputElement>(null)
  const [restoring, setRestoring] = useState<Backup | null>(null)
  const [wiping, setWiping] = useState(false)
  const encrypt = settings?.backup_encrypt ?? false

  const columns: Column<Backup>[] = [
    { key: 'when', header: 'Taken', cell: (b) => (b.created_at ? formatDate(b.created_at, true) : b.id) },
    { key: 'trigger', header: 'Why', cell: (b) => (b.trigger ? humanize(b.trigger) : '—') },
    {
      key: 'state', header: 'State',
      cell: (b) => b.status !== 'ready' ? <StatusBadge status={b.status} /> : !b.verification ? <Badge>Not verified</Badge>
        : b.verification.ok ? <Badge tone="green">Verified</Badge> : <Badge tone="red">Failed check</Badge>,
    },
    { key: 'enc', header: 'Encrypted', cell: (b) => (b.encrypted ? 'Yes' : 'No') },
    { key: 'size', header: 'Size', align: 'right', cell: (b) => size(b.size_bytes) },
    {
      key: 'actions', header: '', align: 'right',
      cell: (b) => b.status === 'ready' && (
        <span className="inline-flex flex-wrap justify-end gap-2">
          <Button variant="ghost" disabled={verify.isPending} onClick={() => verify.mutate(b.id, { onSuccess: (r) => (r.verification?.ok ? toast.success('Backup verified') : toast.error(r.verification?.problems.join('; ') ?? 'Check failed')) })}>Verify</Button>
          <a className={link} href={`/api/v1/backups/${b.id}/download`}>Download</a>
          <Button variant="secondary" onClick={() => setRestoring(b)}>Restore</Button>
        </span>
      ),
    },
  ]

  return (
    <div className="grid gap-6">
      <Card className="grid gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-semibold">Backups</h2>
          <div className="ml-auto flex flex-wrap gap-2">
            <input ref={file} type="file" accept=".zip" className="sr-only" aria-label="Backup file to add" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f, { onSettled: () => { if (file.current) file.current.value = '' } }) }} />
            <Button variant="secondary" disabled={upload.isPending} onClick={() => file.current?.click()}>Add a backup file</Button>
            <Button disabled={create.isPending} onClick={() => create.mutate(encrypt)}>Back up now</Button>
          </div>
        </div>
        <p className="text-sm text-muted-foreground">A backup is taken automatically every day. The last 14 days are kept, then one a week for 8 weeks. Each holds the database and every attached file.</p>
        <Checkbox
          label="Encrypt backups (they can only be restored with this installation's SECRET_KEY: keep a copy of it)"
          checked={encrypt} disabled={save.isPending} onChange={(e) => save.mutate({ backup_encrypt: e.target.checked })}
        />
        <DataTable caption="Backups" columns={columns} rows={backups.data} rowKey={(b) => b.id} loading={backups.isPending} error={backups.error} onRetry={() => void backups.refetch()} empty="No backups yet." />
      </Card>
      <Card className="grid gap-3">
        <h2 className="font-semibold">Export</h2>
        <p className="text-sm text-muted-foreground">Your data in open formats: one ZIP with every record as JSON plus all files, or a CSV per list. Passwords and access tokens are never included.</p>
        <div className="flex flex-wrap gap-2">
          <a className={link} href="/api/v1/export/full">Download everything (ZIP)</a>
          {ENTITIES.map((e) => <a key={e} className={link} href={`/api/v1/export/${e}.csv`}>{humanize(e)} CSV</a>)}
        </div>
      </Card>
      <Card className="grid gap-3 border-danger/50">
        <h2 className="font-semibold text-danger">Danger zone</h2>
        <p className="text-sm text-muted-foreground">Start over with an empty workspace. Needs your password.</p>
        <div><Button variant="danger" onClick={() => setWiping(true)}>Delete all business data</Button></div>
      </Card>
      {restoring && <RestoreDialog backup={restoring} onClose={() => setRestoring(null)} />}
      {wiping && <WipeDialog onClose={() => setWiping(false)} />}
    </div>
  )
}
