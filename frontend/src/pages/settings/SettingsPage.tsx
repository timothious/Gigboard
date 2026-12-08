import { useSearchParams } from 'react-router'
import { PageHeader, PageSkeleton, TabPanel, Tabs } from '@/components'
import { useSettings } from '@/lib'
import { BusinessProfileTab, CurrenciesTab, DataTab, GeneralTab, ReferenceTab, SecurityTab } from './components'

const TABS = [
  { id: 'general', label: 'General' },
  { id: 'business', label: 'Business profile' },
  { id: 'currencies', label: 'Currencies & rates' },
  { id: 'reference', label: 'Platforms & categories' },
  { id: 'security', label: 'Security' },
  { id: 'data', label: 'Data & backups' },
]

export function SettingsPage() {
  const [search, setSearch] = useSearchParams()
  const tab = search.get('tab') ?? 'general'
  const settings = useSettings()
  if (!settings) return <PageSkeleton />
  return (
    <>
      <PageHeader title="Settings" />
      <Tabs tabs={TABS} value={tab} onChange={(t) => setSearch({ tab: t }, { replace: true })} />
      <TabPanel id="general" value={tab}><GeneralTab settings={settings} /></TabPanel>
      <TabPanel id="business" value={tab}><BusinessProfileTab /></TabPanel>
      <TabPanel id="currencies" value={tab}><CurrenciesTab /></TabPanel>
      <TabPanel id="reference" value={tab}><ReferenceTab /></TabPanel>
      <TabPanel id="security" value={tab}><SecurityTab /></TabPanel>
      <TabPanel id="data" value={tab}><DataTab /></TabPanel>
    </>
  )
}
