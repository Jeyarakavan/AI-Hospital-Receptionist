import { useState } from 'react'
import { Link, Outlet, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowUpRight, Phone, Siren } from 'lucide-react'
import { useGet } from '../../lib/data'
import { homeFor, useSession } from '../../lib/session'
import { SkipLink } from '../../ui/Shell'
import SlotPicker from '../../ui/SlotPicker'
import { Empty, Facts, Journey, Loaded, Logo, Page, Panel, buttonClass } from '../../ui/kit'

export const useHospital = () => useGet('public/hospital/', undefined, { staleTime: 300_000 })
const tel = (n) => `tel:${(n || '').replace(/\s/g, '')}`

export function SiteLayout() {
  const { user } = useSession()
  const hospital = useHospital().data?.hospital
  return (
    <div className="flex min-h-dvh flex-col">
      <SkipLink />
      <header className="on-plum bg-plum text-white">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-3">
          <Link to="/" className="mr-auto rounded"><Logo light name={hospital?.name} className="max-sm:text-base" /></Link>
          <nav aria-label="Main" className="flex items-center gap-1 font-bold">
            <Link to="/doctors" className="rounded px-2 py-2 hover:bg-white/15 sm:px-3">Doctors</Link>
            {user
              ? <Link to={homeFor(user)} className="whitespace-nowrap rounded-md bg-white px-3 py-2 text-plum sm:px-4 hover:bg-plum-soft">{user.role === 'patient' ? 'Your health' : 'Your work'}</Link>
              : <Link to="/sign-in" className="whitespace-nowrap rounded-md bg-white px-3 py-2 text-plum sm:px-4 hover:bg-plum-soft">Sign in</Link>}
          </nav>
        </div>
      </header>
      <main id="main" tabIndex={-1} className="flex-1 outline-none"><Outlet /></main>
      <footer className="on-plum mt-12 bg-plum-dark text-white">
        <div className="mx-auto grid max-w-6xl gap-6 px-4 py-8 sm:grid-cols-[2fr_1fr_1fr]">
          <div><Logo light name={hospital?.name} /><p className="mt-2 text-white/80">{hospital?.tagline}</p></div>
          <address className="not-italic">{hospital?.address}<br />{hospital?.phone && <a className="underline" href={tel(hospital.phone)}>{hospital.phone}</a>}<br />{hospital?.email && <a className="underline" href={`mailto:${hospital.email}`}>{hospital.email}</a>}</address>
          <p>Life in danger? Call <a className="font-bold underline" href={tel(hospital?.emergency_phone)}>{hospital?.emergency_phone}</a></p>
        </div>
      </footer>
    </div>
  )
}

const role = (d) => [...new Set([d.specialty, d.department_name])].join(', ')

const VISIT = [
  ['book', 'Book or walk in', 'Choose a time online, or come to reception with your NIC card and take a number.'],
  ['nurse', 'See a nurse', 'A nurse checks how urgent your problem is. The sickest people go first.'],
  ['doctor', 'See the doctor', 'Your doctor can order tests and medicines straight away.'],
  ['tests', 'Tests and medicines', 'The laboratory and pharmacy already have your details.'],
  ['home', 'Go home', 'Your advice and results are saved in your health record for the next visit.'],
]

export function Home() {
  const query = useHospital()
  return (
    <Loaded query={query}>
      {({ hospital, departments, announcements }) => (
        <>
          <section className="on-plum bg-plum pb-14 text-white">
            <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pt-10 md:grid-cols-[1fr_1.05fr] md:pt-16">
              <div>
                <h1 className="text-[2.6rem] leading-[1.05] sm:text-6xl">Find your way to the right doctor</h1>
                <p className="mt-5 max-w-[46ch] text-lg text-white/85">Book a time, follow your place in the queue, and read your results from your phone.</p>
                <div className="mt-7 flex flex-wrap gap-3">
                  <Link to="/doctors" className="inline-flex min-h-12 items-center rounded-md bg-lagoon-bright px-6 text-lg font-bold text-ink hover:bg-white">Book a doctor</Link>
                  <Link to="/sign-up" className="inline-flex min-h-12 items-center rounded-md border border-white/60 px-6 text-lg font-bold hover:bg-white/15">Create an account</Link>
                </div>
              </div>
              <Signboard departments={departments} hospital={hospital} />
            </div>
          </section>
          <div className="mx-auto max-w-6xl space-y-12 px-4 pt-10">
            {announcements.length > 0 && (
              <section aria-label="News" className="grid gap-4 md:grid-cols-2">
                {announcements.map((a) => <div key={a.id} className="border-l-[6px] border-lagoon bg-white px-5 py-4"><h2>{a.title}</h2><p className="mt-1">{a.body}</p></div>)}
              </section>
            )}
            <section>
              <h2 className="text-3xl">What happens when you visit</h2>
              <ol className="mt-6 grid gap-y-0 md:grid-cols-5">
                {VISIT.map(([key, title, text], i) => (
                  <li key={key} className="relative pb-6 pl-10 md:pl-0 md:pr-5 md:pt-10">
                    {i < VISIT.length - 1 && <span aria-hidden className="absolute left-[9px] top-3 h-full w-1.5 bg-lagoon md:left-3 md:top-[9px] md:h-1.5 md:w-full" />}
                    <span aria-hidden className="absolute left-0 top-0.5 size-6 rounded-full border-[6px] border-lagoon bg-white" />
                    <h3>{title}</h3><p className="mt-1 text-muted">{text}</p>
                  </li>
                ))}
              </ol>
            </section>
          </div>
        </>
      )}
    </Loaded>
  )
}

