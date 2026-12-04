import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { ApiError } from './api'
import type { Money } from './types'

/** Shows backend field errors on the matching inputs. Returns false when none could be mapped. */
export function applyApiErrors<T extends FieldValues>(err: unknown, setError: UseFormSetError<T>) {
  if (!(err instanceof ApiError)) return false
  const mapped = err.details.filter((d) => d.field)
  mapped.forEach((d) => setError(d.field as Path<T>, { message: d.message }))
  return mapped.length > 0
}

/** Empty form strings become null so PATCH clears the field (and POST omits a value). */
export const emptyToNull = <T extends Record<string, unknown>>(values: T) =>
  Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v === '' ? null : v])) as {
    [K in keyof T]: T[K] extends string ? Exclude<T[K], ''> | null : T[K]
  }

/** Drops empty strings so optional fields are simply not sent. */
export const omitEmpty = <T extends Record<string, unknown>>(values: T) =>
  Object.fromEntries(Object.entries(values).filter(([, v]) => v !== '')) as Partial<T>

export const toMoney = (amount: string, currency: string) =>
  amount ? { amount, currency } : null

export const fromMoney = (m?: Money | null) => ({ amount: m?.amount ?? '', currency: m?.currency ?? '' })

export const AMOUNT_PATTERN = /^\d{1,12}(\.\d{1,2})?$/
