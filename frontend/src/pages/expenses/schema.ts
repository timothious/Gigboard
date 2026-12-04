import { z } from 'zod'
import { AMOUNT_PATTERN, optionalRate, text } from '@/lib'

export const expenseSchema = z.object({
  category_id: z.string().min(1, 'Choose a category.'),
  project_id: z.string(),
  vendor: text(160),
  description: z.string(),
  amount: z.string().regex(AMOUNT_PATTERN, 'Use a number like 50 or 49.99.'),
  currency: z.string().min(1, 'Choose a currency.'),
  expense_date: z.string().min(1, 'Enter the date.'),
  is_billable: z.boolean(),
  fx_rate_to_base: optionalRate,
}).refine((v) => Number(v.amount) > 0, { path: ['amount'], message: 'The amount must be above zero.' })

export type ExpenseValues = z.infer<typeof expenseSchema>
