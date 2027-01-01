import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Trash2 } from 'lucide-react'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { addDays, ageSex, date, dateTime, isoDay, patientNo, range } from '../../lib/format'
import { useSession } from '../../lib/session'
import { reasonField, useActions } from '../../ui/actions'
import { Field, Form } from '../../ui/form'
import { Alert, Button, Dialog, Empty, Facts, Loaded, News, Page, Panel, Table, Tabs, Tag, Triage } from '../../ui/kit'
import { VisitLine } from '../public/Site'
import { AllergyBar, AllergyPanel } from './Patients'
import { TriageDialog, VitalsDialog } from './Vitals'

export default function Visit() {
  const { id } = useParams()
  const { user } = useSession()
  const query = useGet(`visits/${id}/`)
  const [tab, setTab] = useState('care')
  const [dialog, setDialog] = useState(null)
  const { run } = useActions()
  return (
    <Loaded query={query}>
      {(v) => {
        const open = ['waiting', 'triaged', 'in_progress', 'admitted'].includes(v.status)
        const treating = ['in_progress', 'admitted'].includes(v.status)
        const doctor = user.role === 'doctor'
        const ctx = { v, open, treating, doctor, setDialog, run }
        const close = () => setDialog(null)
        return (
          <Page title={v.patient.full_name} intro={<><Link className="underline" to={`/staff/patients/${v.patient.id}`}>{patientNo(v.patient)}</Link>, {ageSex(v.patient)}{v.patient.date_of_birth && `, born ${date(v.patient.date_of_birth)}`}</>}
            actions={<>
              {!doctor && ['waiting', 'triaged'].includes(v.status) && <Button onClick={() => setDialog('triage')}>Triage</Button>}
              {doctor && ['waiting', 'triaged'].includes(v.status) && <Button onClick={() => run((x) => api.post(`visits/${v.id}/start/`, x), { overrideKey: 'take_over', confirmLabel: 'Take over this patient', done: 'Consultation started' })}>See patient</Button>}
              {doctor && v.status === 'in_progress' && !(v.admission?.status === 'requested') && <><Button look="secondary" onClick={() => setDialog('admit')}>Admit to ward</Button><Button onClick={() => setDialog('finish')}>Finish visit</Button></>}
            </>}>
            <AllergyBar status={v.patient.allergy_status} allergies={v.allergies} />
            <div className="panel p-4">
              {v.status === 'cancelled' ? <p>This patient left before being seen.</p> : <VisitLine status={v.status} />}
              <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1"><Triage level={v.triage} /><b>{v.complaint}</b><span className="text-muted">{v.department_name}{v.doctor_name && `, ${v.doctor_name}`}, arrived {dateTime(v.created_at)}</span></p>
              {v.triage_note && <p className="mt-1 text-muted">Triage note: {v.triage_note} ({v.triaged_by_name})</p>}
            </div>
            {v.admission?.status === 'requested' && <Alert tone="info" title="Waiting for a bed">{v.admission.reason}</Alert>}
            <Tabs label="Parts of the visit" value={tab} onChange={setTab} tabs={[
              ['care', 'Notes and diagnosis'], ['vitals', 'Vital signs', v.vitals.length], ['tests', 'Tests', v.lab_orders.length], ['medicines', 'Medicines', v.prescriptions.length],
              ...(v.admission ? [['ward', 'Ward stay']] : []),
            ]} />
            {{ care: <Care {...ctx} />, vitals: <VitalSigns {...ctx} />, tests: <Tests {...ctx} />, medicines: <Medicines {...ctx} />, ward: v.admission && <Ward {...ctx} /> }[tab]}
            {dialog === 'triage' && <TriageDialog visit={v} onClose={close} />}
            {dialog === 'vitals' && <VitalsDialog visit={v} onClose={close} />}
            {dialog === 'tests' && <OrderTests v={v} onClose={close} />}
            {dialog === 'prescribe' && <Prescribe v={v} onClose={close} />}
            {dialog === 'admit' && <Admit v={v} onClose={close} />}
            {dialog === 'finish' && <Finish v={v} onClose={close} />}
          </Page>
        )
      }}
    </Loaded>
  )
}

