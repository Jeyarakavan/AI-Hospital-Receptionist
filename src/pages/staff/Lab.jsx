import { useState } from 'react'
import { api } from '../../lib/api'
import { useGet } from '../../lib/data'
import { dateTime, range } from '../../lib/format'
import { useSession } from '../../lib/session'
import { reasonField, useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { PatientLine } from '../../ui/PatientPicker'
import { Button, Dialog, Loaded, Page, Panel, Table, Tabs, Tag } from '../../ui/kit'
import { ResultTable } from './Visit'

const STEPS = [['ordered', 'To collect'], ['collected', 'To test'], ['resulted', 'To check'], ['verified', 'Released']]

export default function Lab() {
  const { user } = useSession()
  const lab = user.role === 'lab'
  const [status, setStatus] = useState('ordered')
  const [dialog, setDialog] = useState(null)
  const { run, ask } = useActions()
  const query = useGet('lab-orders/', { status, page_size: 100 }, { refetchInterval: 20_000 })
  const post = (o, name, done, body) => run(() => api.post(`lab-orders/${o.id}/${name}/`, body), { done })
  const reject = async (o) => {
    const v = await ask({ title: 'Reject this sample?', text: 'The test goes back to the collection list.', fields: reasonField('What is wrong with the sample?'), submit: 'Reject sample', look: 'danger' })
    if (v) post(o, 'reject', 'Sample rejected. A new one is needed.', v)
  }
  return (
    <Page title="Tests" intro={lab ? 'Urgent tests are at the top. Doctors and patients see a result only after you release it.' : 'Released results are in the patient’s visit.'}>
      <Tabs label="Stage" value={status} onChange={setStatus} tabs={STEPS} />
      <Panel flush>
        <Loaded query={query}>
          {(d) => (
            <Table caption="Tests" rows={d.results} empty="Nothing at this stage." columns={[
              ['Patient', (o) => <PatientLine p={o.patient} />],
              ['Test', (o) => <><b>{o.test.name}</b> {o.urgent && <Tag tone="bad">Urgent</Tag>}{o.test.specimen && <span className="block text-muted">{o.test.specimen}</span>}{o.rejected_reason && o.status === 'ordered' && <span className="block text-red">New sample needed: {o.rejected_reason}</span>}</>],
              ['Ordered', (o) => <>{dateTime(o.created_at)}<span className="block text-sm text-muted">{o.ordered_by_name}</span>{o.clinical_note && <span className="block">{o.clinical_note}</span>}</>],
              ['', (o) => (
                <span className="flex flex-wrap gap-1.5">
                  {o.status === 'ordered' && user.role !== 'doctor' && <Button small onClick={() => post(o, 'collect', 'Sample recorded')}>Sample taken</Button>}
                  {lab && o.status === 'collected' && <><Button small onClick={() => setDialog(o)}>Enter results</Button><Button small look="danger" onClick={() => reject(o)}>Reject sample</Button></>}
                  {lab && o.status === 'resulted' && <Button small onClick={() => setDialog(o)}>Check and release</Button>}
                  {o.status === 'verified' && o.results.length > 0 && <Button small look="secondary" onClick={() => setDialog(o)}>View</Button>}
                </span>
              )],
            ]} />
          )}
        </Loaded>
      </Panel>
      {dialog && <ResultDialog o={dialog} onClose={() => setDialog(null)} />}
    </Page>
  )
}

function ResultDialog({ o, onClose }) {
  const { run } = useActions()
  const [editing, setEditing] = useState(o.status === 'collected')
  const old = Object.fromEntries(o.results.map((r) => [r.parameter, r.value]))
  return (
    <Dialog wide title={o.test.name} onClose={onClose}>
      <div className="mb-4"><PatientLine p={o.patient} /></div>
      {editing ? (
        <Form submit="Save for checking" onCancel={onClose} initial={{ comment: o.comment }}
          fields={[...o.test.parameters.map((p) => ({ name: `p${p.id}`, value: old[p.id], label: `${p.name}${p.unit ? ` (${p.unit})` : ''}`, required: true, type: p.is_numeric ? 'text' : 'textarea', inputMode: p.is_numeric ? 'decimal' : undefined, hint: range(p) && `Usual range ${range(p)}` })), { name: 'comment', label: 'Comment', maxLength: 2000 }]}
          onSubmit={async ({ comment, ...v }) => {
            const values = Object.fromEntries(Object.entries(v).map(([k, x]) => [k.slice(1), x]))
            if (await run(() => api.post(`lab-orders/${o.id}/results/`, { values, comment }), { done: 'Results saved. They now need a check.', quiet: true })) onClose()
          }} />
      ) : (
        <>
          <ResultTable order={o} />
          {o.comment && <p className="p-4"><b>Comment:</b> {o.comment}</p>}
          <p className="p-4 text-sm text-muted">Entered by {o.resulted_by_name}, {dateTime(o.resulted_at)}{o.verified_at && `. Released by ${o.verified_by_name}, ${dateTime(o.verified_at)}`}</p>
          {o.status === 'resulted' && <div className="flex gap-2"><Button onClick={async () => { if (await run(() => api.post(`lab-orders/${o.id}/verify/`), { done: 'Results released' })) onClose() }}>Release results</Button><Button look="secondary" onClick={() => setEditing(true)}>Correct</Button></div>}
        </>
      )}
    </Dialog>
  )
}
