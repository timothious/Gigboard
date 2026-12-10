import { z } from 'zod'
import { AMOUNT_PATTERN, optionalAmount, text } from '@/lib'

export const invoiceSchema = z.object({
  currency: z.string().min(1, 'Choose a currency.'),
  project_id: z.string(),
  discount_amount: optionalAmount,
  tax_percent: z.string().regex(/^\d{1,3}(\.\d{1,2})?$/, 'Use a number like 7.5.'),
  notes: z.string(),
  items: z.array(
    z.object({
      description: text(1000).min(1, 'Describe the line.'),
      quantity: z.string().regex(/^\d{1,8}(\.\d{1,2})?$/, 'Use a number like 1 or 2.5.'),
      unit_price: z.string().regex(AMOUNT_PATTERN, 'Use a number like 100 or 99.50.'),
      milestone_id: z.string(),
    }),
  ),
})
export type InvoiceValues = z.infer<typeof invoiceSchema>

export const issueSchema = z
  .object({ issue_date: z.string(), due_date: z.string(), fx_rate_to_base: z.string() })
  .refine((v) => !v.issue_date || !v.due_date || v.due_date >= v.issue_date, {
    path: ['due_date'],
    message: 'The due date cannot be before the issue date.',
  })
export type IssueValues = z.infer<typeof issueSchema>
