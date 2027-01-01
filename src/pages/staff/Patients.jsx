import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { UserPlus } from 'lucide-react'
import { api } from '../../lib/api'
import { useGet } from '../../lib/data'
import { ageSex, date, dateTime, isoDay, patientNo, phn } from '../../lib/format'
import { useSession } from '../../lib/session'
import { reasonField, useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { useDebounced } from '../../ui/PatientPicker'
import { Alert, Button, Dialog, Empty, Facts, Loaded, Page, Panel, Table, Tag } from '../../ui/kit'
import { BookDialog, WalkInDialog } from './FrontDesk'

const BLOOD = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-'].map((b) => [b, b])
const known = (v) => !v.is_unidentified
const noCard = (v) => known(v) && !v.nic
const patientFields = [
  { name: 'is_unidentified', label: 'Nobody knows who this person is', type: 'checkbox', hint: 'For emergencies. Add the details when you learn them.' },
  { name: 'nic', label: 'NIC number', maxLength: 20, show: known, autoComplete: 'off', hint: 'The key to the health record: 12 digits, or 9 digits and V or X. Needed from age 16, unless you give a reason below.' },
  { name: 'full_name', label: 'Full name', required: true, maxLength: 150, hint: 'As written on the ID. For an unknown person, use a short description.' },
  { name: 'date_of_birth', label: 'Date of birth', type: 'date', half: true, max: isoDay(), hint: 'Left empty, it is read from the NIC.' },
  { name: 'sex', label: 'Sex', type: 'select', half: true, emptyValue: '', hint: 'Left empty, it is read from the NIC.', options: [['female', 'Female'], ['male', 'Male'], ['other', 'Other'], ['unknown', 'Unknown']] },
  { name: 'dob_is_estimated', label: 'The date of birth is an estimate', type: 'checkbox' },
  { heading: 'If there is no NIC', show: noCard },
  { name: 'guardian_name', label: "Parent or guardian's name", half: true, maxLength: 150, show: noCard },
  { name: 'guardian_nic', label: "Parent or guardian's NIC", half: true, maxLength: 20, show: noCard, hint: 'For children under 16.' },
  { name: 'passport', label: 'Passport number', half: true, maxLength: 20, show: noCard, hint: 'For visitors from abroad.' },
  { name: 'no_nic_reason', label: 'Other reason', half: true, maxLength: 150, show: noCard, hint: 'For example: card lost. Nobody is refused care for this.' },
  { heading: 'Contact' },
  { name: 'phone', label: 'Phone', type: 'tel', half: true, maxLength: 20 },
  { name: 'address', label: 'Address', maxLength: 255 },
  { name: 'email', label: 'Email', type: 'email', half: true },
  { name: 'blood_group', label: 'Blood group', type: 'select', half: true, options: BLOOD, emptyLabel: 'Not known', emptyValue: '' },
  { heading: 'Who should we call in an emergency?' },
  { name: 'emergency_contact_name', label: 'Name', third: true, maxLength: 150 },
  { name: 'emergency_contact_relation', label: 'Relationship', third: true, maxLength: 50 },
  { name: 'emergency_contact_phone', label: 'Phone', type: 'tel', third: true, maxLength: 20 },
]

export function PatientDialog({ patient, onClose, onSaved }) {
  const { run } = useActions()
  return (
    <Dialog wide title={patient ? 'Edit patient details' : 'Register a patient'} onClose={onClose}>
      <Form initial={patient} fields={patientFields} submit={patient ? 'Save details' : 'Register patient'} onCancel={onClose}
        onSubmit={async (v) => {
          const saved = await run((x) => (patient ? api.patch(`patients/${patient.id}/`, { ...v, ...x }) : api.post('patients/', { ...v, ...x })),
            { done: patient ? 'Details saved' : 'Patient registered', overrideKey: 'confirm_new', confirmLabel: 'I have checked, save it', quiet: true })
          if (saved) { onClose(); onSaved?.(saved) }
        }} />
    </Dialog>
  )
}

export function Patients() {
  const [text, setText] = useState('')
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()
  const search = useDebounced(text.trim())
  const query = useGet('patients/', { search }, { placeholderData: (old) => old })
  return (
    <Page title="Patients" intro="Search first. Registering someone twice splits their medical history."
      actions={<Button onClick={() => setAdding(true)}><UserPlus className="size-5" aria-hidden />Register a patient</Button>}>
      <div className="max-w-lg">
        <label htmlFor="find" className="mb-1 block font-bold">Find a patient</label>
        <input id="find" type="search" className="control" placeholder="NIC number, name, hospital number or phone" value={text} onChange={(e) => setText(e.target.value)} />
      </div>
      <Panel flush>
        <Loaded query={query}>
          {(d) => (
            <>
              <Table caption="Patients" rows={d.results} empty="Nobody matches. Check the spelling, or register a new patient." columns={[
                ['Name', (p) => <Link className="font-bold text-plum underline" to={`/staff/patients/${p.id}`}>{p.full_name}</Link>],
                ['NIC', (p) => <span className="whitespace-nowrap tabular-nums">{p.nic || (p.guardian_nic ? `Guardian: ${p.guardian_nic}` : 'None')}</span>],
                ['Born', (p) => (p.date_of_birth ? `${date(p.date_of_birth)}${p.dob_is_estimated ? ' (estimate)' : ''}` : 'Unknown')],
                ['Age and sex', (p) => ageSex(p)],
                ['Phone', (p) => p.phone || 'None'],
              ]} />
              {d.count > d.results.length && <p className="border-t border-line p-4 text-muted">Showing {d.results.length} of {d.count}. Search to narrow the list.</p>}
            </>
          )}
        </Loaded>
      </Panel>
      {adding && <PatientDialog onClose={() => setAdding(false)} onSaved={(p) => navigate(`/staff/patients/${p.id}`)} />}
    </Page>
  )
}

/** Always shown before treatment. "Not asked" must never look the same as "none". */
export function AllergyBar({ status, allergies }) {
  if (status === 'recorded')
    return <Alert tone="bad" title={`Allergies: ${allergies.filter((a) => a.is_active !== false).map((a) => `${a.substance} (${[a.severity, a.reaction.toLowerCase()].filter(Boolean).join(', ')})`).join('; ')}`} />
  if (status === 'none') return <Alert tone="neutral" title="No known allergies" />
  return <Alert tone="warn" title="Nobody has asked about allergies yet">Ask the patient and record the answer before prescribing.</Alert>
}

export function AllergyPanel({ patientId, status, allergies }) {
  const { run, ask } = useActions()
  const base = `patients/${patientId}`
  const add = async () => {
    const v = await ask({
      title: 'Add an allergy', submit: 'Add allergy',
      fields: [
        { name: 'substance', label: 'Allergic to', required: true, maxLength: 120, hint: 'For a medicine family, write the family name, such as Penicillin.' },
        { name: 'reaction', label: 'What happens?', maxLength: 200 },
        { name: 'severity', label: 'How serious?', type: 'select', required: true, value: 'moderate', options: [['mild', 'Mild'], ['moderate', 'Moderate'], ['severe', 'Severe']] },
      ],
    })
    if (v) run(() => api.post(`${base}/allergies/`, v), { done: 'Allergy added' })
  }
  const remove = async (a) => {
    const v = await ask({ title: `Remove ${a.substance}?`, text: 'It stays in the history with your reason. If no allergies are left, someone must ask the patient again.', fields: reasonField(), submit: 'Remove allergy', look: 'danger' })
    if (v) run(() => api.post(`${base}/remove_allergy/`, { ...v, allergy: a.id }), { done: 'Allergy removed' })
  }
  return (
    <Panel title="Allergies" actions={<span className="flex gap-2">
      {status === 'not_asked' && <Button small look="secondary" onClick={() => run(() => api.post(`${base}/no_allergies/`), { done: 'Saved: no known allergies' })}>No known allergies</Button>}
      <Button small look="secondary" onClick={add}>Add</Button></span>}>
      {allergies.length ? (
        <ul className="space-y-2">{allergies.map((a) => (
          <li key={a.id} className="flex items-start justify-between gap-3">
            <span className={a.is_active ? '' : 'text-muted line-through'}><b>{a.substance}</b>, {a.severity}{a.reaction && `. ${a.reaction}`}</span>
            {a.is_active && <Button small look="quiet" onClick={() => remove(a)}>Remove<span className="sr-only"> {a.substance}</span></Button>}
          </li>
        ))}</ul>
      ) : <p className="text-muted">{status === 'none' ? 'No known allergies.' : 'Not asked yet.'}</p>}
    </Panel>
  )
}

const VISIT_TONE = { finished: 'neutral', cancelled: 'neutral' }

export function PatientPage() {
  const { id } = useParams()
  const { user } = useSession()
  const clinical = ['doctor', 'nurse'].includes(user.role)
  const query = useGet(clinical ? `patients/${id}/chart/` : `patients/${id}/`)
  const appointments = useGet('appointments/', { patient: id })
  const { run, ask } = useActions()
  const [dialog, setDialog] = useState(null)
  const close = () => setDialog(null)
  const addCondition = async () => {
    const v = await ask({
      title: 'Add a long-term condition', submit: 'Add condition',
      fields: [{ name: 'name', label: 'Condition', required: true, maxLength: 150 }, { name: 'since', label: 'Since', type: 'date', max: isoDay() }, { name: 'notes', label: 'Notes', maxLength: 255 }],
    })
    if (v) run(() => api.post(`patients/${id}/conditions/`, v), { done: 'Condition added' })
  }
  const disconnect = async () => {
    const v = await ask({ title: 'Disconnect the online account?', text: 'The account is closed. The health record stays. The patient can then sign up again and show their card.', fields: reasonField(), submit: 'Disconnect account', look: 'danger' })
    if (v) run(() => api.post(`patients/${id}/disconnect_account/`, v), { done: 'Account disconnected' })
  }
  return (
    <Loaded query={query}>
      {(data) => {
        const p = clinical ? data.patient : data
        return (
          <Page title={p.full_name} intro={`${patientNo(p)}, ${ageSex(p)}${p.date_of_birth ? `, born ${date(p.date_of_birth)}` : ''}`}
            actions={<><Button look="secondary" onClick={() => setDialog('edit')}>Edit details</Button><Button look="secondary" onClick={() => setDialog('book')}>Book appointment</Button><Button onClick={() => setDialog('walkin')}>Start a visit</Button></>}>
            {p.deceased_at && <Alert tone="neutral" title={`Died on ${date(p.deceased_at)}`} />}
            {p.has_portal && !p.id_checked_at && (
              <Alert tone="warn" title="Check the NIC card">
                <p>This person registered online. Compare the card with {p.nic || p.passport} and the face in front of you. Until then, their account cannot open health information.</p>
                <p className="mt-3 flex flex-wrap gap-2">
                  <Button small onClick={() => run(() => api.post(`patients/${id}/confirm_id/`), { done: 'Identity confirmed' })}>The card is theirs</Button>
                  {user.role === 'receptionist' && <Button small look="danger" onClick={disconnect}>This is not their account</Button>}
                </p>
              </Alert>
            )}
            {p.is_unidentified && <Alert tone="warn" title="This person is not identified yet">Add their name and date of birth as soon as you know them.</Alert>}
            {clinical && <AllergyBar status={p.allergy_status} allergies={data.allergies} />}
            <div className="grid items-start gap-5 lg:grid-cols-2">
              <Panel title="Details">
                <Facts items={[['Phone', p.phone], ['Email', p.email], ['NIC', p.nic], ['Hospital number', phn(p.phn)], ['Passport', p.passport], ['Parent or guardian', [p.guardian_name, p.guardian_nic].filter(Boolean).join(', ')], ['Why no NIC', p.no_nic_reason], ['Blood group', p.blood_group], ['Address', p.address],
                  ['Emergency contact', [p.emergency_contact_name, p.emergency_contact_relation, p.emergency_contact_phone].filter(Boolean).join(', ')], ['Patient account', p.has_portal ? 'Connected' : 'Not connected']]} />
              </Panel>
              <Panel title="Appointments" flush>
                <Loaded query={appointments}>
                  {(d) => <Table caption="Appointments" rows={d.results} empty="No appointments." columns={[['When', (a) => dateTime(a.start)], ['Doctor', (a) => a.doctor_name], ['Status', (a) => a.status_label]]} />}
                </Loaded>
              </Panel>
              {clinical && <AllergyPanel patientId={p.id} status={p.allergy_status} allergies={data.allergies} />}
              {clinical && (
                <Panel title="Long-term conditions" actions={<Button small look="secondary" onClick={addCondition}>Add</Button>}>
                  {data.conditions.length ? <ul className="space-y-1">{data.conditions.map((c) => <li key={c.id}><b>{c.name}</b>{c.since && `, since ${date(c.since)}`}{c.notes && `. ${c.notes}`}</li>)}</ul> : <p className="text-muted">None recorded.</p>}
                </Panel>
              )}
            </div>
            {clinical && (
              <Panel title="Visits" flush>
                {data.visits.length ? (
                  <Table caption="Visits" rows={data.visits} columns={[
                    ['Date', (v) => <Link className="font-bold text-plum underline" to={`/staff/visits/${v.id}`}>{dateTime(v.created_at)}</Link>],
                    ['Came for', (v) => <>{v.complaint}<span className="block text-sm text-muted">{v.kind_label}, {v.department_name}{v.doctor_name && `, ${v.doctor_name}`}</span></>],
                    ['Diagnosis', (v) => v.diagnoses.map((d) => d.name).join(', ') || 'None yet'],
                    ['Status', (v) => <Tag tone={VISIT_TONE[v.status] || 'info'}>{v.outcome_label || v.status_label}</Tag>],
                  ]} />
                ) : <Empty>This is the first visit.</Empty>}
              </Panel>
            )}
            {dialog === 'edit' && <PatientDialog patient={p} onClose={close} />}
            {dialog === 'book' && <BookDialog patient={p} onClose={close} />}
            {dialog === 'walkin' && <WalkInDialog patient={p} onClose={close} />}
          </Page>
        )
      }}
    </Loaded>
  )
}
