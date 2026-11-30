import { useMutation, useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { api, ApiError } from './api'
import { ME_KEY, queryClient } from './query'
import type { Me } from './types'

/** The signed-in owner, or null when signed out (a 401 is an answer, not an error). */
export const useMe = () =>
  useQuery({
    queryKey: ME_KEY,
    retry: false,
    queryFn: () =>
      api.get<Me>('/auth/me').catch((e: unknown) => {
        if (e instanceof ApiError && e.status === 401) return null
        throw e
      }),
  })

export const useSettings = () => useMe().data?.settings

export function useLogout() {
  const navigate = useNavigate()
  return useMutation({
    mutationFn: () => api.post('/auth/logout'),
    onSuccess: () => {
      queryClient.clear()
      queryClient.setQueryData(ME_KEY, null)
      void navigate('/login')
    },
  })
}
