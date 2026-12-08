import { useQuery } from '@tanstack/react-query'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useState } from 'react'
import { Navigate, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'
import { Button, Field, Input } from '@/components'
import { api, ApiError, applyApiErrors, useMe } from '@/lib'
import { useLogin } from './api'
import { AuthLayout } from './components'

const schema = z.object({
  email: z.email('Enter a valid email address.'),
  password: z.string().min(1, 'Enter your password.'),
  totp_code: z.string(),
})
type Values = z.infer<typeof schema>

export function LoginPage() {
  const navigate = useNavigate()
  const [search] = useSearchParams()
  const [needsCode, setNeedsCode] = useState(false)
  const me = useMe()
  const setup = useQuery({ queryKey: ['setup-status'], queryFn: () => api.get<{ setup_required: boolean }>('/setup/status') })
  const login = useLogin()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '', totp_code: '' } })

  if (me.data) return <Navigate to="/" replace />
  if (setup.data?.setup_required) return <Navigate to="/setup" replace />

  const onSubmit = handleSubmit(async (values) => {
    try {
      await login.mutateAsync({ email: values.email, password: values.password, ...(values.totp_code ? { totp_code: values.totp_code } : {}) })
      void navigate('/')
    } catch (e) {
      // With two-step sign-in on, the first answer asks for the code; it is then shown on the code field.
      if (e instanceof ApiError && (e.code === 'totp_required' || e.code === 'invalid_totp')) {
        setNeedsCode(true)
        if (e.code === 'invalid_totp') setError('totp_code', { message: e.message })
      } else if (!applyApiErrors(e, setError)) setError('root', { message: (e as Error).message })
    }
  })

  return (
    <AuthLayout title="Sign in" subtitle="Welcome back.">
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="username" autoFocus {...register('email')} />
        </Field>
        <Field label="Password" error={errors.password?.message}>
          <Input type="password" autoComplete="current-password" {...register('password')} />
        </Field>
        {needsCode && (
          <Field label="Authentication code" hint="From your authenticator app, or one of your backup codes." error={errors.totp_code?.message}>
            <Input autoFocus inputMode="numeric" autoComplete="one-time-code" {...register('totp_code')} />
          </Field>
        )}
        {search.get('reason') === 'locked' && !errors.root && <p role="status" className="text-sm text-muted-foreground">You were signed out after a period of inactivity.</p>}
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <Button type="submit" disabled={isSubmitting}>Sign in</Button>
      </form>
    </AuthLayout>
  )
}
