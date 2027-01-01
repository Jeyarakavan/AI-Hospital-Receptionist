import { useEffect, useRef, useState } from 'react'
import { api } from '../../lib/api'
import { useGet } from '../../lib/data'
import { dateTime } from '../../lib/format'
import { useActions } from '../../ui/actions'
import { Form } from '../../ui/form'
import { Loaded, Page, Panel } from '../../ui/kit'

export default function Messages() {
  const people = useGet('messages/', undefined, { refetchInterval: 15_000 })
  const [other, setOther] = useState(null)
  return (
    <Page title="Messages" intro="For talking with colleagues. Write medical decisions in the patient's notes, not here.">
      <div className="grid items-start gap-5 md:grid-cols-[18rem_1fr]">
        <Panel flush className="max-h-[70dvh] overflow-auto">
          <Loaded query={people}>
            {(rows) => <ul className="divide-y divide-line">{rows.map((p) => (
              <li key={p.id}><button type="button" aria-pressed={other?.id === p.id} onClick={() => setOther(p)} className={`flex w-full items-center justify-between gap-2 px-4 py-3 text-left ${other?.id === p.id ? 'bg-plum-soft' : 'hover:bg-floor'}`}>
                <span><b>{p.name}</b><span className="block text-sm text-muted">{p.role}</span></span>{p.unread > 0 && <span className="rounded-full bg-lagoon px-2 text-sm font-bold text-white">{p.unread}<span className="sr-only"> unread</span></span>}
              </button></li>
            ))}</ul>}
          </Loaded>
        </Panel>
        {other ? <Thread key={other.id} other={other} /> : <Panel><p className="text-muted">Choose a colleague to read or write messages.</p></Panel>}
      </div>
    </Page>
  )
}

function Thread({ other }) {
  const query = useGet('messages/', { with: other.id }, { refetchInterval: 8_000 })
  const { run } = useActions()
  const end = useRef(null)
  const count = query.data?.length
  useEffect(() => {
    end.current?.scrollIntoView({ block: 'nearest' })
  }, [count])
  return (
    <Panel title={other.name}>
      <Loaded query={query}>
        {(rows) => <ul className="mb-4 max-h-[45dvh] space-y-2 overflow-auto" aria-live="polite">
          {!rows.length && <li className="text-muted">No messages yet.</li>}
          {rows.map((m) => { const mine = m.sender !== other.id; return <li key={m.id} className={`max-w-[80%] rounded-lg px-3 py-2 ${mine ? 'ml-auto bg-plum-soft' : 'bg-lagoon-soft'}`}><p className="whitespace-pre-wrap break-words">{m.body}</p><p className="text-xs text-muted">{mine ? 'You' : other.name}, {dateTime(m.created_at)}</p></li> })}
          <li ref={end} aria-hidden />
        </ul>}
      </Loaded>
      <Form submit="Send" fields={[{ name: 'body', label: `Message to ${other.name}`, type: 'textarea', rows: 2, required: true, maxLength: 4000 }]} onSubmit={async (v, reset) => { await run(() => api.post('messages/', { ...v, recipient: other.id }), { quiet: true }); reset() }} />
    </Panel>
  )
}