const noteArea = (name, label, props) => ({ name, label, type: 'textarea', maxLength: 8000, ...props })

function Care({ v, open, treating, doctor, run }) {
  const { ask } = useActions()
  const { user } = useSession()
  const strike = async (n) => {
    const a = await ask({ title: 'Strike out this note?', text: 'It stays readable with a line through it, your name and the reason.', fields: reasonField(), submit: 'Strike out', look: 'danger' })
    if (a) run(() => api.post(`visits/${v.id}/strike_note/`, { ...a, note: n.id }), { done: 'Note struck out' })
  }
  const addendum = async () => {
    const a = await ask({ title: 'Add to the record', text: 'Use this to correct or complete a finished visit.', fields: [noteArea('plan', 'Addendum', { required: true })], submit: 'Sign and add' })
    if (a) run(() => api.post(`visits/${v.id}/notes/`, { ...a, kind: 'addendum' }), { done: 'Added to the record' })
  }
  const ward = v.status === 'admitted'
  const canWrite = doctor ? treating : open
  const kind = !doctor ? 'nursing' : ward ? 'progress' : 'consultation'
  const fields = doctor
    ? [noteArea('subjective', 'History'), noteArea('objective', 'Examination'), noteArea('assessment', 'Assessment'), noteArea('plan', 'Plan')]
    : [noteArea('plan', 'Nursing note', { required: true })]
  return (
    <div className="grid items-start gap-5 lg:grid-cols-[3fr_2fr]">
      <div className="space-y-5">
        {canWrite && (
          <Panel title={doctor ? (ward ? 'Ward round note' : 'Consultation note') : 'Nursing note'}>
            <Form key={kind} fields={fields} submit="Sign note" onSubmit={async (n, reset) => { await run(() => api.post(`visits/${v.id}/notes/`, { ...n, kind }), { done: 'Note signed', quiet: true }); reset() }} />
            <p className="mt-3 text-sm text-muted">A signed note cannot be edited. You can strike it out or add to it.</p>
          </Panel>
        )}
        <Panel title="Notes" actions={!canWrite && <Button small look="secondary" onClick={addendum}>Add an addendum</Button>} flush>
          {v.notes.length ? <ul className="divide-y divide-line">{v.notes.map((n) => (
            <li key={n.id} className="p-4">
              <div className="flex flex-wrap items-start justify-between gap-2"><h3>{n.kind_label}<span className="font-sans font-normal text-muted">, {n.author_name}, {dateTime(n.signed_at)}</span></h3>
                {!n.struck_at && n.author_name === user.display_name && <Button small look="quiet" onClick={() => strike(n)}>Strike out</Button>}</div>
              {n.struck_at && <p className="font-bold text-red">Struck out by {n.struck_by_name}: {n.struck_reason}</p>}
              <div className={`mt-1 space-y-1 whitespace-pre-wrap ${n.struck_at ? 'text-muted line-through' : ''}`}>
                {[['History', n.subjective], ['Examination', n.objective], ['Assessment', n.assessment], [doctor || n.kind === 'consultation' ? 'Plan' : '', n.plan]].filter(([, t]) => t).map(([k, t]) => <p key={k}>{k && n.kind !== 'nursing' && n.kind !== 'addendum' && <b>{k}: </b>}{t}</p>)}
              </div>
            </li>
          ))}</ul> : <Empty>No notes yet.</Empty>}
        </Panel>
      </div>
      <div className="space-y-5">
        <Panel title="Diagnosis">
          {v.diagnoses.length ? <ul className="mb-4 space-y-1">{v.diagnoses.map((d) => <li key={d.id}><b>{d.name}</b>{d.icd10 && ` (${d.icd10})`}{d.is_primary && ', main'}{d.certainty === 'provisional' && ', provisional'}</li>)}</ul> : <p className="mb-4 text-muted">None yet.</p>}
          {doctor && treating && (
            <Form submit="Add diagnosis" look="secondary" fields={[
              { name: 'name', label: 'Diagnosis', required: true, maxLength: 200 }, { name: 'icd10', label: 'ICD-10 code', half: true, maxLength: 10 },
              { name: 'certainty', label: 'How sure?', type: 'select', required: true, half: true, value: 'provisional', options: [['provisional', 'Provisional'], ['confirmed', 'Confirmed']] },
            ]} onSubmit={async (d, reset) => { await run(() => api.post(`visits/${v.id}/diagnoses/`, d), { done: 'Diagnosis added', quiet: true }); reset() }} />
          )}
        </Panel>
        <AllergyPanel patientId={v.patient.id} status={v.patient.allergy_status} allergies={v.allergies} />
        <Panel title="Long-term conditions">{v.conditions.length ? <ul>{v.conditions.map((c) => <li key={c.id}>{c.name}</li>)}</ul> : <p className="text-muted">None recorded.</p>}</Panel>
        {v.finished_at && <Panel title="How the visit ended"><Facts items={[['Outcome', v.outcome_label], ['When', dateTime(v.finished_at)], ['Advice given', v.advice], ['Come back on', date(v.follow_up_on)]]} /></Panel>}
      </div>
    </div>
  )
}

