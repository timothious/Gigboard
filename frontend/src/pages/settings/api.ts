import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import {
  api, type AuditEntry, type Backup, type BusinessProfile, type ExchangeRate, type Paged, type Session, type Settings,
  type TotpSetup,
} from '@/lib'

export const useUpdateSettings = () =>
  useMutation({ mutationFn: (body: Partial<Settings>) => api.patch('/settings', body), meta: { success: 'Settings saved' } })

export const useBusinessProfile = () =>
  useQuery({ queryKey: ['business-profile'], queryFn: () => api.get<BusinessProfile>('/settings/business-profile') })

export const useSaveBusinessProfile = () =>
  useMutation({
    mutationFn: (body: BusinessProfile) => api.put<BusinessProfile>('/settings/business-profile', body),
    meta: { success: 'Business profile saved' },
  })

export const useToggleCurrency = () =>
  useMutation({ mutationFn: (v: { code: string; is_enabled: boolean }) => api.patch(`/currencies/${v.code}`, { is_enabled: v.is_enabled }) })

export const useExchangeRates = (page: number) =>
  useQuery({
    queryKey: ['exchange-rates', page],
    queryFn: () => api.get<Paged<ExchangeRate>>('/exchange-rates', { page, page_size: 10 }),
    placeholderData: keepPreviousData,
  })

export const useAddRate = () =>
  useMutation({
    mutationFn: (body: { from_currency: string; to_currency: string; rate: string; rate_date: string }) => api.post('/exchange-rates', body),
    meta: { success: 'Rate saved' },
  })

export const useChangePassword = () =>
  useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) => api.post('/auth/change-password', body),
    meta: { inline: true, success: 'Password changed. Other sessions were signed out.' },
  })

export const useSessions = () => useQuery({ queryKey: ['sessions'], queryFn: () => api.get<Session[]>('/auth/sessions') })

export const useRevokeSession = () =>
  useMutation({ mutationFn: (id: string) => api.delete(`/auth/sessions/${id}`), meta: { success: 'Session revoked' } })

export const useBackups = () =>
  useQuery({
    queryKey: ['backups'],
    queryFn: () => api.get<Backup[]>('/backups'),
    refetchInterval: (q) => (q.state.data?.some((b) => b.status === 'running') ? 2000 : false),
  })

export const useCreateBackup = () =>
  useMutation({ mutationFn: (encrypt: boolean) => api.post('/backups', { encrypt }), meta: { success: 'Backup started' } })

export const useVerifyBackup = () =>
  useMutation({ mutationFn: (id: string) => api.post<Backup>(`/backups/${id}/verify`) })

export const useUploadBackup = () =>
  useMutation({ mutationFn: (file: File) => api.upload<Backup>('/backups/upload', file), meta: { success: 'Backup added' } })

export const useRestoreBackup = () =>
  useMutation({
    mutationFn: (id: string) =>
      api.post<{ restored: string; snapshot: string; missing_attachments: number }>(`/backups/${id}/restore`, { confirm_phrase: 'RESTORE' }),
    meta: { inline: true },
  })

export const useWipe = () =>
  useMutation({
    mutationFn: (password: string) => api.post<{ snapshot: string }>('/system/wipe', { confirm_phrase: 'DELETE ALL DATA', password }),
    meta: { inline: true, success: 'All business data was deleted. A backup was taken first.' },
  })

export const useAuditLog = (page: number) =>
  useQuery({
    queryKey: ['audit-log', page],
    queryFn: () => api.get<Paged<AuditEntry>>('/audit-log', { page, page_size: 15 }),
    placeholderData: keepPreviousData,
  })

export const useStartTotp = () => useMutation({ mutationFn: () => api.post<TotpSetup>('/auth/2fa/enroll') })

export const useEnableTotp = () =>
  useMutation({
    mutationFn: (code: string) => api.post<{ backup_codes: string[] }>('/auth/2fa/verify', { code }),
    meta: { inline: true, success: 'Two-step sign-in is on' },
  })

export const useDisableTotp = () =>
  useMutation({
    mutationFn: (body: { password: string; code: string }) => api.post('/auth/2fa/disable', body),
    meta: { inline: true, success: 'Two-step sign-in is off' },
  })
