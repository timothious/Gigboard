import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type Client, type Contact, type Lead, type LeadCreate, type LeadPatch, type Paged } from '@/lib'

export const LEAD_STATUSES = ['new', 'contacted', 'qualified', 'proposal_sent', 'negotiating', 'won', 'lost']
export const CLOSED = ['won', 'lost']

export const useLeads = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['leads', 'list', params],
    queryFn: () => api.get<Paged<Lead>>('/leads', params),
    placeholderData: keepPreviousData,
  })

export const useLead = (id: string) => useQuery({ queryKey: ['leads', id], queryFn: () => api.get<Lead>(`/leads/${id}`) })

export const useCreateLead = () =>
  useMutation({ mutationFn: (body: LeadCreate) => api.post<Lead>('/leads', body), meta: { success: 'Lead created' } })

export const useUpdateLead = (id: string) =>
  useMutation({ mutationFn: (body: LeadPatch) => api.patch<Lead>(`/leads/${id}`, body), meta: { success: 'Lead saved' } })

export const useArchiveLead = (id: string) =>
  useMutation({
    mutationFn: (archive: boolean) => api.post<Lead>(`/leads/${id}/${archive ? 'archive' : 'unarchive'}`),
    meta: { success: 'Lead updated' },
  })

export const useConvertLead = (id: string) =>
  useMutation({
    mutationFn: (body: { client_name?: string; copy_contact: boolean }) =>
      api.post<{ client: Client; contact: Contact | null }>(`/leads/${id}/convert`, body),
    meta: { success: 'Lead converted to client' },
  })
