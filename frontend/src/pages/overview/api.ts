import { useQuery } from '@tanstack/react-query'
import { api, type Activity, type ActivityPage, type CalendarItem, type DashboardSummary } from '@/lib'

export const useDashboard = (period: string, currency?: string) =>
  useQuery({
    queryKey: ['dashboard', period, currency],
    queryFn: () => api.get<DashboardSummary>('/dashboard/summary', { period, currency }),
  })

export const useUpcoming = (from: string, to: string) =>
  useQuery({ queryKey: ['calendar', from, to], queryFn: () => api.get<CalendarItem[]>('/calendar', { from, to }) })

export const useRecentActivity = () =>
  useQuery({
    queryKey: ['activities', 'recent'],
    queryFn: () => api.get<ActivityPage>('/activities', { limit: 10 }).then((p): Activity[] => p.items),
  })
