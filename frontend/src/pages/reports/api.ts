import { useQuery } from '@tanstack/react-query'
import { api, type ReportInfo, type ReportTable } from '@/lib'

export const useReports = () => useQuery({ queryKey: ['reports'], queryFn: () => api.get<ReportInfo[]>('/reports'), staleTime: 5 * 60_000 })

export const useReport = (key: string, from: string, to: string) =>
  useQuery({ queryKey: ['reports', key, from, to], queryFn: () => api.get<ReportTable>(`/reports/${key}`, { from, to }), enabled: !!key })
