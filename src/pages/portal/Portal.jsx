import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { CalendarDays, FileText, FlaskConical, House, MessageCircle, Pill, Receipt, UserRound } from 'lucide-react'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { date, dateTime, longDate, money, patientNo, phn, range, time } from '../../lib/format'
import { useSession } from '../../lib/session'
import { useActions } from '../../ui/actions'
import { Field, Form } from '../../ui/form'
import { Alert, Button, Dialog, Empty, Facts, Loaded, Page, Panel, Table, Tabs, Tag, buttonClass } from '../../ui/kit'
import Shell from '../../ui/Shell'
import SlotPicker from '../../ui/SlotPicker'
import { VisitLine, useHospital } from '../public/Site'

const NAV = [
  ['', 'Home', House], ['appointments', 'Appointments', CalendarDays], ['results', 'Test results', FlaskConical],
  ['medicines', 'Medicines', Pill], ['record', 'Health record', FileText], ['ask', 'Ask the assistant', MessageCircle, 'ai_enabled'], ['bills', 'Bills', Receipt, 'billing_enabled'], ['details', 'Your details', UserRound],
]

export function PortalLayout() {
  const hospital = useHospital().data?.hospital
  const { user, reload } = useSession()
  if (user.portal_pending)
    return (
      <div className="mx-auto max-w-xl px-4 py-12">
        <Alert tone="info" title="One more step: show us your NIC card">
          <p>The hospital already has a record with these details. To protect it, bring your NIC card to reception. They will connect it to this account.</p>
          <p className="mt-2">You can still book by phone: {hospital?.phone}</p>
        </Alert>
        <div className="mt-4 flex gap-2"><Button look="secondary" onClick={reload}>I have shown my card</Button><SignOut /></div>
      </div>
    )
  return <Shell nav={NAV.filter(([, , , needs]) => !needs || hospital?.[needs])} base="/portal" name={hospital?.name} />
}
const SignOut = () => {
  const { signOut } = useSession()
  return <Button look="quiet" onClick={signOut}>Sign out</Button>
}

export function PortalHome() {
  const overview = useGet('portal/overview/', undefined, { refetchInterval: 30_000 })
  const { billing_enabled: billing, currency } = useHospital().data?.hospital || {}
  return (
    <Loaded query={overview}>
      {(o) => (
        <Page title={`Hello, ${o.name.split(' ')[0]}`}>
          {!o.id_checked && <Alert tone="info" title="Show us your NIC card once">At your first visit, reception checks your card. Then your results, medicines and health record open here. You can book now.</Alert>}
          {o.current_visit && (
            <section className="on-plum rounded-lg bg-plum p-5 text-white" aria-live="polite">
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div>
                  <h2>{o.current_visit.status_label}</h2>
                  <p className="text-white/85">{o.current_visit.department}{o.current_visit.ahead != null && (o.current_visit.ahead === 0 ? '. Nobody arrived before you.' : `. ${o.current_visit.ahead} arrived before you.`)}</p>
                </div>
                <p className="text-right">Your number<b className="block font-display text-5xl leading-none">{o.current_visit.token}</b></p>
              </div>
              <div className="mt-6"><VisitLine light status={o.current_visit.status} /></div>
              {o.current_visit.ahead != null && <p className="mt-4 text-sm text-white/85">People who are very ill are seen first, so the order can change.</p>}
            </section>
          )}
          <Panel title="Next appointment">
            {o.next_appointment ? (
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <p className="font-display text-2xl font-extrabold">{longDate(o.next_appointment.start)}, {time(o.next_appointment.start)}</p>
                  <p>{o.next_appointment.doctor_name}, {o.next_appointment.department_name}</p>
                  <p className="text-muted">{o.next_appointment.location}</p>
                </div>
                <Link className={buttonClass('secondary')} to="/portal/appointments">Change or cancel</Link>
              </div>
            ) : <div className="flex flex-wrap items-center justify-between gap-3"><p>You have no appointment booked.</p><Link className={buttonClass()} to="/portal/book">Book a doctor</Link></div>}
          </Panel>
          <div className="grid gap-5 sm:grid-cols-2">
            <Panel title="Test results"><p>{o.recent_results ? `${o.recent_results} released in the last 30 days.` : 'Nothing new in the last 30 days.'}</p><Link className="mt-2 inline-block font-bold text-plum underline" to="/portal/results">Read your results</Link></Panel>
            {!billing && <Panel title="Medicines"><p>How and when to take what your doctor prescribed.</p><Link className="mt-2 inline-block font-bold text-plum underline" to="/portal/medicines">See your medicines</Link></Panel>}
            {billing && <Panel title="To pay"><p className="tabular-nums">{money(o.to_pay, currency)}</p><Link className="mt-2 inline-block font-bold text-plum underline" to="/portal/bills">See your bills</Link></Panel>}
          </div>
          <p className="text-muted">Your health record is kept under <b className="text-ink">{patientNo(o)}</b>. Bring your card each time you come.</p>
        </Page>
      )}
    </Loaded>
  )
}

