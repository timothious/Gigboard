import { useMutation } from '@tanstack/react-query'
import { api, ME_KEY, queryClient } from '@/lib'

// Wait for /auth/me to refresh so the route guard sees the new session before navigating.
const signedIn = () => queryClient.refetchQueries({ queryKey: ME_KEY })

export const useLogin = () =>
  useMutation({
    mutationFn: (body: { email: string; password: string; totp_code?: string }) => api.post('/auth/login', body),
    onSuccess: signedIn,
    meta: { inline: true },
  })

export const useSetup = () =>
  useMutation({
    mutationFn: (body: { email: string; display_name: string; password: string }) => api.post('/setup', body),
    onSuccess: signedIn,
    meta: { inline: true },
  })