function VitalSigns({ v, open, setDialog }) {
  const dash = (x, unit = '') => (x == null ? '' : `${Number(x)}${unit}`)
  return (
    <Panel title="Vital signs" flush actions={open && <Button small onClick={() => setDialog('vitals')}>Record vital signs</Button>}>
      <Table caption="Vital signs" rows={v.vitals} empty="Nothing recorded yet." columns={[
        ['When', (r) => <>{dateTime(r.recorded_at)}<span className="block text-sm text-muted">{r.recorded_by_name}</span></>],
        ['NEWS2', (r) => <News score={r.news2_score} risk={r.news2_risk} />],
        ['Temp', (r) => dash(r.temperature, ' °C')], ['Pulse', (r) => dash(r.pulse)], ['Breaths', (r) => dash(r.respiratory_rate)],
        ['Blood pressure', (r) => (r.systolic ? `${r.systolic}/${r.diastolic ?? '?'}` : '')], ['Oxygen', (r) => r.spo2 && `${r.spo2}%${r.on_oxygen ? ' on oxygen' : ''}`],
        ['Awareness', (r) => r.consciousness_label],
        ['Other', (r) => [r.pain != null && `pain ${r.pain}`, r.glucose && `glucose ${Number(r.glucose)}`, r.weight && `${Number(r.weight)} kg`, r.height && `${Number(r.height)} cm`].filter(Boolean).join(', ')],
      ]} />
    </Panel>
  )
}

const FLAG = { low: 'warn', high: 'warn', critical: 'bad' }
export const ResultTable = ({ order }) => (
  <Table caption={order.test.name} rows={order.results} empty="" columns={[
    ['Measured', (r) => r.name], ['Result', (r) => <b className="whitespace-pre-wrap">{r.value} {r.unit}</b>], ['Usual range', (r) => range(r)],
    ['', (r) => r.flag && <Tag tone={FLAG[r.flag]}>{r.flag_label}</Tag>],
  ]} />
)

function Tests({ v, treating, doctor, setDialog, run }) {
  const { ask } = useActions()
  const cancel = async (o) => {
    const a = await ask({ title: `Cancel ${o.test.name}?`, fields: reasonField(), submit: 'Cancel test', look: 'danger' })
    if (a) run(() => api.post(`lab-orders/${o.id}/cancel/`, a), { done: 'Test cancelled' })
  }
  return (
    <div className="space-y-5">
      {doctor && treating && <Button onClick={() => setDialog('tests')}>Order tests</Button>}
      {v.lab_orders.length ? v.lab_orders.map((o) => (
        <Panel key={o.id} flush title={o.test.name} actions={<span className="flex items-center gap-2">{o.urgent && <Tag tone="bad">Urgent</Tag>}<Tag tone={o.status === 'verified' ? 'good' : 'neutral'}>{o.status_label}</Tag>
          {!doctor && o.status === 'ordered' && <Button small onClick={() => run(() => api.post(`lab-orders/${o.id}/collect/`), { done: 'Sample recorded' })}>Sample taken</Button>}
          {doctor && ['ordered', 'collected'].includes(o.status) && <Button small look="quiet" onClick={() => cancel(o)}>Cancel</Button>}</span>}>
          {o.results.length ? <ResultTable order={o} /> : <p className="p-4 text-muted">Ordered {dateTime(o.created_at)} by {o.ordered_by_name}.{o.rejected_reason && ` Last sample was rejected: ${o.rejected_reason}.`}{o.cancel_reason && ` Cancelled: ${o.cancel_reason}.`}</p>}
          {o.comment && <p className="border-t border-line p-4"><b>Comment:</b> {o.comment}</p>}
        </Panel>
      )) : <Panel><p className="text-muted">No tests ordered.</p></Panel>}
    </div>
  )
}

