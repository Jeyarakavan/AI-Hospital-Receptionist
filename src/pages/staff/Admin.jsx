import { useState } from 'react'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { date, dateTime, money, shortDay } from '../../lib/format'
import { useActions } from '../../ui/actions'
import { Field, Form } from '../../ui/form'
import { useDebounced } from '../../ui/PatientPicker'
import { Alert, Button, Dialog, Loaded, Page, Panel, Table, Tabs, Tag } from '../../ui/kit'
import { useHospital } from '../public/Site'

// Prices and the cashier appear only in a hospital that charges patients.
const useBilling = () => useHospital().data?.hospital.billing_enabled
const ROLES = [['admin', 'Administrator'], ['receptionist', 'Receptionist'], ['nurse', 'Nurse'], ['doctor', 'Doctor'], ['lab', 'Laboratory'], ['pharmacist', 'Pharmacist'], ['cashier', 'Cashier']]

export function People() {
  const query = useGet('staff/', { page_size: 200 })
  const departments = useGet('departments/').data
  const [dialog, setDialog] = useState(null)
  const [password, setPassword] = useState(null)
  const { run, ask } = useActions()
  const isDoctor = (v) => v.role === 'doctor'
  const billing = useBilling()
  const fields = [
    { name: 'full_name', label: 'Full name', required: true, maxLength: 150, hint: 'Without a title. "Dr" is added for doctors.' }, { name: 'email', label: 'Email', type: 'email', required: true, half: true }, { name: 'phone', label: 'Phone', type: 'tel', half: true, maxLength: 20 },
    { name: 'role', label: 'Role', type: 'select', required: true, options: ROLES.filter(([r]) => billing || r !== 'cashier' || dialog?.role === r), disabled: dialog?.role === 'doctor' },
    { name: 'department', label: 'Department', type: 'select', required: true, half: true, show: isDoctor, options: choices(departments) }, { name: 'specialty', label: 'Specialty', required: true, half: true, show: isDoctor, maxLength: 120 },
    { name: 'qualifications', label: 'Qualifications', half: true, show: isDoctor, maxLength: 200 }, { name: 'licence_number', label: 'Licence number', half: true, show: isDoctor, maxLength: 40 },
    { name: 'languages', label: 'Languages', half: true, show: isDoctor, maxLength: 120 }, { name: 'consultation_fee', label: 'Fee per visit', type: 'number', min: 0, step: 0.01, required: true, value: 0, half: true, show: (v) => billing && isDoctor(v) },
    { name: 'bio', label: 'About the doctor', type: 'textarea', show: isDoctor, hint: 'Shown on the public website.' }, { name: 'accepts_online_booking', label: 'Patients can book online', type: 'checkbox', show: isDoctor, value: true },
    ...(dialog?.id ? [{ name: 'is_active', label: 'Can sign in', type: 'checkbox', hint: 'Turn this off when someone leaves. Their past work stays in the record.' }] : []),
  ]
  const save = async ({ full_name, email, phone, role, is_active, ...doctor }) => {
    const body = { full_name, email, phone, role, ...(dialog.id && { is_active }), ...(role === 'doctor' && { doctor }) }
    const r = await run(() => (dialog.id ? api.patch(`staff/${dialog.id}/`, body) : api.post('staff/', body)), { done: 'Account saved', quiet: true })
    setDialog(null)
    if (r.temporary_password) setPassword({ email, value: r.temporary_password })
  }
  const reset = async (u) => {
    if (!(await ask({ title: `Reset the password of ${u.full_name}?`, text: 'They are signed out everywhere and get a new temporary password.', submit: 'Reset password' }))) return
    const r = await run(() => api.post(`staff/${u.id}/reset_password/`))
    if (r) setPassword({ email: u.email, value: r.temporary_password })
  }
  return (
    <Page title="Staff accounts" actions={<Button onClick={() => setDialog({})}>Add a staff member</Button>}>
      <Panel flush>
        <Loaded query={query}>
          {(d) => <Table caption="Staff" rows={d.results} empty="No staff yet." columns={[
            ['Name', (u) => <><b>{u.full_name}</b><span className="block text-sm text-muted">{u.email}</span></>], ['Role', (u) => <>{u.role_label}{u.doctor && <span className="block text-sm text-muted">{u.doctor.specialty}</span>}</>], ['Phone', (u) => u.phone],
            ['Status', (u) => !u.is_active ? <Tag>Switched off</Tag> : u.is_locked ? <Tag tone="warn">Locked</Tag> : u.must_change_password ? <Tag tone="info">Temporary password</Tag> : <Tag tone="good">Active</Tag>],
            ['', (u) => <span className="flex flex-wrap gap-1.5"><Button small look="secondary" onClick={() => setDialog(u)}>Edit</Button><Button small look="quiet" onClick={() => reset(u)}>Reset password</Button></span>],
          ]} />}
        </Loaded>
      </Panel>
      {dialog && <Dialog wide title={dialog.id ? 'Edit account' : 'Add a staff member'} onClose={() => setDialog(null)}><Form submit="Save account" initial={{ ...dialog, ...dialog.doctor }} fields={fields} onSubmit={save} onCancel={() => setDialog(null)} /></Dialog>}
      {password && <Dialog title="Temporary password" onClose={() => setPassword(null)}><p>Give this to {password.email} in person. They must replace it when they sign in. You cannot see it again.</p><p className="my-4 select-all rounded-md bg-plum-soft p-4 text-center text-2xl font-bold">{password.value}</p><Button onClick={() => setPassword(null)}>I have written it down</Button></Dialog>}
    </Page>
  )
}