const TONE = { booked: 'info', arrived: 'info', fulfilled: 'good', cancelled: 'neutral', noshow: 'warn' }

export function PortalAppointments() {
  const query = useGet('portal/appointments/')
  const { run, ask } = useActions()
  const [moving, setMoving] = useState(null)
  const days = useHospital().data?.hospital.booking_days_ahead
  const cancel = async (a) => {
    if (await ask({ title: 'Cancel this appointment?', text: `${longDate(a.start)} at ${time(a.start)} with ${a.doctor_name}. Someone else can then use this time.`, submit: 'Cancel appointment', look: 'danger' }))
      run(() => api.post(`portal/appointments/${a.id}/cancel/`), { done: 'Appointment cancelled' })
  }
  return (
    <Page title="Appointments" actions={<Link className={buttonClass()} to="/portal/book">Book a doctor</Link>}>
      <Panel flush>
        <Loaded query={query}>
          {(rows) => (
            <Table rows={rows} empty="You have not booked anything yet." caption="Your appointments" columns={[
              ['When', (a) => <b>{shortWhen(a.start)}</b>],
              ['Doctor', (a) => <>{a.doctor_name}<span className="block text-sm text-muted">{a.department_name}, {a.location}</span></>],
              ['Reason', (a) => a.reason],
              ['Status', (a) => <Tag tone={TONE[a.status]}>{a.status_label}</Tag>],
              ['', (a) => a.can_change && <span className="flex flex-wrap gap-2"><Button small look="secondary" onClick={() => setMoving(a)}>Move</Button><Button small look="danger" onClick={() => cancel(a)}>Cancel</Button></span>],
            ]} />
          )}
        </Loaded>
      </Panel>
      {moving && <MoveDialog a={moving} days={days} onClose={() => setMoving(null)} />}
    </Page>
  )
}
const shortWhen = (iso) => `${date(iso)}, ${time(iso)}`

function MoveDialog({ a, days, onClose }) {
  const { run } = useActions()
  const [start, setStart] = useState('')
  return (
    <Dialog wide title={`Move your appointment with ${a.doctor_name}`} onClose={onClose}>
      <SlotPicker doctor={a.doctor} value={start} onChange={setStart} maxDays={days} />
      <Button className="mt-5" disabled={!start} onClick={async () => (await run(() => api.post(`portal/appointments/${a.id}/move/`, { start }), { done: 'Appointment moved' })) && onClose()}>
        {start ? `Move to ${shortWhen(start)}` : 'Choose a new time'}
      </Button>
    </Dialog>
  )
}

export function PortalBook() {
  const [params] = useSearchParams()
  const [doctor, setDoctor] = useState(params.get('doctor') || '')
  const [start, setStart] = useState(params.get('start') || '')
  const { run } = useActions()
  const navigate = useNavigate()
  const query = useHospital()
  return (
    <Page title="Book a doctor">
      <Loaded query={query}>
        {({ doctors, hospital }) => (
          <div className="max-w-3xl space-y-5">
            <Panel title="Doctor and time">
              <div className="space-y-5">
                <Field field={{ label: 'Doctor', type: 'select', required: true, options: choices(doctors.filter((d) => d.online), (d) => `${d.name}, ${d.specialty}`) }} value={doctor} onChange={(v) => { setDoctor(v); setStart('') }} />
                {doctor && <SlotPicker key={doctor} doctor={doctor} value={start} onChange={setStart} maxDays={hospital.booking_days_ahead} />}
              </div>
            </Panel>
            {start && (
              <Panel title={`${longDate(start)} at ${time(start)}`}>
                <Form submit="Book this time" fields={[{ name: 'reason', label: 'What do you need help with?', required: true, maxLength: 255, hint: 'A few words is enough, such as "cough for two weeks".' }]}
                  onSubmit={async (v) => { if (await run(() => api.post('portal/appointments/', { ...v, doctor, start }), { done: 'Appointment booked', quiet: true })) navigate('/portal') }} />
              </Panel>
            )}
          </div>
        )}
      </Loaded>
    </Page>
  )
}

