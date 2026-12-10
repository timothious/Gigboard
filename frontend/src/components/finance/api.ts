import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query'
import {
  api, type Expense, type ExpenseCreate, type Invoice, type InvoiceCreate, type InvoicePatch, type Paged,
  type Payment, type PaymentCreate, type ProjectFinancials,
} from '@/lib'

type Params = Record<string, string | number | undefined>

export const useInvoices = (params: Params) =>
  useQuery({
    queryKey: ['invoices', 'list', params],
    queryFn: () => api.get<Paged<Invoice>>('/invoices', params),
    placeholderData: keepPreviousData,
  })

export const useInvoice = (id: string) =>
  useQuery({ queryKey: ['invoices', id], queryFn: () => api.get<Invoice>(`/invoices/${id}`) })

export const useCreateInvoice = () =>
  useMutation({ mutationFn: (body: InvoiceCreate) => api.post<Invoice>('/invoices', body), meta: { success: 'Draft created' } })

export const useUpdateInvoice = (id: string) =>
  useMutation({ mutationFn: (body: InvoicePatch) => api.patch<Invoice>(`/invoices/${id}`, body), meta: { inline: true, success: 'Invoice saved' } })

export const useDeleteInvoice = (id: string) =>
  useMutation({ mutationFn: () => api.delete(`/invoices/${id}`), meta: { success: 'Draft deleted' } })

export const useIssueInvoice = (id: string) =>
  useMutation({
    mutationFn: (body: { issue_date?: string; due_date?: string; fx_rate_to_base?: string }) => api.post<Invoice>(`/invoices/${id}/issue`, body),
    meta: { inline: true, success: 'Invoice issued' },
  })

export const useVoidInvoice = (id: string) =>
  useMutation({ mutationFn: (reason: string) => api.post<Invoice>(`/invoices/${id}/void`, { reason }), meta: { success: 'Invoice voided' } })

export const usePayments = (params: Params) =>
  useQuery({
    queryKey: ['payments', 'list', params],
    queryFn: () => api.get<Paged<Payment>>('/payments', params),
    placeholderData: keepPreviousData,
  })

export const useRecordPayment = () =>
  useMutation({ mutationFn: (body: PaymentCreate) => api.post<Payment>('/payments', body), meta: { inline: true, success: 'Payment recorded' } })

export const useReversePayment = () =>
  useMutation({ mutationFn: (v: { id: string; reason: string }) => api.post<Payment>(`/payments/${v.id}/reverse`, { reason: v.reason }), meta: { success: 'Payment reversed' } })

export const useExpenses = (params: Params) =>
  useQuery({
    queryKey: ['expenses', 'list', params],
    queryFn: () => api.get<Paged<Expense>>('/expenses', params),
    placeholderData: keepPreviousData,
  })

export const useSaveExpense = (id?: string) =>
  useMutation({
    mutationFn: (body: ExpenseCreate | Partial<ExpenseCreate>) =>
      id ? api.patch<Expense>(`/expenses/${id}`, body) : api.post<Expense>('/expenses', body as ExpenseCreate),
    meta: { inline: true, success: 'Expense saved' },
  })

export const useVoidExpense = () =>
  useMutation({ mutationFn: (v: { id: string; reason: string }) => api.post<Expense>(`/expenses/${v.id}/void`, { reason: v.reason }), meta: { success: 'Expense voided' } })

export const useProjectFinancials = (projectId: string) =>
  useQuery({ queryKey: ['projects', projectId, 'financials'], queryFn: () => api.get<ProjectFinancials>(`/projects/${projectId}/financials`) })

export const useRecalculatePayment = () =>
  useMutation({
    mutationFn: (v: { id: string; fx_rate_to_base: string; reason: string }) =>
      api.post<Payment>(`/payments/${v.id}/recalculate`, { fx_rate_to_base: v.fx_rate_to_base, reason: v.reason }),
    meta: { success: 'Rate recalculated' },
  })

export const useRecalculateExpense = () =>
  useMutation({
    mutationFn: (v: { id: string; fx_rate_to_base: string; reason: string }) =>
      api.post<Expense>(`/expenses/${v.id}/recalculate`, { fx_rate_to_base: v.fx_rate_to_base, reason: v.reason }),
    meta: { success: 'Rate recalculated' },
  })
