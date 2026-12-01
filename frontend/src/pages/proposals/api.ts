import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import {
  api, type Conversion, type Paged, type Project, type Proposal, type ProposalCreate, type ProposalDetail, type ProposalEvent,
  type ProposalPatch, type ProposalVersion,
} from '@/lib'

export const useProposals = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['proposals', 'list', params],
    queryFn: () => api.get<Paged<Proposal>>('/proposals', params),
    placeholderData: keepPreviousData,
  })

export const useProposal = (id: string) =>
  useQuery({ queryKey: ['proposals', id], queryFn: () => api.get<ProposalDetail>(`/proposals/${id}`) })

export const useConversion = () =>
  useQuery({
    queryKey: ['proposals', 'conversion'],
    queryFn: () => api.get<Conversion>('/proposals/analytics/conversion', { group_by: 'platform' }),
  })

export const useVersions = (id: string) =>
  useQuery({ queryKey: ['proposals', id, 'versions'], queryFn: () => api.get<ProposalVersion[]>(`/proposals/${id}/versions`) })

export const useEvents = (id: string) =>
  useQuery({ queryKey: ['proposals', id, 'events'], queryFn: () => api.get<ProposalEvent[]>(`/proposals/${id}/events`) })

export const useCreateProposal = () =>
  useMutation({ mutationFn: (body: ProposalCreate) => api.post<Proposal>('/proposals', body), meta: { success: 'Proposal created' } })

export const useUpdateProposal = (id: string) =>
  useMutation({ mutationFn: (body: ProposalPatch) => api.patch<Proposal>(`/proposals/${id}`, body), meta: { success: 'Proposal saved' } })

export const useChangeStatus = (id: string) =>
  useMutation({
    mutationFn: (body: { to_status: string; notes?: string; reason?: string }) => api.post(`/proposals/${id}/status`, body),
    meta: { success: 'Status updated' },
  })

export const useReopen = (id: string) =>
  useMutation({ mutationFn: () => api.post(`/proposals/${id}/reopen`), meta: { success: 'Proposal reopened' } })

export const useDuplicate = (id: string) =>
  useMutation({ mutationFn: () => api.post<Proposal>(`/proposals/${id}/duplicate`), meta: { success: 'Draft created from this proposal' } })

export const useArchiveProposal = (id: string) =>
  useMutation({
    mutationFn: (archive: boolean) => api.post<Proposal>(`/proposals/${id}/${archive ? 'archive' : 'unarchive'}`),
    meta: { success: 'Proposal updated' },
  })

export const useNewVersion = (id: string) =>
  useMutation({
    mutationFn: (body: {
      cover_letter: string
      change_note?: string | null
      amount?: { amount: string; currency: string } | null
    }) => api.post<ProposalVersion>(`/proposals/${id}/versions`, body),
    meta: { success: 'New version saved' },
  })

export const useAddEvent = (id: string) =>
  useMutation({
    mutationFn: (body: {
      event_type: string
      occurred_at?: string
      notes?: string | null
      amount?: { amount: string; currency: string } | null
      details?: Record<string, string>
    }) => api.post<ProposalEvent>(`/proposals/${id}/events`, body),
    meta: { success: 'Event recorded' },
  })

export const useProposalProject = (id: string) =>
  useQuery({
    queryKey: ['projects', 'by-proposal', id],
    queryFn: () =>
      api
        .get<Paged<Project>>('/projects', { proposal_id: id, include_archived: 'true', page_size: 1 })
        .then((r) => r.items[0] ?? null),
  })

export const useCreateProjectFromProposal = (id: string) =>
  useMutation({
    mutationFn: (body: { name?: string; start_date?: string; deadline?: string }) =>
      api.post<Project>(`/proposals/${id}/create-project`, body),
    meta: { inline: true, success: 'Project created' },
  })
