import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import {
  api, type Client, type ClientCreate, type ClientRow, type ClientDetail, type Contact, type ContactCreate, type Lead, type Paged,
  type Project, type Proposal,
} from '@/lib'

export const useClients = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['clients', 'list', params],
    queryFn: () => api.get<Paged<ClientRow>>('/clients', params),
    placeholderData: keepPreviousData,
  })

export const useClient = (id: string) =>
  useQuery({ queryKey: ['clients', id], queryFn: () => api.get<ClientDetail>(`/clients/${id}`) })

export const useCreateClient = () =>
  useMutation({ mutationFn: (body: ClientCreate) => api.post<ClientDetail>('/clients', body), meta: { success: 'Client created' } })

export const useUpdateClient = (id: string) =>
  useMutation({
    mutationFn: (body: Partial<ClientCreate>) => api.patch<ClientDetail>(`/clients/${id}`, body),
    meta: { success: 'Client saved' },
  })

export const useArchiveClient = (id: string) =>
  useMutation({
    mutationFn: (v: { archive: boolean; force?: boolean }) =>
      api.post<Client>(`/clients/${id}/${v.archive ? 'archive' : 'unarchive'}${v.force ? '?force=true' : ''}`),
    meta: { inline: true, success: 'Client updated' },
  })

export const useSaveContact = (clientId: string, contactId?: string) =>
  useMutation({
    mutationFn: (body: Partial<ContactCreate>) =>
      contactId ? api.patch<Contact>(`/contacts/${contactId}`, body) : api.post<Contact>(`/clients/${clientId}/contacts`, body),
    meta: { success: 'Contact saved' },
  })

export const useDeleteContact = () =>
  useMutation({ mutationFn: (id: string) => api.delete(`/contacts/${id}`), meta: { success: 'Contact removed' } })

export const useClientProposals = (clientId: string) =>
  useQuery({
    queryKey: ['proposals', 'by-client', clientId],
    queryFn: () => api.get<Paged<Proposal>>('/proposals', { client_id: clientId, page_size: 100 }),
  })

export const useClientLeads = (clientId: string) =>
  useQuery({
    queryKey: ['leads', 'by-client', clientId],
    queryFn: () => api.get<Paged<Lead>>('/leads', { client_id: clientId, page_size: 100, include_archived: 'true' }),
  })

export const useClientProjects = (clientId: string) =>
  useQuery({
    queryKey: ['projects', 'by-client', clientId],
    queryFn: () => api.get<Paged<Project>>('/projects', { client_id: clientId, page_size: 100, include_archived: 'true' }),
  })
