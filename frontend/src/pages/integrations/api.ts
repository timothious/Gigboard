import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type Integration, type Paged, type SyncLog } from '@/lib'

export const useIntegrations = () =>
  useQuery({
    queryKey: ['integrations'],
    queryFn: () => api.get<Integration[]>('/integrations'),
    // A running sync finishes in the background, so keep looking while one is in progress.
    refetchInterval: (q) => (q.state.data?.some((i) => i.status === 'running') ? 2000 : false),
  })

export interface IntegrationChanges {
  is_enabled?: boolean
  config?: { client_id?: string; labels?: string[]; senders?: string[]; store_body?: boolean }
  client_secret?: string
  sync_interval_minutes?: number
  auto_accept?: Record<string, boolean>
}

export const useUpdateIntegration = (id: string) =>
  useMutation({
    mutationFn: (body: IntegrationChanges) => api.patch<Integration>(`/integrations/${id}`, body),
    meta: { success: 'Saved' },
  })

export const useConnect = (id: string) =>
  useMutation({
    mutationFn: () => api.post<{ authorization_url: string }>(`/integrations/${id}/connect`),
    onSuccess: (r) => window.location.assign(r.authorization_url),
  })

export const useDisconnect = (id: string) =>
  useMutation({
    mutationFn: (delete_payloads: boolean) => api.post<Integration>(`/integrations/${id}/disconnect`, { delete_payloads }),
    meta: { success: 'Disconnected' },
  })

export const useTestIntegration = (id: string) =>
  useMutation({ mutationFn: () => api.post<{ ok: boolean; detail: string }>(`/integrations/${id}/test`) })

export const useSyncNow = (id: string) =>
  useMutation({ mutationFn: () => api.post<{ job_id: string }>(`/integrations/${id}/sync`), meta: { success: 'Sync started' } })

export const useSyncLogs = (id: string) =>
  useQuery({
    queryKey: ['integrations', id, 'logs'],
    queryFn: () => api.get<Paged<SyncLog>>(`/integrations/${id}/sync-logs`, { page_size: 10 }),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => (q.state.data?.items.some((l) => l.status === 'running') ? 2000 : false),
  })
