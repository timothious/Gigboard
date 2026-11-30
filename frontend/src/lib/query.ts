import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from './api'
import { toast } from './toast'

export const ME_KEY = ['me']

const isUnauthenticated = (e: unknown) => e instanceof ApiError && e.status === 401
// Field-level 422s and mutations flagged meta.inline are shown inside their form, so they get no toast.
const isFormError = (e: unknown) =>
  e instanceof ApiError && e.status === 422 && e.details.some((d) => d.field)

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: (count, e) => !(e instanceof ApiError && e.status < 500) && count < 2,
    },
  },
  // A 401 that survived the refresh attempt means the session is over: the route guard reacts.
  queryCache: new QueryCache({
    onError: (e) => isUnauthenticated(e) && queryClient.setQueryData(ME_KEY, null),
  }),
  mutationCache: new MutationCache({
    // Single-user app with small data: after any write, refresh whatever is on screen.
    onSuccess: (_data, _vars, _ctx, mutation) => {
      void queryClient.invalidateQueries()
      if (mutation.meta?.success) toast.success(String(mutation.meta.success))
    },
    onError: (e, _vars, _ctx, mutation) => {
      if (isUnauthenticated(e) && !mutation.meta?.inline) queryClient.setQueryData(ME_KEY, null)
      else if (!isFormError(e) && !mutation.meta?.inline) toast.error(e.message)
    },
  }),
})