/** List, add and edit for one set-up table. */
function Records({ url, noun, fields, columns, form }) {
  const query = useGet(url)
  const [row, setRow] = useState(null)
  const { run, ask } = useActions()
  const remove = async (r) => {
    if (await ask({ title: `Delete this ${noun}?`, text: 'This works only when nothing uses it yet. Otherwise, mark it as not in use.', submit: 'Delete', look: 'danger' })) run(() => api.delete(`${url}${r.id}/`), { done: 'Deleted' })
  }
  return (
    <Panel flush title={`${noun[0].toUpperCase()}${noun.slice(1)}s`} actions={<Button small onClick={() => setRow({ is_active: true })}>Add a {noun}</Button>}>
      <Loaded query={query}>
        {(rows) => <Table caption={noun} rows={rows} empty={`Add the first ${noun}.`} columns={[...columns, ['', (r) => <span className="flex gap-1.5"><Button small look="secondary" onClick={() => setRow(r)}>Edit</Button><Button small look="quiet" onClick={() => remove(r)}>Delete</Button></span>]]} />}
      </Loaded>
      {row && (
        <Dialog title={row.id ? `Edit ${noun}` : `Add a ${noun}`} onClose={() => setRow(null)}>
          {(form && !row.id ? form : (props) => <Form {...props} />)({
            fields, initial: row, submit: 'Save', onCancel: () => setRow(null),
            onSubmit: async (v) => { if (await run(() => (row.id ? api.patch(`${url}${row.id}/`, v) : api.post(url, v)), { done: 'Saved', quiet: true })) setRow(null) },
          })}
        </Dialog>
      )}
    </Panel>
  )
}

const active = { name: 'is_active', label: 'In use', type: 'checkbox' }
const inUse = ['Status', (r) => (r.is_active ? 'In use' : <Tag>Not in use</Tag>)]
const price = (name, label) => ({ name, label, type: 'number', required: true, min: 0, step: 0.01 })

