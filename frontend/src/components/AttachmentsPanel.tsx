import { useRef } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, Trash2 } from 'lucide-react'
import { api, formatDate, type Attachment, type EntityPath } from '@/lib'
import { EmptyState, ErrorState } from './StateViews'
import { Button, Skeleton } from './ui'

const size = (bytes: number) => (bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`)

export function AttachmentsPanel({ entity, id }: { entity: EntityPath; id: string }) {
  const input = useRef<HTMLInputElement>(null)
  const files = useQuery({ queryKey: ['attachments', entity, id], queryFn: () => api.get<Attachment[]>(`/${entity}/${id}/attachments`) })
  const upload = useMutation({
    mutationFn: (file: File) => api.upload(`/${entity}/${id}/attachments`, file),
    onSettled: () => { if (input.current) input.current.value = '' },
    meta: { success: 'File uploaded' },
  })
  const remove = useMutation({ mutationFn: (fileId: string) => api.delete(`/attachments/${fileId}`), meta: { success: 'File removed' } })

  return (
    <div className="grid gap-4">
      <div className="flex items-center gap-3">
        <input
          ref={input}
          type="file"
          className="sr-only"
          id={`upload-${entity}`}
          onChange={(e) => e.target.files?.[0] && upload.mutate(e.target.files[0])}
        />
        <Button disabled={upload.isPending} onClick={() => input.current?.click()}>
          {upload.isPending ? 'Uploading…' : 'Upload file'}
        </Button>
        <span className="text-xs text-muted-foreground">PDF, images, text, CSV, Office files or ZIP, up to 50 MB.</span>
      </div>
      {files.isPending && <Skeleton className="h-20" />}
      {files.isError && <ErrorState message={files.error.message} onRetry={() => void files.refetch()} />}
      {files.data && (files.data.length ? (
        <ul className="grid gap-2">
          {files.data.map((f) => (
            <li key={f.id} className="flex items-center gap-3 rounded-md border border-border bg-card px-3 py-2 text-sm">
              <span className="min-w-0 flex-1 truncate font-medium">{f.original_name}</span>
              <span className="text-muted-foreground">{size(f.size_bytes)} · {formatDate(f.created_at)}</span>
              <a href={`/api/v1/attachments/${f.id}/download`} aria-label={`Download ${f.original_name}`} className="rounded p-1 hover:bg-muted">
                <Download className="size-4" />
              </a>
              <button type="button" aria-label={`Delete ${f.original_name}`} onClick={() => remove.mutate(f.id)} className="rounded p-1 hover:bg-muted">
                <Trash2 className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      ) : <EmptyState title="No files attached" />)}
    </div>
  )
}
