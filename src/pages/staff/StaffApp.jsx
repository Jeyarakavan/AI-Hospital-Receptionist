import { Link, Route, Routes } from 'react-router-dom'
import { useSession } from '../../lib/session'
import Shell from '../../ui/Shell'
import { Alert, Loaded, Page, Panel } from '../../ui/kit'
import { useGet } from '../../lib/data'
import { dateTime } from '../../lib/format'
import { useHospital } from '../public/Site'
import { Account, NotFound, Notifications } from '../Shared'
import { allowed, pagesFor } from './nav'
import { Patients, PatientPage } from './Patients'
import { Appointments, ClinicTimes, PortalRequests, Queue } from './FrontDesk'
import Visit from './Visit'
import Wards from './Wards'
import Lab from './Lab'
import { Pharmacy, Stock } from './Pharmacy'
import { Bill, Bills } from './Billing'
import { Activity, News, People, Reports, Setup } from './Admin'
import Messages from './Messages'
import Requests from './Requests'

function Today() {
  const query = useGet('dashboard/', undefined, { refetchInterval: 30_000 })
  const { user } = useSession()
  return (
    <Page title="Today" intro={`Work waiting for you, ${user.display_name}.`}>
      <Loaded query={query}>
        {(d) => (
          <>
            {!d.tiles.length && <Alert tone="info" title="This hospital does not charge patients">There is no cashier work. An administrator can change your role.</Alert>}
            <ul className={d.tiles.length ? 'panel divide-y divide-line' : 'hidden'}>
              {d.tiles.map((t) => (
                <li key={t.label}>
                  <Link to={t.link} className={`flex items-center gap-5 px-5 py-4 hover:bg-plum-soft ${t.urgent ? 'bg-red-soft text-red' : ''}`}>
                    <b className="min-w-16 whitespace-nowrap font-display text-3xl font-extrabold tabular-nums">{t.value}</b><span className="text-lg">{t.label}</span>
                  </Link>
                </li>
              ))}
            </ul>
            {d.announcements.length > 0 && (
              <Panel title="News">
                <ul className="space-y-4">{d.announcements.map((a) => <li key={a.id}><h3>{a.title}</h3><p className="max-w-[70ch]">{a.body}</p><p className="text-sm text-muted">{dateTime(a.created_at)}</p></li>)}</ul>
              </Panel>
            )}
          </>
        )}
      </Loaded>
    </Page>
  )
}

const SCREENS = {
  '': <Today />, queue: <Queue />, appointments: <Appointments />, patients: <Patients />, wards: <Wards />, lab: <Lab />, pharmacy: <Pharmacy />,
  stock: <Stock />, billing: <Bills />, 'portal-requests': <PortalRequests />, 'clinic-times': <ClinicTimes />, people: <People />, setup: <Setup />,
  news: <News />, reports: <Reports />, activity: <Activity />, requests: <Requests />,
}

export default function StaffApp() {
  const { user } = useSession()
  const hospital = useHospital().data?.hospital
  const only = (path, screen) => (allowed(path, user.role, hospital) ? screen : <Alert tone="warn" title="Your role does not open this page">Ask an administrator if you need it.</Alert>)
  return (
    <Routes>
      <Route element={<Shell nav={pagesFor(user.role, hospital)} base="/staff" messages name={hospital?.name} />}>
        {Object.entries(SCREENS).map(([path, screen]) => <Route key={path} path={path} element={only(path, screen)} />)}
        <Route path="patients/:id" element={only('patients', <PatientPage />)} />
        <Route path="visits/:id" element={['doctor', 'nurse'].includes(user.role) ? <Visit /> : only('none')} />
        <Route path="billing/:id" element={only('billing', <Bill />)} />
        <Route path="messages" element={<Messages />} />
        <Route path="notifications" element={<Notifications />} />
        <Route path="account" element={<Account />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
