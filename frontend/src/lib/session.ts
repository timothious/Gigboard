import { useEffect } from 'react'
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
    mutationFn: (reason?: 'locked') => api.post('/auth/logout').then(() => reason),
    onSuccess: (reason) => {
      queryClient.clear()
      queryClient.setQueryData(ME_KEY, null)
      void navigate(reason ? `/login?reason=${reason}` : '/login')
    },
  })
}

const ACTIVITY = ['pointerdown', 'keydown', 'wheel', 'touchstart'] as const

/** FR-146 auto-lock: signs out after the configured minutes without keyboard, mouse or touch input. */
export function useAutoLock(minutes: number) {
  const logout = useLogout()
  const { mutate } = logout
  useEffect(() => {
    if (!minutes) return
    let timer = window.setTimeout(() => mutate('locked'), minutes * 60_000)
    const reset = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => mutate('locked'), minutes * 60_000)
    }
    ACTIVITY.forEach((e) => window.addEventListener(e, reset, { passive: true }))
    return () => {
      window.clearTimeout(timer)
      ACTIVITY.forEach((e) => window.removeEventListener(e, reset))
    }
  }, [minutes, mutate])
}
