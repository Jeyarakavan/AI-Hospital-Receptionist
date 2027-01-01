import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { addDays, date, dateTime, isoDay, longDate, patientNo, time, waited } from '../../lib/format'
import { useSession } from '../../lib/session'
import { reasonField, useActions } from '../../ui/actions'
import { Field, Form } from '../../ui/form'
import PatientPicker, { PatientLine } from '../../ui/PatientPicker'
import SlotPicker from '../../ui/SlotPicker'
import { Alert, Button, Dialog, Empty, Loaded, Page, Panel, Table, Tag, Triage, buttonClass } from '../../ui/kit'
import { TriageDialog } from './Vitals'

const useDoctors = () => useGet('doctors/', undefined, { staleTime: 120_000 }).data || []
const useDepartments = () => useGet('departments/', { is_active: true }, { staleTime: 120_000 }).data || []

export function BookDialog({ patient: given, onClose }) {
  const doctors = useDoctors()
  const { run } = useActions()
  const [patient, setPatient] = useState(given || null)
  const [doctor, setDoctor] = useState('')
  const [start, setStart] = useState('')
  return (
    <Dialog wide title="Book an appointment" onClose={onClose}>
      <div className="space-y-5">
        {given ? <PatientLine p={given} /> : <PatientPicker value={patient} onChange={setPatient} />}
        <Field field={{ label: 'Doctor', type: 'select', required: true, options: choices(doctors, (d) => `${d.name}, ${d.specialty}`) }} value={doctor} onChange={(v) => { setDoctor(v); setStart('') }} />
        {doctor && <SlotPicker key={doctor} url="appointments/slots/" doctor={doctor} value={start} onChange={setStart} />}
        {patient && start && (
          <Form submit={`Book ${date(start)} at ${time(start)}`} fields={[{ name: 'reason', label: 'Reason', required: true, maxLength: 255 }]}
            onSubmit={async (v) => { if (await run(() => api.post('appointments/', { ...v, patient: patient.id, doctor, start }), { done: 'Appointment booked', quiet: true })) onClose() }} />
        )}
      </div>
    </Dialog>
  )
}

export function WalkInDialog({ patient: given, onClose }) {
  const doctors = useDoctors()
  const departments = useDepartments()
  const { run, toast } = useActions()
  const [patient, setPatient] = useState(given || null)
  const fields = [
    { name: 'kind', label: 'Type of visit', type: 'select', required: true, half: true, value: 'outpatient', options: [['outpatient', 'Outpatient'], ['emergency', 'Emergency']] },
    { name: 'department', label: 'Department', type: 'select', required: true, half: true, options: choices(departments) },
    { name: 'complaint', label: 'Why did they come?', required: true, maxLength: 255, hint: "Use the patient's own words." },
    { name: 'doctor', label: 'Doctor', type: 'select', emptyLabel: 'First free doctor', options: choices(doctors, (d) => `${d.name}, ${d.department_name}`) },
  ]
  return (
    <Dialog title="Start a visit" onClose={onClose}>
      <div className="space-y-5">
        {given ? <PatientLine p={given} /> : <PatientPicker value={patient} onChange={setPatient} />}
        {patient && (
          <Form submit="Add to queue" fields={fields}
            onSubmit={async (v) => {
              const r = await run(() => api.post('visits/', { ...v, patient: patient.id }), { quiet: true })
              if (r) { toast(`Queue number ${r.token} for ${patient.full_name}`); onClose() }
            }} />
        )}
      </div>
    </Dialog>
  )
}

const TONE = { booked: 'info', arrived: 'good', fulfilled: 'neutral', cancelled: 'neutral', noshow: 'warn' }