function OrderTests({ v, onClose }) {
  const query = useGet('lab-tests/', { is_active: true })
  const { run } = useActions()
  const [chosen, setChosen] = useState([])
  return (
    <Dialog title="Order tests" onClose={onClose}>
      <Loaded query={query}>
        {(rows) => (
          <div className="space-y-4">
            {['lab', 'imaging'].map((cat) => (
              <fieldset key={cat}><legend className="font-display font-extrabold">{cat === 'lab' ? 'Laboratory' : 'Imaging'}</legend>
                {rows.filter((t) => t.category === cat).map((t) => (
                  <label key={t.id} className="flex min-h-10 items-center gap-3"><input type="checkbox" className="size-5 accent-plum" checked={chosen.includes(t.id)} onChange={(e) => setChosen(e.target.checked ? [...chosen, t.id] : chosen.filter((x) => x !== t.id))} />{t.name}{t.specimen && <span className="text-muted">{t.specimen}</span>}</label>
                ))}
              </fieldset>
            ))}
            <Form submit={`Order ${chosen.length || ''} test${chosen.length === 1 ? '' : 's'}`} fields={[{ name: 'urgent', label: 'Urgent', type: 'checkbox' }, { name: 'clinical_note', label: 'What should the laboratory know?', maxLength: 255 }]}
              onSubmit={async (f) => { if (await run(() => api.post(`visits/${v.id}/order_tests/`, { ...f, tests: chosen }), { done: 'Tests ordered', quiet: true })) onClose() }} />
          </div>
        )}
      </Loaded>
    </Dialog>
  )
}

function Medicines({ v, treating, doctor, setDialog, run }) {
  const { ask } = useActions()
  const withReason = async (title, submit, call, done) => {
    const a = await ask({ title, fields: reasonField(), submit, look: 'danger' })
    if (a) run(() => call(a), { done })
  }
  return (
    <div className="space-y-5">
      {doctor && treating && <Button onClick={() => setDialog('prescribe')}>Prescribe</Button>}
      {v.prescriptions.length ? v.prescriptions.map((p) => (
        <Panel key={p.id} flush title={`${p.for_ward ? 'Given on the ward' : p.is_discharge ? 'To take home' : 'Prescription'}, ${date(p.created_at)}`}
          actions={<span className="flex items-center gap-2"><Tag tone={p.status === 'cancelled' ? 'neutral' : p.status === 'dispensed' ? 'good' : 'info'}>{p.status_label}</Tag>
            {doctor && p.status === 'active' && <Button small look="quiet" onClick={() => withReason('Cancel this prescription?', 'Cancel prescription', (a) => api.post(`prescriptions/${p.id}/cancel/`, a), 'Prescription cancelled')}>Cancel</Button>}</span>}>
          <Table caption="Medicines" rows={p.items} empty="" columns={[
            ['Medicine', (i) => <span className={i.stopped_at ? 'line-through' : ''}><b>{i.medicine_name}</b> {i.high_alert && <Tag tone="bad">High-alert</Tag>}</span>],
            ['Directions', (i) => <>{i.dose}, {i.frequency_label.toLowerCase()}, {i.route_label.toLowerCase()}, {i.days} days{i.instructions && <span className="block text-sm text-muted">{i.instructions}</span>}</>],
            ['Given out', (i) => `${i.quantity_dispensed} of ${i.quantity}`],
            ['', (i) => i.stopped_at ? `Stopped: ${i.stop_reason}` : doctor && p.status !== 'cancelled' && treating && <Button small look="quiet" onClick={() => withReason(`Stop ${i.medicine_name}?`, 'Stop medicine', (a) => api.post(`prescriptions/${p.id}/stop_item/`, { ...a, item: i.id }), 'Medicine stopped')}>Stop</Button>],
          ]} />
          {p.override_warnings.length > 0 && <div className="border-t border-line p-4"><p className="font-bold">Warnings accepted by {p.prescriber_name}</p>{p.override_warnings.map((w) => <p key={w}>{w}</p>)}<p>Reason: {p.override_reason}</p></div>}
        </Panel>
      )) : <Panel><p className="text-muted">Nothing prescribed.</p></Panel>}
    </div>
  )
}

