import { useQuery } from '@tanstack/react-query'
import { api } from './api'
import type { Client, Currency, Paged, Platform, ServiceCategory } from './types'

const stable = { staleTime: 5 * 60_000 }

export const usePlatforms = () =>
  useQuery({ queryKey: ['platforms'], queryFn: () => api.get<Platform[]>('/platforms'), ...stable })

export const useServiceCategories = () =>
  useQuery({
    queryKey: ['service-categories'],
    queryFn: () => api.get<ServiceCategory[]>('/service-categories'),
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
