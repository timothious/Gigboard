import type { ReactNode } from 'react'
import { Button, Skeleton } from './ui'

export const EmptyState = ({ title, children }: { title: string; children?: ReactNode }) => (
  <div className="rounded-lg border border-dashed border-border px-6 py-10 text-center">
    <p className="font-medium">{title}</p>
    {children && <div className="mt-1 text-sm text-muted-foreground">{children}</div>}
  </div>
)

export const ErrorState = ({ message, onRetry }: { message: string; onRetry?: () => void }) => (
  <div role="alert" className="rounded-lg border border-danger/50 px-6 py-8 text-center">
    <p className="text-danger">{message}</p>
    {onRetry && (
      <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>
        Try again
      </Button>
    )}
  </div>
)

export const PageSkeleton = () => (
  <div aria-busy="true" aria-label="Loading" className="grid gap-3">
    <Skeleton className="h-8 w-1/3" />
    <Skeleton className="h-32" />
    <Skeleton className="h-32" />
  </div>
)
