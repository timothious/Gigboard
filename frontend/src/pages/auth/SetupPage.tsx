import { useQuery } from '@tanstack/react-query'
import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate } from 'react-router'
import { z } from 'zod'
import { Button, Field, Input } from '@/components'
import { api, applyApiErrors, MIN_PASSWORD_LENGTH } from '@/lib'
import { useSetup } from './api'
import { AuthLayout } from './components'

const schema = z
  .object({
    display_name: z.string().trim().min(1, 'Enter your name.').max(120),
    email: z.email('Enter a valid email address.'),
    password: z.string().min(MIN_PASSWORD_LENGTH, `Use at least ${MIN_PASSWORD_LENGTH} characters.`),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'Passwords do not match.' })
type Values = z.infer<typeof schema>

export function SetupPage() {
  const navigate = useNavigate()
  const status = useQuery({ queryKey: ['setup-status'], queryFn: () => api.get<{ setup_required: boolean }>('/setup/status') })
  const setup = useSetup()
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<Values>({ resolver: zodResolver(schema) })

  if (status.data && !status.data.setup_required) return <Navigate to="/login" replace />

  const onSubmit = handleSubmit(async ({ display_name, email, password }) => {
    try {
      await setup.mutateAsync({ display_name, email, password })
      void navigate('/')
    } catch (e) {
      if (!applyApiErrors(e, setError)) setError('root', { message: (e as Error).message })
    }
  })

  return (
    <AuthLayout title="Create your account" subtitle="One owner account for this installation.">
      <form onSubmit={onSubmit} className="grid gap-4" noValidate>
        <Field label="Your name" error={errors.display_name?.message}>
          <Input autoComplete="name" autoFocus {...register('display_name')} />
        </Field>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" autoComplete="username" {...register('email')} />
        </Field>
        <Field label="Password" error={errors.password?.message} hint={`At least ${MIN_PASSWORD_LENGTH} characters.`}>
          <Input type="password" autoComplete="new-password" {...register('password')} />
        </Field>
        <Field label="Repeat password" error={errors.confirm?.message}>
          <Input type="password" autoComplete="new-password" {...register('confirm')} />
        </Field>
        {errors.root && <p role="alert" className="text-sm text-danger">{errors.root.message}</p>}
        <Button type="submit" disabled={isSubmitting}>Create account</Button>
      </form>
    </AuthLayout>
  )
}