const PER_DAY = { OD: 1, BD: 2, TDS: 3, QDS: 4, NOCTE: 1 }
const FREQUENCY = [['OD', 'Once a day'], ['BD', 'Twice a day'], ['TDS', 'Three times a day'], ['QDS', 'Four times a day'], ['NOCTE', 'At night'], ['WEEKLY', 'Once a week'], ['PRN', 'Only when needed'], ['STAT', 'One dose now']]
const ROUTE = [['oral', 'By mouth'], ['iv', 'Into a vein'], ['im', 'Into a muscle'], ['sc', 'Under the skin'], ['inhaled', 'Breathed in'], ['topical', 'On the skin'], ['eye', 'In the eye'], ['ear', 'In the ear'], ['rectal', 'Rectal']]
const newItem = () => ({ key: crypto.randomUUID(), medicine: '', dose: '', route: 'oral', frequency: 'OD', days: 5, quantity: 5, instructions: '' })

function Prescribe({ v, onClose }) {
  const medicines = useGet('medicines/', { is_active: true }).data || []
  const { run } = useActions()
  const [items, setItems] = useState([newItem()])
  const set = (key, patch) => setItems(items.map((i) => {
    if (i.key !== key) return i
    const next = { ...i, ...patch }
    // Suggest a quantity when the directions change. The doctor can still type over it.
    if (('frequency' in patch || 'days' in patch) && PER_DAY[next.frequency]) next.quantity = PER_DAY[next.frequency] * (Number(next.days) || 0)
    return next
  }))
  const options = choices(medicines, (m) => `${m.label}${m.stock ? `, ${m.stock} in stock` : ', out of stock'}`)
  return (
    <Dialog wide title={`Prescribe for ${v.patient.full_name}`} onClose={onClose}>
      <div className="mb-4"><AllergyBar status={v.patient.allergy_status} allergies={v.allergies} /></div>
      <Form submit="Sign prescription" onCancel={onClose}
        fields={v.status === 'admitted' ? [{ name: 'use', label: 'Where will it be taken?', type: 'select', required: true, value: 'ward', options: [['ward', 'On the ward, given by nurses'], ['home', 'At home, after discharge']] }] : []}
        onSubmit={async ({ use }) => {
          const body = { items: items.map(({ key: _, ...i }) => i), for_ward: use === 'ward', is_discharge: use === 'home' }
          const r = await run((x) => api.post(`visits/${v.id}/prescribe/`, { ...body, ...x }), { done: 'Prescription signed', overrideKey: 'reason:override_reason', confirmLabel: 'Prescribe with this reason', quiet: true })
          if (r) onClose()
        }}>
        {items.map((i, n) => {
          const field = (f) => <Field key={f.name} field={{ required: true, ...f }} value={i[f.name]} onChange={(x) => set(i.key, { [f.name]: x })} />
          return (
            <fieldset key={i.key} className="rounded-md border border-line p-4">
              <legend className="px-1 font-display font-extrabold">Medicine {n + 1}</legend>
              <div className="grid gap-3 sm:grid-cols-6">
                {field({ name: 'medicine', label: 'Medicine', type: 'select', options })}
                {field({ name: 'dose', label: 'Dose', third: true, maxLength: 60, placeholder: '1 tablet' })}
                {field({ name: 'frequency', label: 'How often', type: 'select', third: true, options: FREQUENCY })}
                {field({ name: 'route', label: 'How', type: 'select', third: true, options: ROUTE })}
                {field({ name: 'days', label: 'Days', type: 'number', third: true, min: 1, max: 365 })}
                {field({ name: 'quantity', label: 'Quantity to give out', type: 'number', third: true, min: 1, max: 5000 })}
                {items.length > 1 && <div className="flex items-end sm:col-span-2"><Button look="danger" onClick={() => setItems(items.filter((x) => x.key !== i.key))}><Trash2 className="size-4" aria-hidden />Remove</Button></div>}
                {field({ name: 'instructions', label: 'Instructions for the patient', required: false, maxLength: 255 })}
              </div>
            </fieldset>
          )
        })}
        <Button look="secondary" small onClick={() => setItems([...items, newItem()])}>Add another medicine</Button>
      </Form>
    </Dialog>
  )
}