export function Appointments() {
  const { user } = useSession()
  const [day, setDay] = useState(isoDay())
  const [doctor, setDoctor] = useState(user.doctor_id ? String(user.doctor_id) : '')
  const [booking, setBooking] = useState(false)
  const [moving, setMoving] = useState(null)
  const doctors = useDoctors()
  const { run, ask, toast } = useActions()
  const query = useGet('appointments/', { date: day, doctor, page_size: 200 })
  const write = user.role !== 'admin'
  const act = (a, name, done, body) => run(() => api.post(`appointments/${a.id}/${name}/`, body), { done })
  const arrive = async (a) => {
    const r = await run(() => api.post(`appointments/${a.id}/arrive/`))
    if (r) toast(`Queue number ${r.token} for ${a.patient.full_name}`)
  }
  const cancel = async (a) => {
    const v = await ask({ title: 'Cancel this appointment?', text: `${a.patient.full_name}, ${dateTime(a.start)}. If they use the patient site, they are told.`, fields: reasonField(), submit: 'Cancel appointment', look: 'danger' })
    if (v) act(a, 'cancel', 'Appointment cancelled', v)
  }
  return (
    <Page title="Appointments" intro={longDate(day)} actions={write && <Button onClick={() => setBooking(true)}>Book an appointment</Button>}>
      <div className="flex flex-wrap items-end gap-3">
        <Button look="secondary" onClick={() => setDay(addDays(day, -1))}>Previous day</Button>
        <div className="w-44"><Field field={{ label: 'Day', type: 'date', required: true }} value={day} onChange={(v) => v && setDay(v)} /></div>
        <Button look="secondary" onClick={() => setDay(addDays(day, 1))}>Next day</Button>
        <div className="w-64"><Field field={{ label: 'Doctor', type: 'select', required: true, emptyLabel: 'All doctors', options: choices(doctors) }} value={doctor} onChange={setDoctor} /></div>
      </div>
      <Panel flush>
        <Loaded query={query}>
          {(d) => (
            <Table caption={`Appointments on ${day}`} rows={d.results} empty="Nothing booked for this day." columns={[
              ['Time', (a) => <b className="tabular-nums">{time(a.start)}</b>],
              ['Patient', (a) => <><PatientLine p={a.patient} />{a.patient_phone && <span className="text-sm text-muted">{a.patient_phone}</span>}</>],
              ['Doctor', (a) => a.doctor_name],
              ['Reason', (a) => <>{a.reason}{a.booked_online && <span className="block text-sm text-muted">Booked online</span>}{a.cancel_reason && <span className="block text-sm text-muted">{a.cancel_reason}</span>}</>],
              ['Status', (a) => <Tag tone={TONE[a.status]}>{a.status_label}</Tag>],
              ['', (a) => write && a.status === 'booked' && (
                <span className="flex flex-wrap gap-1.5">
                  {a.start.slice(0, 10) === isoDay() && <Button small onClick={() => arrive(a)}>Arrived</Button>}
                  <Button small look="secondary" onClick={() => setMoving(a)}>Move</Button>
                  <Button small look="danger" onClick={() => cancel(a)}>Cancel</Button>
                  {new Date(a.start) < new Date() && <Button small look="quiet" onClick={() => act(a, 'noshow', 'Marked as did not attend')}>Did not attend</Button>}
                </span>
              )],
            ]} />
          )}
        </Loaded>
      </Panel>
      {booking && <BookDialog onClose={() => setBooking(false)} />}
      {moving && <MoveDialog a={moving} onClose={() => setMoving(null)} />}
    </Page>
  )
}

function MoveDialog({ a, onClose }) {
  const { run } = useActions()
  const [start, setStart] = useState('')
  return (
    <Dialog wide title={`Move ${a.patient.full_name}'s appointment`} onClose={onClose}>
      <p className="mb-4">Now {dateTime(a.start)} with {a.doctor_name}</p>
      <SlotPicker url="appointments/slots/" doctor={a.doctor} value={start} onChange={setStart} />
      <Button className="mt-5" disabled={!start} onClick={async () => { if (await run(() => api.post(`appointments/${a.id}/reschedule/`, { start }), { done: 'Appointment moved' })) onClose() }}>
        {start ? `Move to ${dateTime(start)}` : 'Choose a new time'}
      </Button>
    </Dialog>
  )
}

