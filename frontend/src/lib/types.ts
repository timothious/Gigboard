import type { components } from './api-types'

type S = components['schemas']

export type Lead = S['LeadOut']
export type LeadStatus = NonNullable<S['LeadPatch']['status']>
export type LeadCreate = S['LeadCreate']
export type LeadPatch = S['LeadPatch']
export type Client = S['ClientOut']
export type ClientRow = S['ClientRow']
export type ClientCreate = S['ClientCreate']
export type ClientDetail = S['ClientDetail']
export type Contact = S['ContactOut']
export type ContactCreate = S['ContactCreate']
export type Proposal = S['ProposalOut']
export type ProposalCreate = S['ProposalCreate']
export type ProposalPatch = S['ProposalPatch']
export type ProposalDetail = S['ProposalDetail']
export type ProposalVersion = S['VersionOut']
export type ProposalEvent = S['EventOut']
export type Conversion = S['ConversionOut']
export type Project = S['ProjectOut']
export type ProjectCreate = S['ProjectCreate']
export type Milestone = S['MilestoneOut']
export type Task = S['TaskOut']
export type TaskCreate = S['TaskCreate']
export type TaskHistory = S['HistoryOut']
export type BoardColumn = S['BoardColumn']
export type TimeEntry = S['TimeEntryOut']
export type CalendarItem = S['CalendarItem']
export type Platform = S['PlatformOut']
export type ServiceCategory = S['ServiceCategoryOut']
export type ExpenseCategory = S['ExpenseCategoryOut']
export type Tag = S['TagOut']
export type Currency = S['CurrencyOut']
export type ExchangeRate = S['ExchangeRateOut']
export type Activity = S['ActivityOut']
export type ActivityPage = S['ActivityPage']
export type Note = S['NoteOut']
export type Attachment = S['AttachmentOut']
export type Money = S['MoneyOut']
export type Invoice = S['InvoiceOut']
export type InvoiceItem = S['InvoiceItemOut']
export type Payment = S['PaymentOut']
export type PaymentCreate = S['PaymentCreate']
export type InvoiceCreate = S['InvoiceCreate']
export type InvoicePatch = S['InvoicePatch']
export type ExpenseCreate = S['ExpenseCreate']
export type Expense = S['ExpenseOut']
export type ProjectFinancials = S['ProjectFinancials']
export type RevenueSummary = S['RevenueSummary']
export type RevenueRow = S['RevenueRow']
export type Breakdown = S['Breakdown']
export type Integration = S['IntegrationOut']
export type Reminder = S['ReminderOut']
export type ChecklistItem = S['ChecklistItemOut']
export type Recurrence = S['Recurrence']
export type TimeReport = S['ReportOut']
export type TimeReportRow = S['ReportRow']
export type Backup = S['BackupOut']
export type AuditEntry = S['AuditOut']
export type TotpSetup = S['TotpSetupOut']
export type ReviewItem = S['PendingOut']
export type SyncLog = S['SyncLogOut']
export type ImportReport = S['ImportReport']
export type ProjectValues = S['ProjectValues']
export type Retention = S['Retention']
export type TaskRates = S['TaskRates']
export type HoursReport = S['HoursReport']
export type RevenuePerHour = S['RevenuePerHour']
export type Categories = S['Categories']
export type DashboardSummary = S['DashboardSummary']
export type ReportInfo = S['ReportInfo']
export type ReportTable = S['ReportTable']
export type SearchHit = S['SearchHit']
export type Session = S['SessionOut']
export type BusinessProfile = S['BusinessProfile']
export type User = S['UserOut']

export type EntityPath = 'leads' | 'clients' | 'proposals' | 'projects' | 'tasks' | 'invoices' | 'expenses'

export interface Paged<T> {
  items: T[]
  page: number
  page_size: number
  total: number
  total_pages: number
}

/** /auth/me returns settings as a loose map; these are the keys the backend defines. */
export interface Settings {
  base_currency: string
  timezone: string
  theme: 'light' | 'dark' | 'system'
  date_format: 'YYYY-MM-DD' | 'DD/MM/YYYY' | 'MM/DD/YYYY'
  week_start: 'monday' | 'sunday'
  proposal_ttl_days: number
  backup_encrypt: boolean
  auto_lock_minutes: number
}

export interface Me {
  user: User
  settings: Settings
}
