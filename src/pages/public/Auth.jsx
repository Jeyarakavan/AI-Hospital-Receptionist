import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../../lib/api'
import { isoDay } from '../../lib/format'
import { homeFor, useSession } from '../../lib/session'
import { Form } from '../../ui/form'
import { Alert, buttonClass } from '../../ui/kit'
import { PasswordForm } from '../Shared'

const Box = ({ title, intro, children, wide }) => (
  <div className={`mx-auto px-4 py-10 ${wide ? 'max-w-2xl' : 'max-w-md'}`}>
    <div className="panel p-6">
      <h1>{title}</h1>
      {intro && <p className="mt-2 text-muted">{intro}</p>}
      <div className="mt-5">{children}</div>
    </div>
  </div>
)

// Only paths inside this site, so a link cannot send people elsewhere after they sign in.
const safeNext = (v) => (v && /^\/(?![/\\])/.test(v) ? v : null)
const email = { name: 'email', label: 'Email', type: 'email', required: true, autoComplete: 'username' }
const newPassword = (name) => ({ name, label: 'New password', type: 'password', required: true, minLength: 10, autoComplete: 'new-password', hint: 'At least 10 characters. Three or four unrelated words work well.' })

export function SignIn() {
  const { user, setUser } = useSession()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  if (user) return <Navigate to={next && (next.startsWith('/portal') === (user.role === 'patient')) ? next : homeFor(user)} replace />
  return (
    <Box title="Sign in" intro={next?.startsWith('/portal/book') ? 'Sign in or create an account to book the time you chose.' : undefined}>
      <Form submit="Sign in" fields={[email, { name: 'password', label: 'Password', type: 'password', required: true, autoComplete: 'current-password' }]}
        onSubmit={async (v) => setUser((await api.post('auth/login/', v)).user)} />
      <p className="mt-5"><Link className="font-bold text-plum underline" to="/forgot-password">I forgot my password</Link></p>
      <p className="mt-2">New patient? <Link className="font-bold text-plum underline" to={`/sign-up${next ? `?next=${encodeURIComponent(next)}` : ''}`}>Create an account</Link></p>
    </Box>
  )
}

export function SignUp() {
  const { user, setUser } = useSession()
  const [params] = useSearchParams()
  if (user) return <Navigate to={(user.role === 'patient' && safeNext(params.get('next'))) || homeFor(user)} replace />
  return (
    <Box wide title="Create a patient account" intro="Your NIC number is the key to your health record. Use the details on your card. For a child, register at reception.">
      <Form submit="Create account"
        fields={[
          { name: 'nic', label: 'NIC number', half: true, maxLength: 15, autoComplete: 'off', hint: '12 digits, or 9 digits and V or X.' },
          { name: 'passport', label: 'Passport number', half: true, maxLength: 20, autoComplete: 'off', hint: 'Only if you have no NIC.' },
          { name: 'full_name', label: 'Full name', required: true, autoComplete: 'name', maxLength: 150 },
          { name: 'date_of_birth', label: 'Date of birth', type: 'date', required: true, half: true, max: isoDay(), autoComplete: 'bday' },
          { name: 'sex', label: 'Sex', type: 'select', required: true, half: true, options: [['female', 'Female'], ['male', 'Male'], ['other', 'Other']] },
          { name: 'phone', label: 'Phone', type: 'tel', required: true, autoComplete: 'tel', maxLength: 20 },
          email,
          { ...newPassword('password'), label: 'Password' },
        ]}
        onSubmit={async (v) => setUser((await api.post('auth/signup/', v)).user)} />
    </Box>
  )
}

export function Forgot() {
  const [sent, setSent] = useState('')
  return (
    <Box title="Reset your password" intro={sent ? undefined : 'We will email you a link. It works for 30 minutes.'}>
      {sent ? <Alert tone="good" title="Check your email">{sent} Look in your spam folder too.</Alert>
        : <Form submit="Send reset link" fields={[email]} onSubmit={async (v) => setSent((await api.post('auth/forgot/', v)).detail)} />}
    </Box>
  )
}

export function Reset() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [done, setDone] = useState(false)
  if (!params.get('token')) return <Box title="This link is not complete"><Link className={buttonClass()} to="/forgot-password">Ask for a new link</Link></Box>
  return (
    <Box title="Choose a new password">
      {done ? <Alert tone="good" title="Your password is changed"><button type="button" className="font-bold underline" onClick={() => navigate('/sign-in')}>Sign in</button></Alert>
        : <Form submit="Change password" fields={[newPassword('new_password')]}
            onSubmit={async (v) => { await api.post('auth/reset/', { ...v, uid: params.get('uid'), token: params.get('token') }); setDone(true) }} />}
    </Box>
  )
}

export const FirstPassword = () => (
  <Box title="Choose your own password" intro="The hospital gave you a temporary password. Replace it to continue.">
    <PasswordForm submit="Save and continue" />
  </Box>
)