export function Queue() {
  const { user } = useSession()
  const departments = useDepartments()
  const [department, setDepartment] = useState(user.department_id ? String(user.department_id) : '')
  const [adding, setAdding] = useState(false)
  const [triaging, setTriaging] = useState(null)
  const navigate = useNavigate()
  const { run, ask } = useActions()
  const query = useGet('visits/queue/', { department }, { refetchInterval: 15_000 })
  const start = async (v) => {
    const r = await run((x) => api.post(`visits/${v.id}/start/`, x), { overrideKey: 'take_over', confirmLabel: 'Take over this patient' })
    if (r) navigate(`/staff/visits/${v.id}`)
  }
  const left = async (v) => {
    if (await ask({ title: 'Did this patient leave without being seen?', text: `${v.patient.full_name}, number ${v.token}. They will be taken off the queue.`, submit: 'Remove from queue', look: 'danger' }))
      run(() => api.post(`visits/${v.id}/left/`), { done: 'Removed from the queue' })
  }
  return (
    <Page title="Queue" intro="Red first, then yellow, then by arrival. The list updates by itself." actions={<Button onClick={() => setAdding(true)}>Add a walk-in</Button>}>
      <div className="w-64"><Field field={{ label: 'Department', type: 'select', required: true, emptyLabel: 'All departments', options: choices(departments) }} value={department} onChange={setDepartment} /></div>
      <Panel flush>
        <Loaded query={query}>
          {(rows) => (
            <Table caption="Patients in the queue" rows={rows} empty="Nobody is waiting." columns={[
              ['Number', (v) => <b className="font-display text-2xl font-extrabold tabular-nums">{v.token}</b>],
              ['Triage', (v) => <Triage level={v.triage} />],
              ['Patient', (v) => <><PatientLine p={v.patient} /><span>{v.complaint}</span></>],
              ['Where', (v) => <>{v.department_name}<span className="block text-sm text-muted">{v.doctor_name || 'First free doctor'}</span></>],
              ['Status', (v) => <>{v.status_label}<span className="block text-sm text-muted">Here for {waited(v.created_at)}</span></>],
              ['', (v) => (
                <span className="flex flex-wrap gap-1.5">
                  {user.role === 'nurse' && v.status !== 'in_progress' && <Button small look={v.status === 'waiting' ? 'primary' : 'secondary'} onClick={() => setTriaging(v)}>{v.status === 'waiting' ? 'Triage' : 'Triage again'}</Button>}
                  {user.role === 'doctor' && v.status !== 'in_progress' && <Button small onClick={() => start(v)}>See patient</Button>}
                  {user.role !== 'receptionist' && <Link className={buttonClass('secondary', true)} to={`/staff/visits/${v.id}`}>Open<span className="sr-only"> {v.patient.full_name}</span></Link>}
                  {v.status !== 'in_progress' && <Button small look="quiet" onClick={() => left(v)}>Left</Button>}
                </span>
              )],
            ]} />
          )}
        </Loaded>
      </Panel>
      {adding && <WalkInDialog onClose={() => setAdding(false)} />}
      {triaging && <TriageDialog visit={triaging} onClose={() => setTriaging(null)} />}
    </Page>
  )
}

export function PortalRequests() {
  const query = useGet('portal-claims/')
  const { run, ask } = useActions()
  const approve = async (c, p) => {
    if (await ask({ title: `Connect this account to ${p.full_name}?`, text: `Only continue if you have seen their NIC card in person. ${c.email} will see the full health record of ${patientNo(p)}.`, submit: 'I have checked the card' }))
      run(() => api.post(`portal-claims/${c.id}/approve/`, { patient: p.id }), { done: 'Account connected' })
  }
  const reject = async (c) => {
    if (await ask({ title: 'Reject this request?', text: `${c.email} will not be able to sign in.`, submit: 'Reject request', look: 'danger' })) run(() => api.post(`portal-claims/${c.id}/reject/`), { done: 'Request rejected' })
  }
  return (
    <Page title="Portal requests" intro="These people made an online account with details that match an existing record. Check their NIC card at the desk before you connect it.">
      <Loaded query={query}>
        {(rows) => rows.length ? rows.map((c) => (
          <Panel key={c.id} title={c.full_name} actions={<Button small look="danger" onClick={() => reject(c)}>Reject</Button>}>
            <p className="mb-3">Typed by them: born {date(c.date_of_birth)}, phone {c.phone}, ID {c.nic || 'not given'}, email {c.email}</p>
            {c.matches.map((p) => (
              <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                <div><PatientLine p={p} /><span className="text-sm text-muted">Phone {p.phone || 'none'}, ID {p.nic || 'none'}</span></div>
                <Button small onClick={() => approve(c, p)}>Connect to this record</Button>
              </div>
            ))}
            {!c.matches.length && <p>No free record matches any more. It may already be connected to another account.</p>}
          </Panel>
        )) : <Panel><p className="text-muted">No requests are waiting.</p></Panel>}
      </Loaded>
    </Page>
  )
}

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'].map((d, i) => [i, d])