const FLAG = { low: ['warn', 'Below the usual range'], high: ['warn', 'Above the usual range'], critical: ['bad', 'Far outside the usual range'] }

export function PortalResults() {
  const query = useGet('portal/results/')
  return (
    <Page title="Test results" intro="Results appear here after the laboratory has checked them. A value outside the usual range is not always a problem. Ask your doctor what it means for you.">
      <Loaded query={query}>
        {(rows) => rows.length ? rows.map((o) => (
          <Panel key={o.id} title={o.test} flush actions={<span className="text-sm text-muted">{date(o.released_at)}, ordered by {o.ordered_by}</span>}>
            <Table caption={o.test} rows={o.results} empty="" columns={[
              ['Measured', (r) => r.name],
              ['Your result', (r) => <b className="whitespace-pre-wrap">{r.value} {r.unit}</b>],
              ['Usual range', (r) => (range(r) ? `${range(r)} ${r.unit}` : 'Not a number')],
              ['Meaning', (r) => (FLAG[r.flag] ? <Tag tone={FLAG[r.flag][0]}>{FLAG[r.flag][1]}</Tag> : range(r) ? 'In the usual range' : '')],
            ]} />
            {o.comment && <p className="border-t border-line p-4"><b>Comment:</b> {o.comment}</p>}
          </Panel>
        )) : <Panel><p className="text-muted">No results yet.</p></Panel>}
      </Loaded>
    </Page>
  )
}

export function PortalMedicines() {
  const query = useGet('portal/medicines/')
  const [tab, setTab] = useState('now')
  return (
    <Page title="Medicines" intro="Take medicines only as written here. Ask the pharmacist if anything is unclear.">
      <Tabs label="Which medicines" value={tab} onChange={setTab} tabs={[['now', 'Current'], ['past', 'Past']]} />
      <Panel flush>
        <Loaded query={query}>
          {(rows) => (
            <Table rows={rows.filter((m) => m.current === (tab === 'now'))} empty={tab === 'now' ? 'You have no current medicines from this hospital.' : 'Nothing here yet.'} caption="Medicines" columns={[
              ['Medicine', (m) => <b>{m.name}</b>],
              ['How to take it', (m) => <>{m.dose}, {m.frequency.toLowerCase()}, {m.route.toLowerCase()}, for {m.days} days{m.instructions && <span className="block text-muted">{m.instructions}</span>}</>],
              ['Prescribed', (m) => <>{date(m.prescribed_at)}<span className="block text-sm text-muted">{m.prescriber}</span></>],
              ['', (m) => m.stopped ? <Tag>Stopped</Tag> : m.collected ? <Tag tone="good">Collected</Tag> : m.current && <Tag tone="warn">Collect from pharmacy</Tag>],
            ]} />
          )}
        </Loaded>
      </Panel>
    </Page>
  )
}

export function PortalRecord() {
  const query = useGet('portal/record/')
  return (
    <Page title="Health record" actions={<Button look="secondary" onClick={() => window.print()}>Print</Button>}>
      <Loaded query={query}>
        {(r) => (
          <>
            <Panel title="Important to know">
              <Facts items={[
                ['NIC', r.nic || 'Not recorded'], ['Hospital number', phn(r.phn)], ['Blood group', r.blood_group || 'Not recorded'],
                ['Allergies', r.allergies.length ? r.allergies.map((a) => `${a.substance}${a.reaction ? ` (${a.reaction.toLowerCase()})` : ''}`).join(', ') : r.allergy_status === 'none' ? 'No known allergies' : 'Not asked yet. Tell the nurse at your next visit.'],
                ['Long-term conditions', r.conditions.map((c) => c.name).join(', ') || 'None recorded'],
              ]} />
            </Panel>
            <Panel title="Past visits" flush>
              {r.visits.length ? <ul className="divide-y divide-line">{r.visits.map((v) => (
                <li key={v.id} className="space-y-1 p-4">
                  <h3>{date(v.date)}, {v.department}</h3>
                  <p>{v.reason}{v.doctor && `, seen by ${v.doctor}`}</p>
                  {v.diagnoses.length > 0 && <p><b>Diagnosis:</b> {v.diagnoses.map((d) => d.name + (d.certainty === 'provisional' ? ' (not certain yet)' : '')).join(', ')}</p>}
                  {v.advice && <p className="max-w-[70ch] whitespace-pre-wrap"><b>Advice:</b> {v.advice}</p>}
                  {v.follow_up_on && <p><b>Come back on:</b> {date(v.follow_up_on)}</p>}
                </li>
              ))}</ul> : <Empty>Your finished visits will appear here.</Empty>}
            </Panel>
          </>
        )}
      </Loaded>
    </Page>
  )
}

