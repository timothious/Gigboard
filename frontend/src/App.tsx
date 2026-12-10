import type { ComponentType } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { createBrowserRouter, type RouteObject } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { AppShell, EmptyState, ErrorState, Toaster } from '@/components'
import { queryClient } from '@/lib'
import { LoginPage, RequireAuth, SetupPage } from '@/pages/auth'

/** A route whose page module is only downloaded when first visited. */
const page = (path: string, load: () => Promise<Record<string, ComponentType>>, name: string): RouteObject => ({
  path,
  lazy: async () => ({ Component: (await load())[name] }),
})

const router = createBrowserRouter([
  {
    errorElement: <ErrorState message="Something went wrong. Reload the page to continue." onRetry={() => location.reload()} />,
    children: [
      { path: '/login', element: <LoginPage /> },
      { path: '/setup', element: <SetupPage /> },
      {
        element: <RequireAuth />,
        children: [
          {
            element: <AppShell />,
            children: [
              { index: true, lazy: async () => ({ Component: (await import('@/pages/overview')).OverviewPage }) },
              page('leads', () => import('@/pages/leads'), 'LeadsPage'),
              page('leads/:id', () => import('@/pages/leads'), 'LeadDetailPage'),
              page('clients', () => import('@/pages/clients'), 'ClientsPage'),
              page('clients/:id', () => import('@/pages/clients'), 'ClientDetailPage'),
              page('proposals', () => import('@/pages/proposals'), 'ProposalsPage'),
              page('proposals/:id', () => import('@/pages/proposals'), 'ProposalDetailPage'),
              page('my-tasks', () => import('@/pages/tasks'), 'MyTasksPage'),
              page('time', () => import('@/pages/time'), 'TimeReportsPage'),
              page('calendar', () => import('@/pages/calendar'), 'CalendarPage'),
              page('projects', () => import('@/pages/projects'), 'ProjectsPage'),
              page('projects/:id', () => import('@/pages/projects'), 'ProjectDetailPage'),
              page('invoices', () => import('@/pages/invoices'), 'InvoicesPage'),
              page('invoices/:id', () => import('@/pages/invoices'), 'InvoiceDetailPage'),
              page('payments', () => import('@/pages/payments'), 'PaymentsPage'),
              page('expenses', () => import('@/pages/expenses'), 'ExpensesPage'),
              page('revenue', () => import('@/pages/revenue'), 'RevenuePage'),
              page('analytics', () => import('@/pages/analytics'), 'AnalyticsPage'),
              page('reports', () => import('@/pages/reports'), 'ReportsPage'),
              page('review-inbox', () => import('@/pages/review'), 'ReviewInboxPage'),
              page('integrations', () => import('@/pages/integrations'), 'IntegrationsPage'),
              page('import', () => import('@/pages/import'), 'ImportPage'),
              page('activity', () => import('@/pages/activity'), 'ActivityPage'),
              page('settings', () => import('@/pages/settings'), 'SettingsPage'),
              { path: '*', element: <EmptyState title="Page not found" /> },
            ],
          },
        ],
      },
    ],
  },
])

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster />
    </QueryClientProvider>
  )
}
