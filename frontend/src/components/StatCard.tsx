import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Card } from './ui'

interface Props {
  label: string
  value: ReactNode
  note?: ReactNode
  /** Makes the tile a link to the matching list (FR-002). */
  to?: string
}

export const StatCard = ({ label, value, note, to }: Props) => (
  <Card className={to ? 'transition-colors hover:bg-muted/60' : undefined}>
    <p className="text-xs text-muted-foreground">{to ? <Link to={to} className="after:absolute after:inset-0">{label}</Link> : label}</p>
    <p className="text-2xl font-semibold tabular-nums">{value}</p>
    {note && <p className="text-xs text-muted-foreground">{note}</p>}
  </Card>
)