function Admit({ v, onClose }) {
  const wards = useGet('wards/', { is_active: true }).data || []
  const { run } = useActions()
  return (
    <Dialog title="Admit to a ward" onClose={onClose}>
      <Form submit="Ask for a bed" onCancel={onClose} fields={[
        { name: 'reason', label: 'Why do they need to stay?', required: true, maxLength: 255 }, { name: 'preferred_ward', label: 'Ward', type: 'select', emptyLabel: 'Any suitable ward', options: choices(wards), half: true },
        { name: 'expected_discharge', label: 'Likely to go home', type: 'date', half: true, min: isoDay() },
      ]} onSubmit={async (f) => { if (await run(() => api.post(`visits/${v.id}/admit/`, f), { done: 'Bed requested', quiet: true })) onClose() }} />
    </Dialog>
  )
}

const followUp = { name: 'follow_up_on', label: 'Come back on', type: 'date', min: addDays(isoDay(), 1) }

function Finish({ v, onClose }) {
  const { run } = useActions()
  return (
    <Dialog title="Finish this visit" onClose={onClose}>
      <Form submit="Finish visit" onCancel={onClose} fields={[
        { name: 'outcome', label: 'What happens next?', type: 'select', required: true, value: 'home', options: [['home', 'Goes home'], ['follow_up', 'Goes home and comes back'], ['referred', 'Referred elsewhere'], ['against_advice', 'Leaves against advice'], ['died', 'Died']] },
        { ...followUp, required: true, show: (f) => f.outcome === 'follow_up' },
        { name: 'advice', label: 'Advice for the patient', type: 'textarea', maxLength: 4000, hint: 'The patient reads this in their account. Use plain words and say when to come back.' },
      ]} onSubmit={async (f) => { if (await run(() => api.post(`visits/${v.id}/finish/`, f), { done: 'Visit finished', quiet: true })) onClose() }} />
    </Dialog>
  )
}

