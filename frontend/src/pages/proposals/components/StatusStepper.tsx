import { Badge, StatusBadge } from '@/components'
import { cn, humanize, type ProposalDetail } from '@/lib'
import { STEPS } from '../transitions'

export function StatusStepper({ proposal }: { proposal: ProposalDetail }) {
  const current = STEPS.indexOf(proposal.status)
  return (
    <div className="mb-4 flex flex-wrap items-center gap-4">
      <ol aria-label="Status progress" className="flex flex-wrap items-center gap-1 text-xs">
        {STEPS.map((s, i) => (
          <li
            key={s}
            aria-current={s === proposal.status ? 'step' : undefined}
            className={cn(
              'rounded-full border px-2.5 py-1',
              s === proposal.status ? 'border-primary bg-primary font-semibold text-primary-foreground' : i < current ? 'border-primary text-primary' : 'border-border text-muted-foreground',
            )}
          >
            {humanize(s)}
          </li>
        ))}
      </ol>
      {current === -1 && <StatusBadge status={proposal.status} />}
      <Badge>via {proposal.status_source}</Badge>
    </div>
  )
}
