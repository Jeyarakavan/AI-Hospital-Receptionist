import { api } from '../../lib/api'
import { useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { PatientLine } from '../../ui/PatientPicker'
import { Dialog } from '../../ui/kit'

const num = (name, label, min, max, step = 1) => ({ name, label, type: 'number', third: true, min, max, step, inputMode: 'decimal' })
export const vitalFields = [
  num('temperature', 'Temperature (°C)', 25, 45, 0.1), num('pulse', 'Pulse (per min)', 0, 300), num('respiratory_rate', 'Breaths (per min)', 0, 120),
  num('systolic', 'Blood pressure, upper', 0, 320), num('diastolic', 'Blood pressure, lower', 0, 220), num('spo2', 'Oxygen level (%)', 20, 100),
  { name: 'consciousness', label: 'Awareness', type: 'select', third: true, emptyValue: '', emptyLabel: 'Not checked', options: [['A', 'Alert'], ['C', 'New confusion'], ['V', 'Responds to voice'], ['P', 'Responds to pain'], ['U', 'Unresponsive']] },
  num('pain', 'Pain (0 to 10)', 0, 10), num('glucose', 'Blood glucose (mmol/L)', 0, 99, 0.1),
  num('weight', 'Weight (kg)', 0, 500, 0.1), num('height', 'Height (cm)', 20, 260, 0.1),
  { name: 'on_oxygen', label: 'Breathing extra oxygen', type: 'checkbox' },
  { name: 'spo2_scale_2', label: 'A doctor set an oxygen target of 88 to 92%', type: 'checkbox' },
  { name: 'pregnant', label: 'Pregnant', type: 'checkbox', hint: 'The NEWS2 warning score is not used in pregnancy.' },
]
// Send only what was measured.
const measured = (v) => Object.fromEntries(Object.entries(v).filter(([, x]) => x !== null && x !== '' && x !== false))

export function TriageDialog({ visit, onClose }) {
  const { run } = useActions()
  return (
    <Dialog wide title={`Triage number ${visit.token}`} onClose={onClose}>
      <div className="mb-4"><PatientLine p={visit.patient} /><p>{visit.complaint}</p></div>
      <Form submit="Save triage" onCancel={onClose}
        fields={[...vitalFields, { heading: 'How soon must a doctor see them?' },
          { name: 'category', label: 'Priority', type: 'select', required: true, half: true, options: [['red', 'Red: see now'], ['yellow', 'Yellow: see soon'], ['green', 'Green: can wait']] },
          { name: 'note', label: 'Triage note', half: true, maxLength: 255 }]}
        onSubmit={async ({ category, note, ...v }) => {
          const vitals = measured(v)
          const r = await run((x) => api.post(`visits/${visit.id}/triage/`, { category, note, vitals: Object.keys(vitals).length ? vitals : null, ...x }),
            { done: 'Triage saved', overrideKey: 'reason:note', confirmLabel: 'Keep this priority', quiet: true })
          if (r) onClose()
        }} />
    </Dialog>
  )
}

export function VitalsDialog({ visit, onClose }) {
  const { run } = useActions()
  return (
    <Dialog wide title="Record vital signs" onClose={onClose}>
      <div className="mb-4"><PatientLine p={visit.patient} /></div>
      <Form submit="Save vital signs" onCancel={onClose} fields={vitalFields}
        onSubmit={async (v) => { if (await run(() => api.post(`visits/${visit.id}/vitals/`, measured(v)), { done: 'Vital signs saved', quiet: true })) onClose() }} />
    </Dialog>
  )
}
