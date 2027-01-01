import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { choices, useGet } from '../../lib/data'
import { dateTime, money as format } from '../../lib/format'
import { useSession } from '../../lib/session'
import { reasonField, useActions } from '../../ui/actions'
import { PatientLine, useDebounced } from '../../ui/PatientPicker'
import { Button, Loaded, Logo, Page, Panel, Table, Tabs, Tag } from '../../ui/kit'
import { useHospital } from '../public/Site'

const METHODS = [['cash', 'Cash'], ['card', 'Card'], ['transfer', 'Bank transfer'], ['insurance', 'Insurance']]
const useMoney = () => {
  const currency = useHospital().data?.hospital.currency
  return (v) => format(v, currency)
}

export function Bills() {
  const [status, setStatus] = useState('open')
  const [text, setText] = useState('')
  const search = useDebounced(text.trim())
  const money = useMoney()
  const query = useGet('invoices/', { status, search }, { refetchInterval: 30_000 })
  return (
    <Page title="Bills" intro="Charges are added by the clinic, laboratory, pharmacy and wards as they work.">
      <div className="max-w-md"><label htmlFor="bill" className="mb-1 block font-bold">Find a patient</label><input id="bill" type="search" className="control" placeholder="Name or health number" value={text} onChange={(e) => setText(e.target.value)} /></div>
      <Tabs label="Bills" value={status} onChange={setStatus} tabs={[['open', 'Open'], ['final', 'Closed']]} />
      <Panel flush>
        <Loaded query={query}>
          {(d) => <Table caption="Bills" rows={d.results} empty="No bills here." columns={[
            ['Bill', (i) => <><Link className="font-bold text-plum underline" to={`/staff/billing/${i.id}`}>{i.number}</Link><span className="block text-sm text-muted">{dateTime(i.created_at)}</span></>],
            ['Patient', (i) => <PatientLine p={i.patient} />], ['Visit', (i) => <>{i.visit_kind}{i.visit_open && <span className="block text-sm text-muted">Still in the hospital</span>}</>],
            ['Total', (i) => <span className="tabular-nums">{money(i.total)}</span>], ['To pay', (i) => Number(i.balance) > 0 ? <b className="tabular-nums">{money(i.balance)}</b> : <Tag tone="good">Paid</Tag>],
          ]} />}
        </Loaded>
      </Panel>
    </Page>
  )
}

export function Bill() {
  const { id } = useParams()
  const { user } = useSession()
  const cashier = user.role === 'cashier'
  const query = useGet(`invoices/${id}/`)
  const services = useGet('services/', { is_active: true }).data
  const hospital = useHospital().data?.hospital
  const money = useMoney()
  const { run, ask } = useActions()
  const act = async (name, question, done) => {
    const v = question ? await ask(question) : {}
    if (v) run(() => api.post(`invoices/${id}/${name}/`, v), { done })
  }
  const amount = (label, value) => ({ name: 'amount', label, type: 'number', required: true, min: 0.01, step: 0.01, value })
  const method = { name: 'method', label: 'Method', type: 'select', required: true, value: 'cash', options: METHODS }
  return (
    <Loaded query={query}>
      {(i) => {
        const open = i.status === 'open', due = Number(i.balance)
        return (
          <Page title={i.number} intro={`${i.visit_kind} visit, ${dateTime(i.created_at)}`} actions={<>
            <Button look="secondary" onClick={() => window.print()}>Print</Button>
            {cashier && due > 0 && <Button onClick={() => act('pay', { title: 'Take a payment', text: `${money(due)} to pay.`, submit: 'Record payment', fields: [amount('Amount', due), method, { name: 'reference', label: 'Reference', maxLength: 80, hint: 'Card slip, transfer or claim number.' }] }, 'Payment recorded')}>Take a payment</Button>}
          </>}>
            <div className="hidden print:block"><Logo name={hospital?.name} /><p>{hospital?.address}, {hospital?.phone}</p></div>
            <Panel><div className="flex flex-wrap items-center justify-between gap-4"><PatientLine p={i.patient} /><div className="text-right"><p className="text-muted">{due > 0 ? 'To pay' : 'Paid in full'}</p><p className="font-display text-3xl font-extrabold tabular-nums">{money(i.balance)}</p></div></div></Panel>
            <Panel title="Charges" flush actions={cashier && open && <span className="flex flex-wrap gap-2">
              <Button small look="secondary" onClick={() => act('add_service', { title: 'Add a charge', submit: 'Add charge', fields: [{ name: 'service', label: 'Service', type: 'select', required: true, options: choices(services, (s) => `${s.name}, ${money(s.price)}`) }, { name: 'quantity', label: 'How many?', type: 'number', required: true, min: 1, value: 1 }] }, 'Charge added')}>Add a charge</Button>
              <Button small look="secondary" onClick={() => act('discount', { title: 'Give a discount', submit: 'Give discount', fields: [amount('Amount'), ...reasonField()] }, 'Discount given')}>Discount</Button></span>}>
              <Table caption="Charges" rows={i.lines} empty="No charges yet." columns={[
                ['Charge', (l) => <span className={l.voided_at ? 'text-muted line-through' : ''}>{l.description}</span>], ['Type', (l) => l.kind_label], ['Quantity', (l) => l.quantity], ['Each', (l) => money(l.unit_price)], ['Amount', (l) => <span className={`tabular-nums ${l.voided_at ? 'text-muted line-through' : ''}`}>{money(l.amount)}</span>],
                ['', (l) => l.voided_at ? `Removed: ${l.void_reason}` : cashier && open && <Button small look="quiet" onClick={async () => { const v = await ask({ title: `Remove ${l.description}?`, fields: reasonField(), submit: 'Remove charge', look: 'danger' }); if (v) run(() => api.post(`invoices/${id}/remove_line/`, { ...v, line: l.id }), { done: 'Charge removed' }) }}>Remove</Button>],
              ]} />
              <dl className="ml-auto w-full max-w-xs space-y-1 p-4 tabular-nums">{[['Total', i.total], ['Paid', i.paid], ['To pay', i.balance]].map(([k, v]) => <div key={k} className="flex justify-between font-bold"><dt>{k}</dt><dd>{money(v)}</dd></div>)}</dl>
            </Panel>
            <Panel title="Payments" flush actions={cashier && Number(i.paid) > 0 && <Button small look="danger" onClick={() => act('refund', { title: 'Refund money', text: `${money(i.paid)} was paid.`, submit: 'Record refund', look: 'danger', fields: [amount('Amount'), method, ...reasonField()] }, 'Refund recorded')}>Refund</Button>}>
              <Table caption="Payments" rows={i.payments} empty="Nothing paid yet." columns={[['When', (p) => dateTime(p.created_at)], ['Amount', (p) => <b className="tabular-nums">{money(p.amount)}</b>], ['Method', (p) => p.method_label], ['Details', (p) => [p.reference, p.reason].filter(Boolean).join(', ')], ['Taken by', (p) => p.received_by_name]]} />
            </Panel>
            {cashier && open && <div className="no-print flex flex-wrap items-center gap-3"><Button look="secondary" disabled={i.visit_open} onClick={() => act('finalise', { title: 'Close this bill?', text: 'It opens again by itself if a new charge arrives.', submit: 'Close bill' }, 'Bill closed')}>Close bill</Button>{i.visit_open && <span className="text-muted">You can close it when the visit is finished. Part payments are fine now.</span>}</div>}
          </Page>
        )
      }}
    </Loaded>
  )
}
