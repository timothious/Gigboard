import { z } from 'zod'
import { text } from '@/lib'

export const gmailSchema = z.object({
  client_id: text(300),
  client_secret: text(300),
  senders: text(500),
  labels: text(500),
  store_body: z.boolean(),
  sync_interval_minutes: z.string().regex(/^\d+$/, 'Enter whole minutes.').refine((v) => Number(v) >= 5 && Number(v) <= 1440, 'Between 5 and 1440 minutes.'),
  auto_accept: z.record(z.string(), z.boolean()),
})
export type GmailValues = z.infer<typeof gmailSchema>

/** Events that can be accepted without choosing anything; payments always need a project or invoice. */
export const AUTO_EVENTS = [
  ['new_enquiry', 'New enquiries become leads'],
  ['proposal_viewed', 'Proposal viewed'],
  ['invite', 'Invitation to interview'],
  ['offer', 'Offer received'],
  ['hired', 'Hired'],
  ['declined', 'Proposal declined'],
] as const

export const toList = (value: string) => value.split(',').map((v) => v.trim()).filter(Boolean)
