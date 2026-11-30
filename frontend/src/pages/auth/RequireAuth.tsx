import { Navigate, Outlet } from 'react-router'
import { PageSkeleton } from '@/components'
import { useMe } from '@/lib'

export function RequireAuth() {
  const me = useMe()
  if (me.isPending) return <div className="p-8"><PageSkeleton /></div>
  return me.data ? <Outlet /> : <Navigate to="/login" replace />
}
