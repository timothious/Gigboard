const BASE = '/api/v1'

export interface ApiErrorDetail {
  field?: string
  code?: string
  message?: string
  [key: string]: unknown
}

export class ApiError extends Error {
  status: number
  code: string
  details: ApiErrorDetail[]

  constructor(status: number, code: string, message: string, details: ApiErrorDetail[] = []) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

type Params = Record<string, string | number | boolean | null | undefined>
interface Options {
  params?: Params
  body?: unknown
  form?: FormData
}

const NO_REFRESH = ['/auth/login', '/auth/refresh', '/setup']
const csrfToken = () => /(?:^|; )gb_csrf=([^;]*)/.exec(document.cookie)?.[1] ?? ''

let refreshing: Promise<boolean> | null = null
const refreshSession = () =>
  (refreshing ??= fetch(`${BASE}/auth/refresh`, { method: 'POST' })
    .then((r) => r.ok)
    .finally(() => (refreshing = null)))

function queryString(params?: Params) {
  const entries = Object.entries(params ?? {}).filter(([, v]) => v !== undefined && v !== null && v !== '')
  return entries.length ? `?${new URLSearchParams(entries.map(([k, v]) => [k, String(v)]))}` : ''
}

async function request<T>(method: string, path: string, opts: Options = {}, retry = true): Promise<T> {
  const headers: Record<string, string> = {}
  if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken()
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  const res = await fetch(BASE + path + queryString(opts.params), {
    method,
    headers,
    body: opts.form ?? (opts.body === undefined ? undefined : JSON.stringify(opts.body)),
  })
  // An expired access token is renewed once with the refresh cookie, then the call is retried.
  if (res.status === 401 && retry && !NO_REFRESH.includes(path) && (await refreshSession())) {
    return request<T>(method, path, opts, false)
  }
  if (res.status === 204) return undefined as T
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const e = data?.error
    // "Request validation failed." says little: when the server names what is wrong, show that.
    const message = e?.code === 'validation_error' && e.details?.[0]?.message ? e.details[0].message : (e?.message ?? res.statusText)
    throw new ApiError(res.status, e?.code ?? 'error', message, e?.details)
  }
  return data as T
}

export const api = {
  get: <T>(path: string, params?: Params) => request<T>('GET', path, { params }),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, { body }),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', path, { body }),
  put: <T>(path: string, body: unknown) => request<T>('PUT', path, { body }),
  delete: (path: string) => request<void>('DELETE', path),
  form: <T>(path: string, form: FormData) => request<T>('POST', path, { form }),
  upload: <T>(path: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<T>('POST', path, { form })
  },
}
