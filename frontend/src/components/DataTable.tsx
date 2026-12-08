import type { ReactNode } from 'react'
import { ArrowDown, ArrowUp } from 'lucide-react'
import { cn } from '@/lib'
import { EmptyState, ErrorState } from './StateViews'
import { Skeleton } from './ui'

export interface Column<T> {
  key: string
  header: string
  cell: (row: T) => ReactNode
  /** API sort key; makes the header clickable. */
  sortKey?: string
  align?: 'right'
}

interface Props<T> {
  caption: string
  columns: Column<T>[]
  rows?: T[]
  rowKey: (row: T) => string
  loading?: boolean
  error?: Error | null
  onRetry?: () => void
  empty: ReactNode
  sort?: string
  onSort?: (sort: string) => void
  onRowClick?: (row: T) => void
}

export function DataTable<T>({
  caption, columns, rows, rowKey, loading, error, onRetry, empty, sort, onSort, onRowClick,
}: Props<T>) {
  if (error) return <ErrorState message={error.message} onRetry={onRetry} />
  if (!loading && !rows?.length) return <EmptyState title="Nothing here yet">{empty}</EmptyState>

  const ariaSort = (c: Column<T>) =>
    c.sortKey && sort?.replace('-', '') === c.sortKey ? (sort.startsWith('-') ? 'descending' : 'ascending') : undefined

  return (
    <div className="overflow-x-auto rounded-lg border border-border bg-card">
      <table className="w-full text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-muted text-left text-muted-foreground">
          <tr>
            {columns.map((c) => (
              <th key={c.key} scope="col" aria-sort={ariaSort(c)} className={cn('px-3 py-2 font-medium', c.align === 'right' && 'text-right')}>
                {c.sortKey && onSort ? (
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 font-medium hover:text-foreground"
                    onClick={() => onSort(sort === c.sortKey ? `-${c.sortKey}` : c.sortKey!)}
                  >
                    {c.header}
                    {ariaSort(c) === 'ascending' && <ArrowUp className="size-3" aria-hidden />}
                    {ariaSort(c) === 'descending' && <ArrowDown className="size-3" aria-hidden />}
                  </button>
                ) : (
                  c.header || <span className="sr-only">Actions</span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody aria-busy={loading}>
          {loading
            ? Array.from({ length: 5 }, (_, i) => (
                <tr key={i} className="border-t border-border">
                  {columns.map((c) => (
                    <td key={c.key} className="px-3 py-3">
                      <Skeleton className="h-4" />
                    </td>
                  ))}
                </tr>
              ))
            : rows!.map((row) => (
                <tr
                  key={rowKey(row)}
                  onClick={onRowClick && (() => onRowClick(row))}
                  className={cn('border-t border-border', onRowClick && 'cursor-pointer hover:bg-muted/60')}
                >
                  {columns.map((c) => (
                    <td key={c.key} className={cn('px-3 py-2 align-top', c.align === 'right' && 'text-right tabular-nums')}>
                      {c.cell(row)}
                    </td>
                  ))}
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  )
}
