import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet } from '../../lib/data'
import { ageSex, date, dateTime, patientNo } from '../../lib/format'
import { useSession } from '../../lib/session'
import { useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { PatientLine } from '../../ui/PatientPicker'
import { Button, Dialog, Loaded, Page, Panel, Table, Tag } from '../../ui/kit'

const LOOK = { ready: 'border-green bg-white', cleaning: 'border-dashed border-muted bg-floor', maintenance: 'border-dashed border-muted bg-floor text-muted', occupied: 'border-plum bg-plum-soft' }
const WORD = { ready: 'Free', cleaning: 'Needs cleaning', maintenance: 'Out of use' }

export default function Wards() {
  const { user } = useSession()
  const clinical = ['nurse', 'doctor'].includes(user.role)
  const query = useGet('admissions/board/', undefined, { refetchInterval: 30_000 })
  const { run } = useActions()
  const [placing, setPlacing] = useState(null)
  return (
    <Page title="Wards and beds">
      <Loaded query={query}>
        {({ wards, waiting }) => (
          <>
            {waiting.length > 0 && (
              <Panel title="Waiting for a bed" flush>
                <Table caption="Waiting for a bed" rows={waiting} columns={[
                  ['Patient', (a) => <PatientLine p={a.patient} />], ['Reason', (a) => a.reason], ['Ward', (a) => a.preferred_ward_name || 'Any'],
                  ['Asked for', (a) => <>{dateTime(a.created_at)}<span className="block text-sm text-muted">{a.doctor_name}</span></>],
                  ['', (a) => clinical && <Button small onClick={() => setPlacing({ admission: a.id, patient: a.patient })}>Choose a bed</Button>],
                ]} />
              </Panel>
            )}
            {wards.map((w) => {
              const used = w.beds.filter((b) => b.status === 'occupied').length
              return (
                <Panel key={w.id} title={w.name} actions={<span className="text-muted">{used} of {w.beds.length} in use{w.sex !== 'any' && `, ${w.sex} ward`}</span>}>
                  <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    {w.beds.map((b) => (
                      <li key={b.id} className={`flex min-h-32 flex-col gap-1 rounded-md border-2 p-3 ${LOOK[b.status]}`}>
                        <div className="flex items-baseline justify-between"><b className="font-display text-xl font-extrabold">{b.label}</b>{b.status !== 'occupied' ? <span>{WORD[b.status]}</span> : b.admission_status === 'ready' && <Tag tone="good">Ready to leave</Tag>}</div>
                        {b.status === 'occupied' && !b.patient && <span>In use</span>}
                        {b.patient && (
                          <div className="text-sm">
                            {clinical ? <Link to={`/staff/visits/${b.visit}`} className="text-base font-bold text-plum underline">{b.patient.full_name}</Link> : <b className="text-base">{b.patient.full_name}</b>}
                            <p>{patientNo(b.patient)}</p><p>{ageSex(b.patient)}</p><p className="text-muted">{b.doctor_name}</p>{b.expected_discharge && <p className="text-muted">Likely home {date(b.expected_discharge)}</p>}
                          </div>
                        )}
                        <div className="mt-auto pt-1">
                          {b.patient && clinical && b.admission_status === 'admitted' && <Button small look="quiet" onClick={() => setPlacing({ admission: b.admission, patient: b.patient, move: true })}>Move</Button>}
                          {['cleaning', 'maintenance'].includes(b.status) && ['nurse', 'admin'].includes(user.role) && <Button small look="secondary" onClick={() => run(() => api.post(`bed-status/${b.id}/status/`, { status: 'ready' }), { done: `Bed ${b.label} is ready` })}>Ready to use</Button>}
                          {b.status === 'ready' && ['nurse', 'admin'].includes(user.role) && <Button small look="quiet" onClick={() => run(() => api.post(`bed-status/${b.id}/status/`, { status: 'maintenance' }), { done: `Bed ${b.label} is out of use` })}>Take out of use</Button>}
                        </div>
                      </li>
                    ))}
                  </ul>
                </Panel>
              )
            })}
            {placing && <BedDialog {...placing} wards={wards} onClose={() => setPlacing(null)} />}
          </>
        )}
      </Loaded>
    </Page>
  )
}

function BedDialog({ admission, patient, move, wards, onClose }) {
  const { run } = useActions()
  const free = wards.flatMap((w) => w.beds.filter((b) => b.status === 'ready').map((b) => [b.id, `${w.name} ${b.label}${w.sex !== 'any' ? ` (${w.sex} ward)` : ''}`]))
  return (
    <Dialog title={move ? 'Move to another bed' : 'Choose a bed'} onClose={onClose}>
      <div className="mb-4"><PatientLine p={patient} /></div>
      <Form submit={move ? 'Move patient' : 'Give this bed'} onCancel={onClose} fields={[
        { name: 'bed', label: 'Free bed', type: 'select', required: true, options: free }, { name: 'reason', label: move ? 'Why are they moving?' : 'Note', required: !!move, maxLength: 255 },
      ]} onSubmit={async (v) => {
        const r = await run((x) => api.post(`admissions/${admission}/assign_bed/`, { ...v, ...x }), { done: move ? 'Patient moved' : 'Patient is on the ward', overrideKey: 'reason:reason', confirmLabel: 'Use this bed', quiet: true })
        if (r) onClose()
      }} />
    </Dialog>
  )
}
