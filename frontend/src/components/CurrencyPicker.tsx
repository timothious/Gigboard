import { Select } from './ui'
import { useCurrencies, useSettings } from '@/lib'

interface Props {
  /** The chosen display currency, or undefined for the base currency. */
  value?: string
  onChange: (currency?: string) => void
}

/** Shows revenue figures in another enabled currency, converted with the latest stored rate. */
export function CurrencyPicker({ value, onChange }: Props) {
  const base = useSettings()?.base_currency
  const currencies = (useCurrencies().data ?? []).filter((c) => c.is_enabled)
  return (
    <Select aria-label="Show amounts in" className="w-32" value={value ?? base ?? ''} onChange={(e) => onChange(e.target.value === base ? undefined : e.target.value)}>
      {currencies.map((c) => <option key={c.code} value={c.code}>{c.code}{c.code === base ? ' (base)' : ''}</option>)}
    </Select>
  )
}
