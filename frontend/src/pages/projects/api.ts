import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type Milestone, type Paged, type Project, type ProjectCreate } from '@/lib'

export const PROJECT_STATUSES = ['planned', 'active', 'on_hold', 'completed', 'cancelled']
export const MILESTONE_STATUSES = ['not_started', 'in_progress', 'completed']

export const useProjects = (params: Record<string, string | number | undefined>) =>
  useQuery({
    queryKey: ['projects', 'list', params],
    queryFn: () => api.get<Paged<Project>>('/projects', params),
    placeholderData: keepPreviousData,
  })

export const useProject = (id: string) =>
  useQuery({ queryKey: ['projects', id], queryFn: () => api.get<Project>(`/projects/${id}`) })

export const useCreateProject = () =>
  useMutation({ mutationFn: (body: ProjectCreate) => api.post<Project>('/projects', body), meta: { success: 'Project created' } })

export const useUpdateProject = (id: string) =>
  useMutation({ mutationFn: (body: Partial<ProjectCreate>) => api.patch<Project>(`/projects/${id}`, body), meta: { success: 'Project saved' } })

export const useChangeProjectStatus = (id: string) =>
  useMutation({
    mutationFn: (body: { to_status: string; override?: boolean }) => api.post<Project>(`/projects/${id}/status`, body),
    meta: { inline: true, success: 'Status updated' },
  })

export const useArchiveProject = (id: string) =>
  useMutation({
    mutationFn: (archive: boolean) => api.post<Project>(`/projects/${id}/${archive ? 'archive' : 'unarchive'}`),
    meta: { success: 'Project updated' },
  })

export const useSaveMilestone = (projectId: string, id?: string) =>
  useMutation({
    mutationFn: (body: { title?: string; description?: string | null; due_date?: string | null; amount?: string | null; status?: string }) =>
      id ? api.patch<Milestone>(`/milestones/${id}`, body) : api.post<Milestone>(`/projects/${projectId}/milestones`, body),
  })

export const useDeleteMilestone = () =>
  useMutation({ mutationFn: (id: string) => api.delete(`/milestones/${id}`), meta: { success: 'Milestone deleted' } })

export const useReorderMilestones = (projectId: string) =>
  useMutation({ mutationFn: (ordered_ids: string[]) => api.post(`/projects/${projectId}/milestones/reorder`, { ordered_ids }) })
