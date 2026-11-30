import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type BusinessProfile, type ExchangeRate, type Paged, type Session, type Settings } from '@/lib'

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
