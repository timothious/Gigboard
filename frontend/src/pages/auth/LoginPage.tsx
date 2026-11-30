import { useQuery } from '@tanstack/react-query'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate } from 'react-router'
import { z } from 'zod'
import { Button, Field, Input } from '@/components'
import { api, applyApiErrors, useMe } from '@/lib'
import { useLogin } from './api'
import { AuthLayout } from './components'

const schema = z.object({ email: z.email('Enter a valid email address.'), password: z.string().min(1, 'Enter your password.') })
type Values = z.infer<typeof schema>

export function LoginPage() {
  const navigate = useNavigate()
  const me = useMe()
  const setup = useQuery({ queryKey: ['setup-status'], queryFn: () => api.get<{ setup_required: boolean }>('/setup/status') })
  const login = useLogin()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema) })

  if (me.data) return <Navigate to="/" replace />
  if (setup.data?.setup_required) return <Navigate to="/setup" replace />

  const onSubmit = handleSubmit(async (values) => {
    try {
      await login.mutateAsync(values)
      void navigate('/')
    } catch (e) {
      if (!applyApiErrors(e, setError)) setError('root', { message: (e as Error).message })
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
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <Button type="submit" disabled={isSubmitting}>Sign in</Button>
      </form>
    </AuthLayout>
  )
}