/** The hospital's own directory sign: real departments, real locations, one line to follow. */
function Signboard({ departments, hospital }) {
  return (
    <div className="relative rounded-xl bg-white text-ink">
      <ul aria-label="Departments" className="relative">
        <svg aria-hidden className="absolute bottom-9 left-[30px] top-9 h-[calc(100%-4.5rem)] w-1.5" viewBox="0 0 6 100" preserveAspectRatio="none">
          <path className="draw" pathLength="1" d="M3 0V100" stroke="#5CC8E0" strokeWidth="6" />
        </svg>
        {departments.map((d) => (
          <li key={d.id} className="border-b border-line">
            <Link to={d.is_emergency ? tel(hospital.emergency_phone) : `/doctors?department=${d.id}`} reloadDocument={d.is_emergency}
              className="group relative flex items-center gap-4 rounded-xl px-5 py-4 hover:bg-lagoon-soft">
              <span aria-hidden className={`z-1 size-[26px] shrink-0 rounded-full border-[7px] bg-white ${d.is_emergency ? 'border-red' : 'border-lagoon'}`} />
              <span className="min-w-0 flex-1">
                <b className="font-display text-xl font-extrabold">{d.name}</b>
                <span className="block text-muted">{d.location}</span>
              </span>
              {d.is_emergency
                ? <span className="flex items-center gap-1.5 font-bold text-red"><Siren className="size-5" aria-hidden />Call {hospital.emergency_phone}</span>
                : <ArrowUpRight className="size-6 text-lagoon" aria-hidden />}
            </Link>
          </li>
        ))}
      </ul>
      <p className="flex items-center gap-2 px-5 py-3.5 text-muted"><Phone className="size-4" aria-hidden />Not sure where to go? <a className="font-bold text-plum underline" href={tel(hospital.phone)}>Call {hospital.phone}</a></p>
    </div>
  )
}

export function Doctors() {
  const query = useHospital()
  const [params, setParams] = useSearchParams()
  const department = params.get('department') || ''
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <Page title="Our doctors" intro="Choose a doctor to see their free times.">
        <Loaded query={query}>
          {({ departments, doctors }) => {
            const rows = doctors.filter((d) => !department || String(d.department) === department)
            return (
              <>
                <div className="max-w-xs">
                  <label htmlFor="department" className="mb-1 block font-bold">Department</label>
                  <select id="department" className="control" value={department} onChange={(e) => setParams(e.target.value ? { department: e.target.value } : {})}>
                    <option value="">All departments</option>
                    {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </div>
                <Panel flush>
                  {rows.length ? (
                    <ul className="divide-y divide-line">
                      {rows.map((d) => (
                        <li key={d.id} className="flex flex-wrap items-center gap-x-8 gap-y-3 p-5">
                          <div className="min-w-56 flex-1">
                            <h2>{d.name}</h2>
                            <p>{role(d)}</p>
                            {d.languages && <p className="text-muted">Speaks {d.languages}</p>}
                          </div>
                          {d.online ? <Link className={buttonClass()} to={`/doctors/${d.id}`}>See free times<span className="sr-only"> for {d.name}</span></Link>
                            : <p className="w-40 text-muted">Sees emergency patients. No booking needed.</p>}
                        </li>
                      ))}
                    </ul>
                  ) : <Empty>No doctors are listed here yet. Call the hospital to ask.</Empty>}
                </Panel>
              </>
            )
          }}
        </Loaded>
      </Page>
    </div>
  )
}

export function Doctor() {
  const { id } = useParams()
  const query = useHospital()
  const navigate = useNavigate()
  const [start, setStart] = useState('')
  return (
    <div className="mx-auto max-w-3xl px-4 py-8">
      <Loaded query={query}>
        {({ doctors, hospital }) => {
          const d = doctors.find((x) => String(x.id) === id)
          if (!d) return <Empty action={<Link to="/doctors" className={buttonClass()}>See all doctors</Link>}>This doctor is not listed.</Empty>
          return (
            <Page title={d.name} intro={role(d)}>
              <Panel>
                {d.bio && <p className="mb-4">{d.bio}</p>}
                <Facts items={[['Qualifications', d.qualifications], ['Languages', d.languages]]} />
              </Panel>
              {d.online ? (
                <Panel title="Choose a time">
                  <SlotPicker doctor={d.id} value={start} maxDays={hospital.booking_days_ahead}
                    onChange={(s) => { setStart(s); navigate(`/portal/book?${new URLSearchParams({ doctor: d.id, start: s })}`) }} />
                </Panel>
              ) : <Panel><p>This doctor cannot be booked online. Call {hospital.phone}.</p></Panel>}
            </Page>
          )
        }}
      </Loaded>
    </div>
  )
}

export const visitSteps = [['waiting', 'Arrived'], ['triaged', 'Seen by nurse'], ['in_progress', 'With doctor'], ['finished', 'Done']]
export const VisitLine = ({ status, light }) => (
  <Journey light={light} current={status} steps={status === 'admitted' ? [...visitSteps.slice(0, 3), ['admitted', 'On the ward'], visitSteps[3]] : visitSteps} />
)
