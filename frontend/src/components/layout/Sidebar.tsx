import { useQuery } from '@tanstack/react-query'
import { NavLink } from 'react-router'
import {
  Activity, BarChart3, CalendarDays, Clock, FileText, FolderKanban, Inbox, LayoutDashboard, ListTodo, Plug, Receipt, ReceiptText,
  Settings, Table2, Target, TrendingUp, Upload, Users, Wallet, type LucideIcon,
} from 'lucide-react'
import { api, cn, type Paged, type ReviewItem } from '@/lib'

const GROUPS: { label: string; items: { to: string; label: string; icon: LucideIcon; end?: boolean; badge?: boolean }[] }[] = [
  {
    label: 'Workspace',
    items: [
      { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
      { to: '/my-tasks', label: 'My Tasks', icon: ListTodo },
      { to: '/calendar', label: 'Calendar', icon: CalendarDays },
      { to: '/time', label: 'Time reports', icon: Clock },
      { to: '/activity', label: 'Activity', icon: Activity },
    ],
  },
  {
    label: 'Business',
    items: [
      { to: '/leads', label: 'Leads', icon: Target },
      { to: '/clients', label: 'Clients', icon: Users },
      { to: '/proposals', label: 'Proposals', icon: FileText },
      { to: '/projects', label: 'Projects', icon: FolderKanban },
    ],
  },
  {
    label: 'Financials',
    items: [
      { to: '/invoices', label: 'Invoices', icon: ReceiptText },
      { to: '/payments', label: 'Payments', icon: Wallet },
      { to: '/expenses', label: 'Expenses', icon: Receipt },
      { to: '/revenue', label: 'Revenue', icon: TrendingUp },
    ],
  },
  {
    label: 'Insights',
    items: [
      { to: '/analytics', label: 'Analytics', icon: BarChart3 },
      { to: '/reports', label: 'Reports', icon: Table2 },
    ],
  },
  {
    label: 'System',
    items: [
      { to: '/review-inbox', label: 'Review inbox', icon: Inbox, badge: true },
      { to: '/integrations', label: 'Integrations', icon: Plug },
      { to: '/import', label: 'Import data', icon: Upload },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
]

interface Props {
  collapsed: boolean
  onNavigate: () => void
}

/** How many imported items wait for review (FR-006). */
const usePendingCount = () =>
  useQuery({
    queryKey: ['review-inbox', 'count'],
    queryFn: () => api.get<Paged<ReviewItem>>('/review-inbox', { status: 'pending', page_size: 1 }).then((r) => r.total),
    refetchInterval: 60_000,
  }).data ?? 0

export function Sidebar({ collapsed, onNavigate }: Props) {
  const pending = usePendingCount()
  return (
    <nav aria-label="Main" className="flex-1 overflow-y-auto p-3">
      {GROUPS.map((g) => (
        <div key={g.label} className="mb-4">
          <p className={cn('mb-1 px-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase', collapsed && 'lg:sr-only')}>
            {g.label}
          </p>
          <ul className="grid gap-0.5">
            {g.items.map(({ to, label, icon: Icon, end, badge }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  end={end}
                  onClick={onNavigate}
                  title={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-3 rounded-md px-2 py-2 text-sm font-medium hover:bg-muted',
                      isActive && 'bg-muted text-primary',
                    )
                  }
                >
                  <Icon className="size-4 shrink-0" aria-hidden />
                  <span className={cn(collapsed && 'lg:sr-only')}>{label}</span>
                  {badge && pending > 0 && (
                    <span className="ml-auto rounded-full bg-primary px-1.5 text-xs font-semibold text-primary-foreground" aria-label={`${pending} to review`}>{pending}</span>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}
