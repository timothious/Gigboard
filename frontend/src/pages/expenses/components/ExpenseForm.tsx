import { zodResolver } from '@hookform/resolvers/zod'
import { useForm, useWatch } from 'react-hook-form'
import { Button, Checkbox, Field, Input, Select, Textarea, useSaveExpense } from '@/components'
import {
  applyApiErrors, emptyToNull, omitEmpty, todayInTimeZone, useCurrencies, useExpenseCategories, useProjectOptions,
  useSettings, type Expense,
} from '@/lib'
import { expenseSchema, type ExpenseValues } from '../schema'

interface Props {
  /** When editing, the amount and currency are fixed: void and re-enter to correct them. */
  expense?: Expense
  onSaved: () => void
  onCancel: () => void
}

export function ExpenseForm({ expense, onSaved, onCancel }: Props) {
  const base = useSettings()?.base_currency ?? 'USD'
  const categories = (useExpenseCategories().data ?? []).filter((c) => c.is_active)
  const projects = useProjectOptions().data ?? []
  const currencies = useCurrencies().data ?? []
  const save = useSaveExpense(expense?.id)
  const { register, handleSubmit, setError, control, formState: { errors, isSubmitting } } = useForm<ExpenseValues>({
    resolver: zodResolver(expenseSchema),
    defaultValues: {
      category_id: expense?.category_id ?? '', project_id: expense?.project_id ?? '', vendor: expense?.vendor ?? '',
      description: expense?.description ?? '', amount: expense?.amount ?? '', currency: expense?.currency ?? base,
      expense_date: expense?.expense_date ?? todayInTimeZone(), is_billable: expense?.is_billable ?? false,
      fx_rate_to_base: '',
    },
  })
  const currency = useWatch({ control, name: 'currency' })

  const onSubmit = handleSubmit(async (v) => {
    const common = {
      category_id: v.category_id, expense_date: v.expense_date, is_billable: v.is_billable,
      ...emptyToNull({ project_id: v.project_id, vendor: v.vendor, description: v.description }),
    }
    try {
      await save.mutateAsync(
        expense
          ? common
          : ({ ...omitEmpty(common), amount: { amount: v.amount, currency: v.currency }, ...omitEmpty({ fx_rate_to_base: v.fx_rate_to_base }) } as never),
      )
      onSaved()
    } catch (e) {
      applyApiErrors(e, setError)
    }
  })

  return (
    <form onSubmit={onSubmit} className="grid gap-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Category" error={errors.category_id?.message}>
          <Select autoFocus {...register('category_id')}>
            <option value="">Choose…</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
        </Field>
        <Field label="Vendor" error={errors.vendor?.message}><Input {...register('vendor')} /></Field>
        <Field label="Amount" error={errors.amount?.message}><Input inputMode="decimal" disabled={!!expense} {...register('amount')} /></Field>
        <Field label="Currency" error={errors.currency?.message}>
          <Select disabled={!!expense} {...register('currency')}>{currencies.filter((c) => c.is_enabled).map((c) => <option key={c.code} value={c.code}>{c.code}</option>)}</Select>
        </Field>
        {!expense && currency !== base && (
          <Field label={`Rate ${currency} → ${base}`} error={errors.fx_rate_to_base?.message} hint="Leave empty to use the latest stored rate.">
            <Input inputMode="decimal" {...register('fx_rate_to_base')} />
          </Field>
        )}
        <Field label="Date" error={errors.expense_date?.message}><Input type="date" {...register('expense_date')} /></Field>
        <Field label="Project">
          <Select {...register('project_id')}>
            <option value="">None</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select>
        </Field>
      </div>
      <Field label="Description"><Textarea {...register('description')} /></Field>
      <Checkbox label="Billable to the client" {...register('is_billable')} />
      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>Cancel</Button>
        <Button type="submit" disabled={isSubmitting}>{expense ? 'Save changes' : 'Add expense'}</Button>
      </div>
    </form>
  )
}