export function ClinicTimes() {
  const { user } = useSession()
  const doctors = useDoctors()
  const [chosen, setDoctor] = useState(user.doctor_id ? String(user.doctor_id) : '')
  const doctor = chosen || String(doctors[0]?.id || '')
  const on = { enabled: !!doctor }
  const sessions = useGet('schedules/', { doctor }, on)
  const leave = useGet('leave/', { doctor }, on)
  const [affected, setAffected] = useState([])
  const { run, ask } = useActions()
  const write = user.role === 'admin' || (user.role === 'doctor' && String(user.doctor_id) === doctor)
  const remove = async (url, text) => {
    if (await ask({ title: 'Remove this?', text, submit: 'Remove', look: 'danger' })) run(() => api.delete(url), { done: 'Removed' })
  }
  return (
    <Page title="Clinic times" intro="Free appointment times come from these weekly sessions, minus leave.">
      <div className="w-72"><Field field={{ label: 'Doctor', type: 'select', required: true, options: choices(doctors) }} value={doctor} onChange={(v) => { setDoctor(v); setAffected([]) }} /></div>
      {affected.length > 0 && (
        <Alert tone="warn" title={`${affected.length} booked patients need a new time`}>
          <ul className="my-1 list-disc pl-5">{affected.map((a) => <li key={a.id}>{dateTime(a.start)}: {a.patient.full_name}, {a.patient_phone || 'no phone'}</li>)}</ul>Move or cancel them on the Appointments page.
        </Alert>
      )}
      <div className="grid items-start gap-5 lg:grid-cols-2">
        <Panel title="Every week" flush>
          <Loaded query={sessions}>
            {(rows) => <Table caption="Weekly sessions" rows={rows} empty="No sessions yet, so nobody can book this doctor." columns={[
              ['Day', (s) => s.day_label], ['Time', (s) => `${s.start_time.slice(0, 5)} to ${s.end_time.slice(0, 5)}`], ['Each visit', (s) => `${s.slot_minutes} min`], ['Room', (s) => s.room],
              ['', (s) => write && <Button small look="quiet" onClick={() => remove(`schedules/${s.id}/`, `${s.day_label}, ${s.start_time.slice(0, 5)}. Appointments already booked stay.`)}>Remove</Button>],
            ]} />}
          </Loaded>
          {write && doctor && <div className="border-t border-line p-4"><h3 className="mb-3">Add a session</h3>
            <Form key={doctor} submit="Add session" fields={[
              { name: 'weekday', label: 'Day', type: 'select', required: true, half: true, options: DAYS }, { name: 'room', label: 'Room', half: true, maxLength: 50 },
              { name: 'start_time', label: 'From', type: 'time', required: true, third: true }, { name: 'end_time', label: 'To', type: 'time', required: true, third: true },
              { name: 'slot_minutes', label: 'Minutes each', type: 'number', required: true, third: true, min: 5, max: 240, value: 15 },
            ]} onSubmit={async (v, reset) => { await run(() => api.post('schedules/', { ...v, doctor }), { done: 'Session added', quiet: true }); reset() }} /></div>}
        </Panel>
        <Panel title="Leave" flush>
          <Loaded query={leave}>
            {(rows) => rows.length ? <Table caption="Leave" rows={rows} columns={[['Days', (l) => `${date(l.start_date)} to ${date(l.end_date)}`], ['Reason', (l) => l.reason],
              ['', (l) => write && <Button small look="quiet" onClick={() => remove(`leave/${l.id}/`, 'Patients can then book these days again.')}>Remove</Button>]]} /> : <Empty>No leave planned.</Empty>}
          </Loaded>
          {write && doctor && <div className="border-t border-line p-4"><h3 className="mb-3">Add leave</h3>
            <Form key={doctor} submit="Add leave" fields={[
              { name: 'start_date', label: 'First day', type: 'date', required: true, half: true, min: isoDay() }, { name: 'end_date', label: 'Last day', type: 'date', required: true, half: true, min: isoDay() },
              { name: 'reason', label: 'Reason', maxLength: 150 },
            ]} onSubmit={async (v, reset) => { const r = await run(() => api.post('leave/', { ...v, doctor }), { done: 'Leave added', quiet: true }); setAffected(r.affected); reset() }} /></div>}
        </Panel>
      </div>
    </Page>
  )
}
