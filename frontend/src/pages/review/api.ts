import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type Paged, type Proposal, type ReviewItem } from '@/lib'

export const useReviewItems = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['review-inbox', params],
    queryFn: () => api.get<Paged<ReviewItem>>('/review-inbox', params),
    placeholderData: keepPreviousData,
  })

/** The open proposals an email can be linked to. */
export const useLinkableProposals = (enabled: boolean) =>
  useQuery({
    queryKey: ['proposals', 'linkable'],
    queryFn: () => api.get<Paged<Proposal>>('/proposals', { page_size: 100, status: 'submitted,viewed,interviewing,negotiating' }),
    enabled,
  })

export const useAccept = () =>
  useMutation({
    mutationFn: (v: { id: string; overrides?: Record<string, unknown>; link_to_id?: string }) =>
      api.post<ReviewItem>(`/review-inbox/${v.id}/accept`, { overrides: v.overrides ?? {}, link_to_id: v.link_to_id }),
    meta: { success: 'Accepted' },
  })

export const useDismiss = () =>
  useMutation({
    mutationFn: (v: { id: string; action: 'reject' | 'ignore' }) => api.post<ReviewItem>(`/review-inbox/${v.id}/${v.action}`),
  })

export const useBulk = () =>
  useMutation({
    mutationFn: (v: { ids: string[]; action: 'accept' | 'reject' | 'ignore' }) =>
      api.post<{ done: number; failed: string[] }>('/review-inbox/bulk', v),
  })
