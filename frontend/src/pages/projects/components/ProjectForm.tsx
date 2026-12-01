import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Button, Field, Input, Select, Textarea } from '@/components'
import {
  applyApiErrors, emptyToNull, toMoney, useClientOptions, useCurrencies, usePlatforms, useServiceCategories,
  useSettings, type Project,
} from '@/lib'
import { useCreateProject, useUpdateProject } from '../api'
import { projectSchema, type ProjectValues } from '../schema'

interface Props {
  /** Present when editing: the client, platform and status are then fixed or changed elsewhere. */
  project?: Project
  onSaved: (project: Project) => void
  onCancel?: () => void
}

export function ProjectForm({ project, onSaved, onCancel }: Props) {
  const settings = useSettings()
  const clients = useClientOptions().data ?? []
  const platforms = usePlatforms().data ?? []
  const categories = useServiceCategories().data ?? []
  const currencies = useCurrencies().data ?? []
  const create = useCreateProject()
  const update = useUpdateProject(project?.id ?? '')
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } = useForm<ProjectValues>({
    resolver: zodResolver(projectSchema),
    defaultValues: {
      client_id: project?.client_id ?? '', name: project?.name ?? '', description: project?.description ?? '',
      pricing_model: (project?.pricing_model as ProjectValues['pricing_model']) ?? 'fixed',
      budget: project?.budget?.amount ?? '', hourly_rate: project?.hourly_rate ?? '',
      currency: project?.currency ?? settings?.base_currency ?? 'USD', status: 'planned',
      start_date: project?.start_date ?? '', deadline: project?.deadline ?? '',
      platform_id: project?.platform_id ?? '', service_category_id: project?.service_category_id ?? '',
    },
  })

  const onSubmit = handleSubmit(async (v) => {
    const common = {
      name: v.name, pricing_model: v.pricing_model, currency: v.currency, budget: toMoney(v.budget, v.currency),
      ...emptyToNull({ description: v.description, hourly_rate: v.hourly_rate, start_date: v.start_date, deadline: v.deadline, service_category_id: v.service_category_id }),
    }
    try {
      onSaved(
        project
          ? await update.mutateAsync(common as never)
          : await create.mutateAsync({ ...common, client_id: v.client_id, status: v.status, ...emptyToNull({ platform_id: v.platform_id }) } as never),
      )
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" error={errors.name?.message}><Input autoFocus {...register('name')} /></Field>
        {project ? (
          <Field label="Client"><Input disabled value={clients.find((c) => c.id === project.client_id)?.name ?? ''} readOnly /></Field>
        ) : (
          <Field label="Client" error={errors.client_id?.message}>
            <Select {...register('client_id')}>
              <option value="">Choose…</option>
              {clients.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Pricing">
          <Select {...register('pricing_model')}><option value="fixed">Fixed price</option><option value="hourly">Hourly</option><option value="retainer">Retainer</option></Select>
        </Field>
        <Field label="Budget" error={errors.budget?.message}><Input inputMode="decimal" {...register('budget')} /></Field>
        <Field label="Hourly rate" error={errors.hourly_rate?.message}><Input inputMode="decimal" {...register('hourly_rate')} /></Field>
        <Field label="Currency" error={errors.currency?.message}>
          <Select {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
        </Field>
        <Field label="Start date"><Input type="date" {...register('start_date')} /></Field>
        <Field label="Deadline" error={errors.deadline?.message}><Input type="date" {...register('deadline')} /></Field>
        {!project && (
          <>
            <Field label="Platform">
              <Select {...register('platform_id')}><option value="">None</option>{platforms.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</Select>
            </Field>
            <Field label="Status">
              <Select {...register('status')}><option value="planned">Planned</option><option value="active">Active</option></Select>
            </Field>
          </>
        )}
        <Field label="Service category">
          <Select {...register('service_category_id')}>
            <option value="">None</option>
            {categories.filter((c) => c.is_active).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
      </div>
      <Field label="Description"><Textarea {...register('description')} /></Field>
      <div className="flex justify-end gap-2">
        {onCancel && <Button variant="secondary" onClick={onCancel}>Cancel</Button>}
        <Button type="submit" disabled={isSubmitting}>{project ? 'Save changes' : 'Create project'}</Button>
      </div>
    </form>
  )
}
