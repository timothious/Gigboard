import type { ReactNode } from 'react'
import { Card, ErrorState, FormulaNote, Skeleton } from '@/components'

interface Props {
  title: string
  formula?: string
  loading: boolean
  error?: Error | null
  actions?: ReactNode
  children: ReactNode
}

/** One analytics figure: a title, its content and the formula behind it (FR-109a). */
export const Panel = ({ title, formula, loading, error, actions, children }: Props) => (
  <Card className="grid content-start gap-3">
    <div className="flex items-center justify-between gap-2">
      <h2 className="font-semibold">{title}</h2>
      {actions}
    </div>
    {error ? <ErrorState message={error.message} /> : loading ? <Skeleton className="h-32" /> : children}
    {formula && <FormulaNote formula={formula} />}
  </Card>
)
