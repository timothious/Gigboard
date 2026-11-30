import type { ReactNode } from 'react'
import { Card } from '@/components'

export const AuthLayout = ({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) => (
  <main className="grid min-h-screen place-items-center p-4">
    <Card className="w-full max-w-sm p-6">
      <p className="text-lg font-bold text-primary">Gigboard</p>
      <h1 className="mt-4 text-xl font-semibold">{title}</h1>
      <p className="mb-5 text-sm text-muted-foreground">{subtitle}</p>
      {children}
    </Card>
  </main>
)
