import { z } from 'zod'
import { AMOUNT_PATTERN, optionalAmount, optionalRate, text } from '@/lib'

export const paymentSchema = z
  .object({
    client_id: z.string(),
    project_id: z.string(),
    platform_id: z.string(),
    amount: z.string().regex(AMOUNT_PATTERN, 'Use a number like 900 or 900.50.'),
    currency: z.string().min(1, 'Choose a currency.'),
    platform_fee: optionalAmount,
    received_date: z.string().min(1, 'Enter the date received.'),
    method: text(40),
    reference: text(200),
    fx_rate_to_base: optionalRate,
  })
  .refine((v) => Number(v.amount) > 0, { path: ['amount'], message: 'The amount must be above zero.' })
  .refine((v) => Number(v.platform_fee || 0) <= Number(v.amount), {
    path: ['platform_fee'],
    message: 'The fee cannot exceed the amount.',
  })

export type PaymentValues = z.infer<typeof paymentSchema>

export const newInvoiceSchema = z.object({
  client_id: z.string().min(1, 'Choose a client.'),
  project_id: z.string(),
  currency: z.string(),
})
export type NewInvoiceValues = z.infer<typeof newInvoiceSchema>