function Ward({ v, doctor, run }) {
  const a = v.admission
  const { user } = useSession()
  const [dialog, setDialog] = useState(null)
  const rounds = useGet(`admissions/${a.id}/rounds/`)
  const { ask } = useActions()
  const items = v.prescriptions.filter((p) => p.for_ward && p.status !== 'cancelled').flatMap((p) => p.items)
  const discharge = () => run((x) => api.post(`admissions/${a.id}/discharge/`, x), { done: 'Patient discharged', overrideKey: 'confirm', confirmLabel: 'Discharge anyway' })
  const cancel = async () => {
    const r = await ask({ title: 'Cancel this admission?', fields: reasonField(), submit: 'Cancel admission', look: 'danger' })
    if (r) run(() => api.post(`admissions/${a.id}/cancel/`, r), { done: 'Admission cancelled' })
  }
  return (
    <div className="space-y-5">
      <Panel title={a.status_label} actions={<span className="flex gap-2">
        {doctor && a.status === 'requested' && <Button small look="danger" onClick={cancel}>Cancel admission</Button>}
        {doctor && ['admitted', 'ready'].includes(a.status) && <Button small onClick={() => setDialog('ready')}>{a.status === 'ready' ? 'Rewrite summary' : 'Write discharge summary'}</Button>}
        {a.status === 'ready' && <Button small onClick={discharge}>Patient has left</Button>}</span>}>
        <Facts items={[['Reason', a.reason], ['Doctor', a.doctor_name], ['Admitted', dateTime(a.admitted_at)], ['Likely to go home', date(a.expected_discharge)],
          ['Beds', a.stays.map((s) => `${s.bed_label}, from ${dateTime(s.start)}${s.reason ? ` (${s.reason})` : ''}`).join('\n')], ['Discharge summary', a.discharge_summary], ['Advice', a.discharge_advice], ['Left', dateTime(a.discharged_at)]]} />
      </Panel>
      <Panel title="Medicine chart" flush>
        <Table caption="Medicine chart" rows={items} empty="No ward medicines are prescribed." columns={[
          ['Medicine', (i) => <><b className={i.stopped_at ? 'line-through' : ''}>{i.medicine_name}</b> {i.high_alert && <Tag tone="bad">High-alert</Tag>}<span className="block text-muted">{i.dose}, {i.frequency_label.toLowerCase()}, {i.route_label.toLowerCase()}</span></>],
          ['Recorded doses', (i) => <ul>{(rounds.data || []).filter((r) => r.item === i.id).slice(0, 6).map((r) => <li key={r.id}>{dateTime(r.recorded_at)}: <b>{r.status_label}</b>, {r.recorded_by_name}{r.reason && ` (${r.reason})`}</li>)}</ul>],
          ['', (i) => user.role === 'nurse' && !i.stopped_at && a.status !== 'discharged' && <Button small onClick={() => setDialog(i)}>Record dose</Button>],
        ]} />
      </Panel>
      {dialog === 'ready' && (
        <Dialog wide title="Discharge summary" onClose={() => setDialog(null)}>
          <Form submit="Sign summary" initial={{ summary: a.discharge_summary, advice: a.discharge_advice, follow_up_on: a.follow_up_on }} onCancel={() => setDialog(null)} fields={[
            { name: 'summary', label: 'Summary', type: 'textarea', rows: 7, required: true, maxLength: 10000, hint: 'Reason for admission, findings, treatment, and condition now.' },
            { name: 'advice', label: 'Advice for the patient', type: 'textarea', maxLength: 4000, hint: 'The patient reads this in their account.' },
            { name: 'outcome', label: 'Outcome', type: 'select', required: true, half: true, value: 'discharged', options: [['discharged', 'Goes home'], ['referred', 'Moves to another hospital'], ['against_advice', 'Leaves against advice'], ['died', 'Died']] },
            { ...followUp, half: true },
          ]} onSubmit={async (f) => { if (await run(() => api.post(`admissions/${a.id}/ready/`, f), { done: 'Summary signed. The patient can leave.', quiet: true })) setDialog(null) }} />
        </Dialog>
      )}
      {dialog?.medicine_name && (
        <Dialog title={`Record a dose of ${dialog.medicine_name}`} onClose={() => setDialog(null)}>
          <p className="mb-4"><b>{dialog.dose}</b>, {dialog.frequency_label.toLowerCase()}, {dialog.route_label.toLowerCase()}</p>
          <Form submit="Record dose" onCancel={() => setDialog(null)} fields={[
            { name: 'number', label: 'NIC or hospital number on the wristband', required: true, autoComplete: 'off', hint: 'Scan or type it from the wristband, not from this screen.' },
            { name: 'status', label: 'What happened?', type: 'select', required: true, value: 'given', options: [['given', 'Given'], ['refused', 'Patient refused'], ['held', 'Held on purpose'], ['missed', 'Missed']] },
            { name: 'reason', label: 'Reason', required: true, show: (f) => f.status !== 'given', maxLength: 255 },
          ]} onSubmit={async (f) => {
            const r = await run((x) => api.post(`admissions/${a.id}/rounds/`, { ...f, item: dialog.id, ...x }), { done: 'Dose recorded', overrideKey: 'reason:reason', confirmLabel: 'Record this extra dose', quiet: true })
            if (r) setDialog(null)
          }} />
        </Dialog>
      )}
    </div>
  )
}