export function Setup() {
  const [tab, setTab] = useState('hospital')
  const wards = useGet('wards/').data
  const settings = useGet('settings/')
  const { run } = useActions()
  const billing = useBilling()
  const ifBilling = (...items) => (billing ? items : [])
  const wardName = (b) => wards?.find((w) => w.id === b.ward)?.name
  return (
    <Page title="Hospital set-up">
      <Tabs label="Set-up" value={tab} onChange={setTab} tabs={[['hospital', 'Hospital'], ['departments', 'Departments'], ['wards', 'Wards and beds'], ['tests', 'Tests'], ...ifBilling(['services', 'Services'])]} />
      {tab === 'hospital' && <Panel><Loaded query={settings}>{(s) => (
        <div className="max-w-2xl"><Form initial={s} submit="Save settings" fields={[
          { name: 'name', label: 'Hospital name', required: true, maxLength: 120 }, { name: 'tagline', label: 'Tagline', required: true, maxLength: 200 }, { name: 'address', label: 'Address', maxLength: 255 },
          { name: 'phone', label: 'Phone', type: 'tel', half: true, maxLength: 30 }, { name: 'emergency_phone', label: 'Emergency phone', type: 'tel', required: true, half: true, maxLength: 30 }, { name: 'email', label: 'Email', type: 'email', half: true },
          { name: 'currency', label: 'Currency code', show: (v) => v.billing_enabled, required: true, half: true, minLength: 3, maxLength: 3, hint: 'Three letters, such as LKR.' },
          { name: 'booking_days_ahead', label: 'How many days ahead can patients book?', type: 'number', required: true, min: 1, max: 365, half: true }, { name: 'cancel_cutoff_hours', label: 'Hours before a visit when online changes stop', type: 'number', required: true, min: 0, max: 168, half: true },
          { name: 'billing_enabled', label: 'This hospital charges patients', type: 'checkbox', hint: 'Leave this off for free government care. Prices, bills and the cashier stay hidden.' },
        ]} onSubmit={(v) => run(() => api.patch('settings/', v), { done: 'Settings saved', quiet: true })} /></div>)}</Loaded></Panel>}
      {tab === 'departments' && <Records url="departments/" noun="department" columns={[['Name', (d) => <b>{d.name}</b>], ['Where', (d) => d.location], inUse]}
        fields={[{ name: 'name', label: 'Name', required: true, maxLength: 100 }, { name: 'description', label: 'Description', maxLength: 255 }, { name: 'location', label: 'Location', maxLength: 100, hint: 'Patients see this, such as "First floor, room 12".' }, { name: 'is_emergency', label: 'Emergency department', type: 'checkbox' }, active]} />}
      {tab === 'wards' && <>
        <Records url="wards/" noun="ward" columns={[['Name', (w) => <b>{w.name}</b>], ['For', (w) => ({ any: 'Anyone', female: 'Female', male: 'Male' })[w.sex]], ...ifBilling(['Price per day', (w) => money(w.daily_rate)]), inUse]}
          fields={[{ name: 'name', label: 'Name', required: true, maxLength: 100 }, { name: 'kind', label: 'Type', type: 'select', required: true, half: true, options: [['general', 'General'], ['icu', 'Intensive care'], ['maternity', 'Maternity'], ['paediatric', 'Paediatric'], ...ifBilling(['private', 'Private'])] }, { name: 'sex', label: 'For', type: 'select', required: true, half: true, options: [['any', 'Anyone'], ['female', 'Female'], ['male', 'Male']] }, ...ifBilling(price('daily_rate', 'Price per day')), active]} />
        <Records url="beds/" noun="bed" columns={[['Ward', wardName], ['Bed', (b) => <b>{b.label}</b>]]} fields={[{ name: 'ward', label: 'Ward', type: 'select', required: true, options: choices(wards) }, { name: 'label', label: 'Bed name', required: true, maxLength: 20 }]} />
      </>}
      {tab === 'tests' && <Records url="lab-tests/" noun="test" form={(props) => <NewTest {...props} />} columns={[['Name', (t) => <><b>{t.name}</b><span className="block text-sm text-muted">{t.parameters.map((p) => p.name).join(', ')}</span></>], ...ifBilling(['Price', (t) => money(t.price)]), inUse]}
        fields={[{ name: 'name', label: 'Name', required: true, maxLength: 120 }, { name: 'category', label: 'Type', type: 'select', required: true, half: true, options: [['lab', 'Laboratory'], ['imaging', 'Imaging']] }, { name: 'specimen', label: 'Sample', half: true, maxLength: 60, placeholder: 'Blood' }, ...ifBilling(price('price', 'Price')), active]} />}
      {tab === 'services' && <Records url="services/" noun="service" columns={[['Name', (s) => <b>{s.name}</b>], ['Price', (s) => money(s.price)], inUse]} fields={[{ name: 'name', label: 'Name', required: true, maxLength: 150 }, price('price', 'Price'), active]} />}
    </Page>
  )
}

