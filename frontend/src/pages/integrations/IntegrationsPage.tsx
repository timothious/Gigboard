import { useEffect } from 'react'
import { useSearchParams } from 'react-router'
import { ErrorState, PageHeader, PageSkeleton } from '@/components'
import { toast } from '@/lib'
import { useIntegrations } from './api'
import { IntegrationCard } from './components'

export function IntegrationsPage() {
  const [search, setSearch] = useSearchParams()
  const integrations = useIntegrations()

  // Google sends the browser back here after consent, with ?connected=gmail or ?error=...
  useEffect(() => {
    const connected = search.get('connected')
    const error = search.get('error')
    if (!connected && !error) return
    if (connected) toast.success('Connected')
    else toast.error(error === 'access_denied' ? 'Access was not granted.' : 'The sign-in link expired. Try again.')
    setSearch({}, { replace: true })
  }, [search, setSearch])

  return (
    <>
      <PageHeader title="Integrations" description="Optional. Everything works without them; imported items wait in the review inbox until you accept them." />
      {integrations.isPending && <PageSkeleton />}
      {integrations.isError && <ErrorState message={integrations.error.message} onRetry={() => void integrations.refetch()} />}
      <div className="grid gap-4">{integrations.data?.map((i) => <IntegrationCard key={i.id} integration={i} />)}</div>
    </>
  )
}
