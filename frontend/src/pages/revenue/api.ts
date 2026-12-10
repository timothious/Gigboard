import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { api, type RevenueSummary } from '@/lib'

export const useRevenue = (params: { from: string; to: string; basis: string; group_by: string; currency?: string }) =>
  useQuery({
    queryKey: ['revenue', params],
    queryFn: () => api.get<RevenueSummary>('/revenue/summary', params),
    placeholderData: keepPreviousData,
  })
