import { Link } from 'react-router-dom'
import { api } from '../../lib/api'
import { useGet } from '../../lib/data'
import { waited } from '../../lib/format'
import { useActions } from '../../ui/actions'
import { PatientLine } from '../../ui/PatientPicker'
import { Button, Empty, Facts, Loaded, Page, Panel, Tag } from '../../ui/kit'

const URGENT = ['emergency', 'nurse_call']
const LABELS = { said: 'They said', bed: 'Bed', name: 'Name given', nic: 'NIC given', phone: 'Phone', reason: 'Problem', day: 'Day they want' }

/** Work the AI agents handed to a person. */
export default function Requests() {
  const query = useGet('ai/requests/', undefined, { refetchInterval: 10_000 })
  const { run } = useActions()
  return (
    <Page title="Assistant requests" intro="The automatic assistant passed these to you. Nothing has been done yet.">
      <Loaded query={query}>
        {(rows) => (rows.length ? rows.map((r) => (
          <Panel key={r.id} title={r.kind_label} actions={<Tag tone={URGENT.includes(r.kind) ? 'bad' : 'info'}>{r.channel}, {waited(r.created_at)} ago</Tag>}>
            {r.patient && <div className="mb-3">{r.identified ? <PatientLine p={r.patient} /> : <p>The NIC belongs to <Link className="font-bold text-plum underline" to={`/staff/patients/${r.patient.id}`}>{r.patient.full_name}</Link>. Anyone can say a number, so check who is calling.</p>}</div>}
            <Facts items={Object.entries(r.details).filter(([k]) => LABELS[k]).map(([k, v]) => [LABELS[k], v])} />
            <Button className="mt-4" small onClick={() => run(() => api.post(`ai/requests/${r.id}/done/`), { done: 'Marked as done' })}>Mark as done</Button>
          </Panel>
        )) : <Panel><Empty>No requests are waiting.</Empty></Panel>)}
      </Loaded>
    </Page>
  )
}