const blankRow = () => ({ key: crypto.randomUUID(), name: '', unit: '', low: '', high: '', critical_low: '', critical_high: '' })
function NewTest({ onSubmit, ...props }) {
  const [rows, setRows] = useState([blankRow()])
  const cell = (r, f, label, type = 'number') => <Field field={{ label, type, third: true, required: f === 'name', step: type === 'number' ? 'any' : undefined }} value={r[f]} onChange={(v) => setRows(rows.map((x) => (x.key === r.key ? { ...x, [f]: v } : x)))} />
  return (
    <Form {...props} onSubmit={(v) => onSubmit({ ...v, parameters: rows.map(({ key: _, name, unit, ...limits }) => ({ name, unit, is_numeric: !!unit, ...Object.fromEntries(Object.entries(limits).map(([k, x]) => [k, x === '' ? null : x])) })) })}>
      <p className="text-muted">What does this test measure? Leave the unit empty for a written report.</p>
      {rows.map((r, n) => <fieldset key={r.key} className="rounded-md border border-line p-3"><legend className="px-1 font-bold">Result {n + 1}</legend><div className="grid gap-3 sm:grid-cols-6">{cell(r, 'name', 'Name', 'text')}{cell(r, 'unit', 'Unit', 'text')}<span className="sm:col-span-2" />{cell(r, 'low', 'Usual from')}{cell(r, 'high', 'Usual to')}<span className="sm:col-span-2" />{cell(r, 'critical_low', 'Dangerous below')}{cell(r, 'critical_high', 'Dangerous above')}</div></fieldset>)}
      <Button small look="secondary" onClick={() => setRows([...rows, blankRow()])}>Add another result</Button>
    </Form>
  )
}

export function News() {
  const query = useGet('announcements/')
  const { run, ask } = useActions()
  return (
    <Page title="News">
      <Panel title="Write an announcement"><div className="max-w-2xl"><Form submit="Publish" fields={[
        { name: 'title', label: 'Title', required: true, maxLength: 150 }, { name: 'body', label: 'Text', type: 'textarea', required: true },
        { name: 'audience', label: 'Who sees it?', type: 'select', required: true, value: 'staff', options: [['staff', 'Staff only'], ['public', 'Everyone, on the public website']] },
      ]} onSubmit={async (v, reset) => { await run(() => api.post('announcements/', v), { done: 'Published', quiet: true }); reset() }} /></div></Panel>
      <Panel flush><Loaded query={query}>{(d) => <Table caption="Announcements" rows={d.results} empty="Nothing published." columns={[
        ['Title', (a) => <><b>{a.title}</b><span className="block">{a.body}</span></>], ['Seen by', (a) => (a.audience === 'public' ? 'Everyone' : 'Staff')], ['Published', (a) => <>{dateTime(a.created_at)}<span className="block text-sm text-muted">{a.posted_by_name}</span></>],
        ['', (a) => <Button small look="danger" onClick={async () => { if (await ask({ title: 'Delete this announcement?', text: a.title, submit: 'Delete', look: 'danger' })) run(() => api.delete(`announcements/${a.id}/`), { done: 'Deleted' }) }}>Delete</Button>],
      ]} />}</Loaded></Panel>
    </Page>
  )
}

/** One series, so one colour. Every bar carries its value as text, and a table view is one click away. */
function Bars({ title, rows, unit, format = (v) => v }) {
  const [table, setTable] = useState(false)
  const max = Math.max(1, ...rows.map(([, v]) => v))
  return (
    <Panel title={title} flush={table} actions={rows.length > 0 && <Button small look="quiet" onClick={() => setTable(!table)}>{table ? 'Show chart' : 'Show table'}</Button>}>
      {!rows.length ? <p className="text-muted">No data in this period.</p>
        : table ? <Table caption={title} rowKey={([k]) => k} rows={rows} columns={[['', ([k]) => k], [unit, ([, v]) => format(v)]]} />
          : <ul className="space-y-1.5">{rows.map(([k, v]) => (
              <li key={k} title={`${k}: ${format(v)} ${unit}`} className="grid grid-cols-[minmax(6rem,11rem)_1fr] items-center gap-3 rounded hover:bg-floor"><span className="truncate text-sm">{k}</span>
                <span className="flex items-center gap-2"><span aria-hidden className="h-4 rounded-r bg-lagoon" style={{ width: `${(v / max) * 75}%`, minWidth: v ? 2 : 0 }} /><span className="whitespace-nowrap text-sm tabular-nums">{format(v)}</span></span></li>
            ))}</ul>}
    </Panel>
  )
}

