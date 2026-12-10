import { useQuery } from '@tanstack/react-query'
import { api, type RevenuePerHour, type TimeReport } from '@/lib'

export const useTimeReport = (params: { group_by: string; from: string; to: string }) =>
  useQuery({ queryKey: ['time', 'report', params], queryFn: () => api.get<TimeReport>('/time/reports', params) })

/** FR-084: effective hourly rate = revenue received in the period divided by hours tracked in it. */
export const useEffectiveRate = (from: string, to: string) =>
  useQuery({
    queryKey: ['time', 'rate', from, to],
    queryFn: () => api.get<RevenuePerHour>('/analytics/revenue-per-hour', { from, to }),
  })
