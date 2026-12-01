import { useState } from 'react'
import { Button, Dialog } from '@/components'
import { ApiError } from '@/lib'
import { useArchiveClient } from '../api'

/** BR-16: a client with open projects can only be archived after a second confirmation. */
export function ArchiveClientButton({ clientId }: { clientId: string }) {
  const archive = useArchiveClient(clientId)
  const [open, setOpen] = useState(false)
  const [warning, setWarning] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = (force: boolean) =>
    archive.mutateAsync({ archive: true, force }).then(
      () => setOpen(false),
      (e: unknown) => {
        if (e instanceof ApiError && e.code === 'confirmation_required') setWarning(e.message)
        else setError(e instanceof Error ? e.message : 'Could not archive the client.')
      },
    )

  return (
    <>
      <Button variant="secondary" onClick={() => { setWarning(null); setError(null); setOpen(true) }}>Archive</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Archive client">
        <p className="text-sm text-muted-foreground">The client is hidden from default lists. Its projects and proposals are not archived.</p>
        {warning && <p role="alert" className="mt-3 text-sm text-danger">{warning}</p>}
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
          <Button variant={warning ? 'danger' : 'primary'} disabled={archive.isPending} onClick={() => void run(!!warning)}>
            {warning ? 'Archive anyway' : 'Archive'}
          </Button>
        </div>
      </Dialog>
    </>
  )
}