export function Reports() {
  const [days, setDays] = useState('30')
  const query = useGet('reports/', { days })
  const { billing_enabled: billing, currency } = useHospital().data?.hospital || {}
  return (
    <Page title="Reports" intro="Totals only. Nobody can be identified from this page.">
      <div className="w-48"><Field field={{ label: 'Period', type: 'select', required: true, options: [['7', 'Last 7 days'], ['30', 'Last 30 days'], ['90', 'Last 90 days'], ['365', 'Last year']] }} value={days} onChange={(v) => v && setDays(v)} /></div>
      <Loaded query={query}>
        {(r) => (
          <>
            <Panel title={`Since ${date(r.since)}`}>
              <dl className="grid grid-cols-2 gap-x-6 gap-y-5 md:grid-cols-3">{[
                ['Visits', r.visits], ['New patients', r.new_patients], ['Ward admissions', r.admissions],
                ['Typical wait for a doctor', r.median_wait == null ? 'No data' : `${r.median_wait} min`], ['Missed appointments', r.noshow_rate == null ? 'No data' : `${r.noshow_rate}%`], ...(billing ? [['Money received', money(r.income, currency)]] : []),
              ].map(([k, v]) => <div key={k}><dt className="text-muted">{k}</dt><dd className="font-display text-2xl font-extrabold">{v}</dd></div>)}</dl>
            </Panel>
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <Bars title="Visits by day" unit="visits" rows={r.by_day.map((d) => [shortDay(d.queue_date), d.n])} />
              {billing && <Bars title="Money received by day" unit={currency || ''} format={(v) => Number(v).toLocaleString('en-GB')} rows={r.income_by_day.map((d) => [shortDay(d.day), Number(d.total)])} />}
              <Bars title="Visits by department" unit="visits" rows={r.by_department.map((d) => [d.department__name, d.n])} />
              <Bars title="Most common diagnoses" unit="patients" rows={r.top_diagnoses.map((d) => [d.name, d.n])} />
            </div>
          </>
        )}
      </Loaded>
    </Page>
  )
}

export function Activity() {
  const [text, setText] = useState('')
  const [number, setNumber] = useState('')
  const [day, setDay] = useState('')
  const [page, setPage] = useState(1)
  const search = useDebounced(text.trim())
  const numberFilter = useDebounced(number.replace(/\s/g, ''))
  const query = useGet('audit/', { search, number: numberFilter, date: day, page }, { placeholderData: (o) => o })
  const back = (set) => (v) => { set(v); setPage(1) }
  return (
    <Page title="Activity log" intro="Who did what, and whose record they opened. Nobody can change or delete these rows in the app.">
      <div className="grid gap-3 sm:grid-cols-3">
        <div><Field field={{ label: 'Staff name or action', type: 'search' }} value={text} onChange={back(setText)} /></div><div><Field field={{ label: 'NIC or hospital number' }} value={number} onChange={back(setNumber)} /></div><div><Field field={{ label: 'Day', type: 'date' }} value={day} onChange={back(setDay)} /></div>
      </div>
      <Panel flush><Loaded query={query}>{(d) => <>
        <Table caption="Activity" rows={d.results} empty="Nothing matches." columns={[
          ['When', (a) => dateTime(a.created_at)], ['Who', (a) => a.user_name], ['Did', (a) => <b>{a.action.replaceAll('_', ' ')}</b>], ['Patient', (a) => a.patient_number],
          ['Details', (a) => <span className="break-words text-sm">{Object.entries(a.detail || {}).filter(([, v]) => v !== '' && v != null && !(Array.isArray(v) && !v.length)).map(([k, v]) => `${k.replaceAll('_', ' ')}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join('; ')}</span>], ['Address', (a) => a.ip_address],
        ]} />
        <div className="flex items-center gap-3 border-t border-line p-3"><Button small look="secondary" disabled={!d.previous} onClick={() => setPage(page - 1)}>Newer</Button><Button small look="secondary" disabled={!d.next} onClick={() => setPage(page + 1)}>Older</Button><span className="text-muted">{d.count} entries</span></div>
      </>}</Loaded></Panel>
      <Alert tone="neutral">Opening a patient record is always logged, including by doctors and nurses.</Alert>
    </Page>
  )
}
