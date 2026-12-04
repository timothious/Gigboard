import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Client, Currency, ExpenseCategory, Milestone, Paged, Platform, Project, ServiceCategory } from './types'

const stable = { staleTime: 5 * 60_000 }

export const usePlatforms = () =>
  useQuery({ queryKey: ['platforms'], queryFn: () => api.get<Platform[]>('/platforms'), ...stable })

export const useServiceCategories = () =>
  useQuery({
    queryKey: ['service-categories'],
    queryFn: () => api.get<ServiceCategory[]>('/service-categories'),
    ...stable,
  })

export const useExpenseCategories = () =>
  useQuery({
    queryKey: ['expense-categories'],
    queryFn: () => api.get<ExpenseCategory[]>('/expense-categories'),
    ...stable,
  })

export const useCurrencies = () =>
  useQuery({ queryKey: ['currencies'], queryFn: () => api.get<Currency[]>('/currencies'), ...stable })

/** Clients for pickers (the API caps a page at 100). */
export const useClientOptions = () =>
  useQuery({
    queryKey: ['clients', 'options'],
    queryFn: () => api.get<Paged<Client>>('/clients', { page_size: 100, sort: 'name' }).then((r) => r.items),
    ...stable,
  })

export const useProjectOptions = () =>
  useQuery({
    queryKey: ['projects', 'options'],
    queryFn: () => api.get<Paged<Project>>('/projects', { page_size: 100, sort: 'name' }).then((r) => r.items),
    ...stable,
  })

export const useMilestones = (projectId?: string) =>
  useQuery({
    queryKey: ['milestones', projectId],
    queryFn: () => api.get<Milestone[]>(`/projects/${projectId}/milestones`),
    enabled: !!projectId,
  })
