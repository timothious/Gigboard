import { useMutation, useQuery } from '@tanstack/react-query'
import { api, type ImportReport } from '@/lib'

export type FieldSpec = Record<string, { required: string[]; optional: string[] }>

export const useImportFields = () =>
  useQuery({ queryKey: ['import-fields'], queryFn: () => api.get<FieldSpec>('/imports/csv/fields'), staleTime: Infinity })

export const useRunImport = (step: 'preview' | 'commit') =>
  useMutation({
    mutationFn: (v: { entity: string; file: File; mapping: Record<string, string> }) => {
      const form = new FormData()
      form.append('file', v.file)
      form.append('entity', v.entity)
      form.append('mapping', JSON.stringify(v.mapping))
      return api.form<ImportReport>(`/imports/csv/${step}`, form)
    },
    meta: step === 'commit' ? { success: 'Import finished' } : { inline: true },
  })
