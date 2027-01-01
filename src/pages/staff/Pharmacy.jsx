import { useState } from 'react'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { addDays, date, dateTime, isoDay, money } from '../../lib/format'
import { useSession } from '../../lib/session'
import { useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { PatientLine } from '../../ui/PatientPicker'
import { Alert, Button, Dialog, Loaded, Page, Panel, Table, Tabs, Tag } from '../../ui/kit'
import { AllergyBar } from './Patients'
import { useHospital } from '../public/Site'

export function Pharmacy() {
  const query = useGet('prescriptions/waiting/', undefined, { refetchInterval: 20_000 })
  const [giving, setGiving] = useState(null)
  return (
    <Page title="Prescriptions" intro="Oldest first. Check the patient's name and health number before you hand anything over.">
      <Panel flush>
        <Loaded query={query}>
          {(rows) => (
            <Table caption="Prescriptions waiting" rows={rows} empty="No prescriptions are waiting." columns={[
              ['Patient', (p) => <PatientLine p={p.patient} />],
              ['Medicines', (p) => <ul>{p.items.map((i) => <li key={i.id} className={i.stopped_at ? 'line-through' : ''}>{i.medicine_name}, {i.quantity - i.quantity_dispensed} to give {i.high_alert && <Tag tone="bad">High-alert</Tag>}</li>)}</ul>],
              ['For', (p) => (p.for_ward ? 'Ward' : p.is_discharge ? 'Going home' : 'Outpatient')],
              ['Signed', (p) => <>{dateTime(p.created_at)}<span className="block text-sm text-muted">{p.prescriber_name}</span></>],
              ['', (p) => <Button small onClick={() => setGiving(p)}>Give out</Button>],
            ]} />
          )}
        </Loaded>
      </Panel>
      {giving && <GiveOut p={giving} onClose={() => setGiving(null)} />}
    </Page>
  )
}

function GiveOut({ p, onClose }) {
  const safety = useGet(`patients/${p.patient.id}/safety/`)
  const medicines = useGet('medicines/')
  const { run } = useActions()
  const items = p.items.filter((i) => !i.stopped_at && i.quantity > i.quantity_dispensed)
  return (
    <Dialog wide title="Give out medicines" onClose={onClose}>
      <div className="space-y-4">
        <PatientLine p={p.patient} />
        <Loaded query={safety}>{(s) => <AllergyBar status={s.allergy_status} allergies={s.allergies} />}</Loaded>
        {p.override_warnings.length > 0 && <Alert tone="warn" title="The doctor accepted a warning">{p.override_warnings.map((w) => <p key={w}>{w}</p>)}<p>Reason: {p.override_reason}</p></Alert>}
        <Loaded query={medicines}>
          {(rows) => {
            const stock = (i) => rows.find((m) => m.id === i.medicine)?.stock || 0
            return (
              <Form submit="Give out" onCancel={onClose} fields={items.map((i) => ({
                name: `i${i.id}`, type: 'number', required: true, min: 0, max: i.quantity - i.quantity_dispensed, value: Math.min(i.quantity - i.quantity_dispensed, stock(i)), label: `${i.medicine_name}${i.high_alert ? ' (high-alert: ask a colleague to check)' : ''}`,
                hint: `${i.dose}, ${i.frequency_label.toLowerCase()}, ${i.route_label.toLowerCase()}, ${i.days} days. ${i.instructions} ${i.quantity - i.quantity_dispensed} to give, ${stock(i)} in stock.`,
              }))} onSubmit={async (v) => {
                const quantities = Object.fromEntries(Object.entries(v).map(([k, n]) => [k.slice(1), n]))
                if (await run(() => api.post(`prescriptions/${p.id}/dispense/`, { quantities }), { done: 'Medicines given out', quiet: true })) onClose()
              }} />
            )
          }}
        </Loaded>
      </div>
    </Dialog>
  )
}

const FORMS = ['tablet', 'capsule', 'syrup', 'injection', 'inhaler', 'cream', 'drops', 'infusion', 'other'].map((f) => [f, f[0].toUpperCase() + f.slice(1)])

export function Stock() {
  const billing = useHospital().data?.hospital.billing_enabled
  const { user } = useSession()
  const pharmacist = user.role === 'pharmacist'
  const [tab, setTab] = useState('medicines')
  const [dialog, setDialog] = useState(null)
  const medicines = useGet('medicines/')
  const batches = useGet('batches/', { page_size: 200, ...(tab === 'expiring' && { expiring: 1 }) })
  const { run, ask } = useActions()
  const close = () => setDialog(null)
  const adjust = async (b) => {
    const v = await ask({
      title: `Adjust ${b.medicine_name}, batch ${b.batch_number}`, text: `${b.quantity} on the shelf now.`, submit: 'Save change',
      fields: [
        { name: 'kind', label: 'Why?', type: 'select', required: true, value: b.is_expired ? 'expired' : 'adjusted', options: [['adjusted', 'Count was wrong'], ['expired', 'Expired or damaged'], ['returned', 'Returned']] },
        { name: 'change', label: 'Change', type: 'number', required: true, value: b.is_expired ? -b.quantity : '', hint: 'Use a minus sign to take stock away, such as -10.' }, { name: 'reason', label: 'Details', required: true, maxLength: 255 },
      ],
    })
    if (v) run(() => api.post(`batches/${b.id}/adjust/`, v), { done: 'Stock changed' })
  }
  return (
    <Page title="Medicine stock" actions={<><Button look="secondary" onClick={() => setDialog('new')}>Add a medicine</Button>{pharmacist && <Button onClick={() => setDialog('receive')}>Receive stock</Button>}</>}>
      <Tabs label="Stock view" value={tab} onChange={setTab} tabs={[['medicines', 'Medicines'], ['batches', 'Batches'], ['expiring', 'Expiring in 90 days']]} />
      <Panel flush>
        {tab === 'medicines' ? (
          <Loaded query={medicines}>
            {(rows) => <Table caption="Medicines" rows={[...rows].sort((a, b) => (a.stock > a.reorder_level) - (b.stock > b.reorder_level))} empty="Add the first medicine." columns={[
              ['Medicine', (m) => <><b>{m.label}</b> {m.high_alert && <Tag tone="bad">High-alert</Tag>} {!m.is_active && <Tag>Not in use</Tag>}<span className="block text-sm text-muted">{[m.brand_name, m.drug_class].filter(Boolean).join(', ')}</span></>],
              ['In stock', (m) => <span className="tabular-nums">{m.stock} {m.stock <= m.reorder_level && m.is_active && <Tag tone="warn">{m.stock ? 'Low' : 'Out of stock'}</Tag>}</span>],
              ['Order again at', (m) => m.reorder_level], ...(billing ? [['Price each', (m) => money(m.unit_price)]] : []),
              ['', (m) => <Button small look="quiet" onClick={() => setDialog(m)}>Edit<span className="sr-only"> {m.label}</span></Button>],
            ]} />}
          </Loaded>
        ) : (
          <Loaded query={batches}>
            {(d) => <Table caption="Batches" rows={d.results} empty="Nothing here." columns={[
              ['Medicine', (b) => <b>{b.medicine_name}</b>], ['Batch', (b) => b.batch_number], ['Expires', (b) => <>{date(b.expires_on)} {b.is_expired && <Tag tone="bad">Expired</Tag>}</>], ['On the shelf', (b) => b.quantity], ['Supplier', (b) => b.supplier],
              ['', (b) => pharmacist && b.quantity > 0 && <Button small look="secondary" onClick={() => adjust(b)}>Adjust</Button>],
            ]} />}
          </Loaded>
        )}
      </Panel>
      {dialog === 'receive' && (
        <Dialog title="Receive stock" onClose={close}>
          <Form submit="Add to stock" onCancel={close} fields={[
            { name: 'medicine', label: 'Medicine', type: 'select', required: true, options: choices(medicines.data, 'label') }, { name: 'batch_number', label: 'Batch number', required: true, half: true, maxLength: 40 },
            { name: 'expires_on', label: 'Expiry date', type: 'date', required: true, half: true, min: addDays(isoDay(), 1) }, { name: 'quantity', label: 'Quantity', type: 'number', required: true, half: true, min: 1 }, { name: 'supplier', label: 'Supplier', half: true, maxLength: 120 },
          ]} onSubmit={async (v) => { if (await run(() => api.post('batches/', v), { done: 'Stock received', quiet: true })) close() }} />
        </Dialog>
      )}
      {dialog && dialog !== 'receive' && (
        <Dialog title={dialog === 'new' ? 'Add a medicine' : dialog.label} onClose={close}>
          <Form submit="Save medicine" onCancel={close} initial={dialog === 'new' ? { is_active: true } : dialog} fields={[
            { name: 'generic_name', label: 'Generic name', required: true, half: true, maxLength: 120 }, { name: 'brand_name', label: 'Brand', half: true, maxLength: 120 },
            { name: 'drug_class', label: 'Medicine family', maxLength: 80, hint: 'Allergy checks use this, for example Penicillin.' },
            { name: 'form', label: 'Form', type: 'select', required: true, half: true, options: FORMS }, { name: 'strength', label: 'Strength', required: true, half: true, maxLength: 40 },
            ...(billing ? [{ name: 'unit_price', label: 'Price each', type: 'number', required: true, half: true, min: 0, step: 0.01 }] : []), { name: 'reorder_level', label: 'Order again at', type: 'number', required: true, half: true, min: 0 },
            { name: 'high_alert', label: 'High-alert medicine', type: 'checkbox', hint: 'A mistake with this medicine can cause serious harm.' }, { name: 'is_active', label: 'In use', type: 'checkbox' },
          ]} onSubmit={async (v) => { if (await run(() => (dialog === 'new' ? api.post('medicines/', v) : api.patch(`medicines/${dialog.id}/`, v)), { done: 'Medicine saved', quiet: true })) close() }} />
        </Dialog>
      )}
    </Page>
  )
}
