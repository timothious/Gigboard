import { useQuery } from '@tanstack/react-query'
import {
  api, type Breakdown, type Categories, type HoursReport, type ProjectValues, type Retention, type RevenuePerHour,
  type RevenueSummary, type TaskRates,
} from '@/lib'

export type Period = { from?: string; to?: string; currency?: string }

const get = <T>(path: string, params: Record<string, string | undefined> = {}) => ({
  queryKey: ['analytics', path, params],
  queryFn: () => api.get<T>(`/analytics/${path}`, params),
})

export const useRevenueSeries = (p: Period, granularity: string) => useQuery(get<RevenueSummary>('revenue', { ...p, granularity }))
export const useBreakdown = (p: Period, by: 'platform' | 'client') => useQuery(get<Breakdown>(`revenue-by-${by}`, p))
export const useProjectValues = (p: Period) => useQuery(get<ProjectValues>('project-values', p))
export const useRetention = () => useQuery(get<Retention>('retention'))
export const useTaskRates = (p: Period) => useQuery(get<TaskRates>('tasks', p))
export const useHours = (groupBy: string) => useQuery(get<HoursReport>('hours', { group_by: groupBy }))
export const useRevenuePerHour = (p: Period) => useQuery(get<RevenuePerHour>('revenue-per-hour', p))
export const useCategories = (p: Period) => useQuery(get<Categories>('categories', p))
