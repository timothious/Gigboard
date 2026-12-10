import type { Money } from './types'

// Set once the owner's settings load (UI-05, BR-23): dates render in their timezone and format.
let prefs = { dateFormat: 'YYYY-MM-DD', timeZone: 'UTC' }

export const configureFormat = (s: { date_format: string; timezone: string }) => {
  prefs = { dateFormat: s.date_format, timeZone: s.timezone }
}

const isDateOnly = (v: string) => /^\d{4}-\d{2}-\d{2}$/.test(v)

function dateParts(date: Date, timeZone: string) {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).formatToParts(date)
  return Object.fromEntries(parts.map((p) => [p.type, p.value]))
}

export function formatDate(value?: string | null, withTime = false) {
  if (!value) return '—'
  const dateOnly = isDateOnly(value)
  const p = dateParts(new Date(dateOnly ? `${value}T00:00:00Z` : value), dateOnly ? 'UTC' : prefs.timeZone)
  const day = prefs.dateFormat
    .replace('YYYY', p.year)
    .replace('MM', p.month)
    .replace('DD', p.day)
  return withTime && !dateOnly ? `${day} ${p.hour}:${p.minute}` : day
}

/** The time of day of an instant, in the owner's timezone. */
export const formatTime = (value: string) => {
  const p = dateParts(new Date(value), prefs.timeZone)
  return `${p.hour}:${p.minute}`
}

export const todayInTimeZone = () => {
  const p = dateParts(new Date(), prefs.timeZone)
  return `${p.year}-${p.month}-${p.day}`
}

export const formatMoney = (m?: Money | null) =>
  m ? new Intl.NumberFormat(undefined, { style: 'currency', currency: m.currency }).format(Number(m.amount)) : '—'

/** Money from the API's separate amount and currency fields. */
export const formatAmount = (amount: string, currency: string) => formatMoney({ amount, currency })

export const formatPercent = (rate: number) => `${Math.round(rate * 1000) / 10}%`

/** IANA zones for pickers; the browser list omits plain UTC. */
export const TIME_ZONES = ['UTC', ...Intl.supportedValuesOf('timeZone').filter((z) => z !== 'UTC')]
