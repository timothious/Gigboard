import { humanize } from '@/lib'
import { Badge, type Tone } from './ui'

const TONES: Record<string, Tone> = {
  contacted: 'blue',
  qualified: 'purple',
  proposal_sent: 'blue',
  negotiating: 'amber',
  won: 'green',
  lost: 'red',
  submitted: 'blue',
  viewed: 'blue',
  interviewing: 'purple',
  accepted: 'green',
  rejected: 'red',
  expired: 'amber',
  active: 'green',
  sent: 'blue',
  partially_paid: 'amber',
  paid: 'green',
  overdue: 'red',
  void: 'neutral',
  received: 'green',
  idle: 'green',
  running: 'blue',
  failed: 'red',
  needs_reauth: 'amber',
  pending: 'amber',
  paused: 'amber',
  reversed: 'red',
}

/** Status is always spelled out, never colour alone (NFR-A11Y-01). */
export const StatusBadge = ({ status }: { status: string }) => (
  <Badge tone={TONES[status] ?? 'neutral'}>{humanize(status)}</Badge>
)
