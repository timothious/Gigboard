import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import { api, type BoardColumn, type Paged, type Task, type TaskCreate } from '@/lib'

export const TASK_STATUSES = ['todo', 'in_progress', 'in_review', 'blocked', 'completed']
export const PRIORITIES = ['low', 'medium', 'high', 'urgent']

type Params = Record<string, string | number | undefined>
/** Everything except the title is optional; the server fills in defaults. */
export type NewTask = Pick<TaskCreate, 'title'> & Partial<TaskCreate>

export const useTasks = (params: Params) =>
  useQuery({
    queryKey: ['tasks', 'list', params],
    queryFn: () => api.get<Paged<Task>>('/tasks', params),
    placeholderData: keepPreviousData,
  })

export const useBoard = (projectId?: string) =>
  useQuery({
    queryKey: ['tasks', 'board', projectId],
    queryFn: () => api.get<BoardColumn[]>('/tasks/board', { project_id: projectId }),
  })

export const useTask = (id?: string | null) =>
  useQuery({ queryKey: ['tasks', id], queryFn: () => api.get<Task>(`/tasks/${id}`), enabled: !!id })

export const useCreateTask = () =>
  useMutation({ mutationFn: (body: NewTask) => api.post<Task>('/tasks', body), meta: { success: 'Task created' } })

export const useUpdateTask = (id: string) =>
  useMutation({ mutationFn: (body: Partial<NewTask>) => api.patch<Task>(`/tasks/${id}`, body), meta: { success: 'Task saved' } })

export const useChangeTaskStatus = () =>
  useMutation({
    mutationFn: (v: { id: string; to_status: string; blocked_reason?: string }) =>
      api.post<Task>(`/tasks/${v.id}/status`, { to_status: v.to_status, blocked_reason: v.blocked_reason }),
    meta: { inline: true },
  })

export const useMoveTask = () =>
  useMutation({
    mutationFn: (v: { id: string; status: string; after_id?: string; before_id?: string }) =>
      api.post<Task>(`/tasks/${v.id}/move`, { status: v.status, after_id: v.after_id, before_id: v.before_id }),
  })

export const useDeleteTask = () =>
  useMutation({
    mutationFn: (v: { id: string; confirm?: boolean }) => api.delete(`/tasks/${v.id}${v.confirm ? '?confirm=true' : ''}`),
    meta: { success: 'Task deleted' },
  })