export function PortalBills() {
  const query = useGet('portal/bills/')
  const currency = useHospital().data?.hospital.currency
  return (
    <Page title="Bills" intro="Pay at the cashier's desk by cash, card or bank transfer.">
      <Loaded query={query}>
        {(rows) => rows.length ? rows.map((b) => (
          <Panel key={b.id} title={b.number} actions={Number(b.balance) > 0 ? <Tag tone="warn">{money(b.balance, currency)} to pay</Tag> : <Tag tone="good">Paid</Tag>}>
            <p className="mb-3 text-muted">{dateTime(b.date)}, {b.department}{b.status === 'open' && '. More charges may be added.'}</p>
            <dl className="space-y-1">{b.lines.map((l) => <div key={l.id} className="flex justify-between gap-4"><dt>{l.description}{l.quantity > 1 && ` × ${l.quantity}`}</dt><dd className="tabular-nums">{money(l.amount, currency)}</dd></div>)}
              <div className="flex justify-between border-t border-line pt-2 font-bold"><dt>Total</dt><dd className="tabular-nums">{money(b.total, currency)}</dd></div>
              <div className="flex justify-between"><dt>Paid</dt><dd className="tabular-nums">{money(b.paid, currency)}</dd></div>
            </dl>
          </Panel>
        )) : <Panel><p className="text-muted">You have no bills.</p></Panel>}
      </Loaded>
    </Page>
  )
}

export function PortalDetails() {
  const query = useGet('portal/details/')
  const { run } = useActions()
  return (
    <Page title="Your details">
      <Loaded query={query}>
        {(d) => (
          <>
            <Panel title="Checked by the hospital">
              <Facts items={[['Name', d.full_name], ['Date of birth', date(d.date_of_birth)], ['NIC', d.nic || 'Not recorded'], ['Hospital number', phn(d.phn)]]} />
              <p className="mt-3 text-muted">Is something wrong? Bring your ID to reception to correct it.</p>
            </Panel>
            <Panel title="How we reach you">
              <div className="max-w-2xl">
                <Form initial={d} submit="Save details"
                  fields={[
                    { name: 'phone', label: 'Phone', type: 'tel', required: true, maxLength: 20 }, { name: 'address', label: 'Address', maxLength: 255 },
                    { heading: 'Who should we call in an emergency?' },
                    { name: 'emergency_contact_name', label: 'Name', maxLength: 150 }, { name: 'emergency_contact_relation', label: 'Relationship', half: true, maxLength: 50 },
                    { name: 'emergency_contact_phone', label: 'Phone', type: 'tel', half: true, maxLength: 20 },
                  ]}
                  onSubmit={(v) => run(() => api.patch('portal/details/', v), { done: 'Details saved', quiet: true })} />
              </div>
            </Panel>
          </>
        )}
      </Loaded>
    </Page>
  )
}

/** A plain front for the agents in backend/ai_agents. Only shown when the hospital turns them on. */
export function Ask() {
  const [turns, setTurns] = useState([])
  const end = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [turns])
  return (
    <Page title="Ask the assistant" intro="An automatic assistant, not a doctor. It can book or cancel an appointment, or pass a message to staff.">
      <Panel>
        <ul className="space-y-3" aria-live="polite">
          {turns.map((t, i) => <li key={i} className={`max-w-[60ch] whitespace-pre-line rounded-lg px-4 py-3 ${t.mine ? 'ml-auto w-fit bg-plum text-white' : 'bg-plum-soft'}`}><span className="sr-only">{t.mine ? 'You: ' : 'Assistant: '}</span>{t.text}</li>)}
        </ul>
        <div ref={end} className="h-4" />
        <Form key={turns.length} submit="Send" fields={[{ name: 'text', label: 'Your message', required: true, maxLength: 1000, autoComplete: 'off', autoFocus: turns.length > 0 }]}
          onSubmit={async ({ text }) => { const r = await api.post('ai/chat/', { text }); setTurns((old) => [...old, { mine: true, text }, { text: r.text }]) }} />
      </Panel>
    </Page>
  )
}
