import { X } from 'lucide-react'
import { cn, dismiss, useToasts } from '@/lib'

export function Toaster() {
  const toasts = useToasts()
  return (
    <div role="status" aria-live="polite" className="fixed right-4 bottom-4 z-50 grid w-80 max-w-[calc(100%-2rem)] gap-2">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={cn(
            'flex items-start justify-between gap-2 rounded-md border bg-card p-3 text-sm shadow-lg',
            t.kind === 'error' ? 'border-danger' : 'border-border',
          )}
        >
          <p>
            <span className="font-medium">{t.kind === 'error' ? 'Error: ' : 'Done: '}</span>
            {t.message}
          </p>
          <button type="button" aria-label="Dismiss" onClick={() => dismiss(t.id)}>
            <X className="size-4" />
          </button>
        </div>
      ))}
    </div>
  )
}
