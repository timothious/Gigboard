import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type Paged, type TimeEntry } from '@/lib'

export const useTimer = () =>
  useQuery({ queryKey: ['timer'], queryFn: () => api.get<TimeEntry | null>('/timer'), staleTime: 0 })

export const useStartTimer = () =>
  useMutation({
    mutationFn: (body: { task_id?: string; project_id?: string; stop_current?: boolean }) =>
      api.post<TimeEntry>('/timer/start', body),
    meta: { success: 'Timer started' },
  })

export const useStopTimer = () =>
  useMutation({ mutationFn: () => api.post<TimeEntry>('/timer/stop'), meta: { success: 'Timer stopped' } })

export const useTimeEntries = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['time-entries', params],
    queryFn: () => api.get<Paged<TimeEntry>>('/time-entries', params),
    placeholderData: keepPreviousData,
  })

export const useCreateEntry = () =>
  useMutation({
    mutationFn: (body: { project_id: string; task_id?: string; started_at: string; duration_seconds: number; billable: boolean; note?: string | null }) =>
      api.post<TimeEntry>('/time-entries', body),
    meta: { success: 'Time logged' },
  })

export const useDeleteEntry = () =>
  useMutation({ mutationFn: (id: string) => api.delete(`/time-entries/${id}`), meta: { success: 'Time entry deleted' } })
