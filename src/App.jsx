import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useSession } from './lib/session'
import { Alert, Button } from './ui/kit'
import { Account, NotFound, Notifications } from './pages/Shared'
import { Doctor, Doctors, Home, SiteLayout } from './pages/public/Site'
import { FirstPassword, Forgot, Reset, SignIn, SignUp } from './pages/public/Auth'
import {
  PortalAppointments, Ask, PortalBills, PortalBook, PortalDetails, PortalHome, PortalLayout, PortalMedicines, PortalRecord, PortalResults,
} from './pages/portal/Portal'

// Patients never download the staff application.
const StaffApp = lazy(() => import('./pages/staff/StaffApp'))
const Wait = () => <p className="p-8 text-muted" role="status">Loading</p>

function Guard({ patient }) {
  const { user } = useSession()
  const { pathname, search } = useLocation()
  if (!user) return <Navigate to={`/sign-in?next=${encodeURIComponent(pathname + search)}`} replace />
  if (user.must_change_password) return <FirstPassword />
  if ((user.role === 'patient') !== !!patient) return <Navigate to={patient ? '/staff' : '/portal'} replace />
  return <Outlet />
}

export default function App() {
  const { loading, error, reload } = useSession()
  if (loading) return <Wait />
  if (error)
    return <div className="mx-auto max-w-lg p-8"><Alert tone="bad" title="The hospital system did not answer" action={<Button small look="secondary" onClick={reload}>Try again</Button>}>{error.message}</Alert></div>
  return (
    <Routes>
      <Route element={<SiteLayout />}>
        <Route index element={<Home />} />
        <Route path="doctors" element={<Doctors />} />
        <Route path="doctors/:id" element={<Doctor />} />
        <Route path="sign-in" element={<SignIn />} />
        <Route path="sign-up" element={<SignUp />} />
        <Route path="forgot-password" element={<Forgot />} />
        <Route path="reset-password" element={<Reset />} />
        <Route path="*" element={<div className="mx-auto max-w-3xl px-4 py-10"><NotFound /></div>} />
      </Route>
      <Route element={<Guard patient />}>
        <Route path="portal" element={<PortalLayout />}>
          <Route index element={<PortalHome />} />
          <Route path="appointments" element={<PortalAppointments />} />
          <Route path="book" element={<PortalBook />} />
          <Route path="results" element={<PortalResults />} />
          <Route path="medicines" element={<PortalMedicines />} />
          <Route path="record" element={<PortalRecord />} />
          <Route path="ask" element={<Ask />} />
          <Route path="bills" element={<PortalBills />} />
          <Route path="details" element={<PortalDetails />} />
          <Route path="notifications" element={<Notifications />} />
          <Route path="account" element={<Account />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
      <Route element={<Guard />}>
        <Route path="staff/*" element={<Suspense fallback={<Wait />}><StaffApp /></Suspense>} />
      </Route>
    </Routes>
  )
}
