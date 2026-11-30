import { ReferenceList } from './ReferenceList'

const KINDS = ['marketplace', 'social', 'direct', 'email', 'other']

export const ReferenceTab = () => (
  <div className="grid gap-8 lg:grid-cols-2">
    <ReferenceList title="Platforms" path="/platforms" toggleActive fields={[{ name: 'code', label: 'Code' }, { name: 'name', label: 'Name' }, { name: 'kind', label: 'Kind', options: KINDS }]} />
    <ReferenceList title="Service categories" path="/service-categories" toggleActive fields={[{ name: 'name', label: 'Name' }]} />
    <ReferenceList title="Expense categories" path="/expense-categories" toggleActive fields={[{ name: 'name', label: 'Name' }]} />
    <ReferenceList title="Tags" path="/tags" fields={[{ name: 'name', label: 'Name' }, { name: 'color', label: 'Colour', type: 'color' }]} />
  </div>
)
