import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useGet } from '../lib/data'
import { dateTime } from '../lib/format'
import { useSession } from '../lib/session'
import { useActions } from '../ui/actions'
import { Form } from '../ui/form'
import { Alert, Button, Empty, Facts, Loaded, Page, Panel, buttonClass } from '../ui/kit'

export function Notifications() {
  const query = useGet('notifications/')
  const { run } = useActions()
  return (
    <Page title="Notifications" actions={<Button look="secondary" onClick={() => run(() => api.post('notifications/read_all/'))}>Mark all as read</Button>}>
      <Panel flush>
        <Loaded query={query}>
          {({ results }) => results.length ? (
            <ul className="divide-y divide-line">
              {results.map((n) => (
                <li key={n.id} className={`flex flex-wrap items-start justify-between gap-3 p-4 ${n.read_at ? '' : 'bg-lagoon-soft/50'}`}>
                  <div>
                    <p className={n.urgent ? 'font-bold text-red' : 'font-bold'}>{n.title}{!n.read_at && <span className="sr-only"> (new)</span>}</p>
                    {n.body && <p>{n.body}</p>}
                    <p className="text-sm text-muted">{dateTime(n.created_at)}</p>
                  </div>
                  {n.link && <Link to={n.link} className={buttonClass('secondary', true)}>Open<span className="sr-only"> {n.title}</span></Link>}
                </li>
              ))}
            </ul>
          ) : <Empty>Nothing yet. We will tell you here when something needs your attention.</Empty>}
        </Loaded>
      </Panel>
    </Page>
  )
}

export function PasswordForm({ submit = 'Change password' }) {
  const { setUser } = useSession()
  const { toast } = useActions()
  return (
    <Form submit={submit}
      fields={[
        { name: 'current_password', label: 'Current password', type: 'password', required: true, autoComplete: 'current-password' },
        { name: 'new_password', label: 'New password', type: 'password', required: true, minLength: 10, autoComplete: 'new-password', hint: 'At least 10 characters. Three or four unrelated words work well.' },
      ]}
      onSubmit={async (v) => {
        const r = await api.post('auth/change_password/', v)
        setUser(r.user)
        toast('Password changed')
      }} />
  )
}

export function Account() {
  const { user } = useSession()
  return (
    <Page title="Your account">
      <Panel title="Sign-in details"><Facts items={[['Name', user.display_name], ['Email', user.email], ['Role', user.role_label]]} /></Panel>
      <Panel title="Change your password"><div className="max-w-md"><PasswordForm /></div></Panel>
    </Page>
  )
}

export const NotFound = () => (
  <Page title="This page does not exist">
    <Alert tone="info">The link may be old, or typed wrongly. <Link className="font-bold underline" to="/">Go to the home page</Link></Alert>
  </Page>
)
