import { Button } from './ui'

interface Props {
  page: number
  totalPages: number
  total: number
  onPage: (page: number) => void
}

export const Pagination = ({ page, totalPages, total, onPage }: Props) => (
  <nav aria-label="Pagination" className="mt-3 flex items-center justify-between text-sm text-muted-foreground">
    <span>
      {total} {total === 1 ? 'result' : 'results'}
    </span>
    <div className="flex items-center gap-2">
      <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        Previous
      </Button>
      <span aria-live="polite">
        Page {page} of {Math.max(totalPages, 1)}
      </span>
      <Button variant="secondary" size="sm" disabled={page >= totalPages} onClick={() => onPage(page + 1)}>
        Next
      </Button>
    </div>
  </nav>
)
