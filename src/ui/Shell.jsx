import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Bell, LogOut, Menu, MessageSquare, UserRound, X } from 'lucide-react'
import { useGet } from '../lib/data'
import { useSession } from '../lib/session'
import { Logo } from './kit'

export const SkipLink = () => (
  <a href="#main" className="sr-only z-50 rounded bg-white px-4 py-2 font-bold text-plum focus:not-sr-only focus:fixed focus:left-3 focus:top-3">Skip to main content</a>
)

function Count({ n }) {
  return n ? <span className="absolute -right-1 -top-1 min-w-5 rounded-full bg-lagoon-bright px-1 text-center text-xs font-bold leading-5 text-ink">{n > 99 ? '99+' : n}</span> : null
}

const iconLink = 'relative grid size-11 place-items-center rounded-md text-white hover:bg-white/15'

/** Frame for everyone who is signed in. `nav` holds [path, label, Icon]. */
export default function Shell({ nav, base, messages, name }) {
  const { user, signOut } = useSession()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const unread = useGet('notifications/unread/', undefined, { refetchInterval: 30_000 })
  useEffect(() => {
    setOpen(false)
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_1fr] lg:grid-rows-[auto_1fr]">
      <SkipLink />
      <header className="app on-plum sticky top-0 z-30 flex items-center gap-1 bg-plum px-3 py-2 lg:col-span-2">
        <button type="button" className={`${iconLink} lg:hidden`} aria-expanded={open} aria-controls="menu" onClick={() => setOpen(!open)} aria-label="Menu">
          {open ? <X className="size-6" aria-hidden /> : <Menu className="size-6" aria-hidden />}
        </button>
        <Link to={base} className="mr-auto rounded"><Logo light name={name} className="max-sm:text-base" /></Link>
        {messages && (
          <Link to={`${base}/messages`} className={iconLink} aria-label={`Messages, ${unread.data?.messages || 0} unread`}>
            <MessageSquare className="size-5" aria-hidden /><Count n={unread.data?.messages} />
          </Link>
        )}
        <Link to={`${base}/notifications`} className={iconLink} aria-label={`Notifications, ${unread.data?.notifications || 0} unread`}>
          <Bell className="size-5" aria-hidden /><Count n={unread.data?.notifications} />
        </Link>
        <Link to={`${base}/account`} className="flex min-h-11 items-center gap-2 rounded-md px-2 text-white hover:bg-white/15">
          <UserRound className="size-5" aria-hidden />
          <span className="text-left text-sm leading-tight max-sm:sr-only"><b className="block">{user.display_name}</b>{user.role_label}</span>
        </Link>
        <button type="button" onClick={signOut} className={iconLink} aria-label="Sign out"><LogOut className="size-5" aria-hidden /></button>
      </header>
      <nav id="menu" aria-label="Main" className={`${open ? 'block' : 'hidden'} border-b border-line bg-white p-3 lg:sticky lg:top-[60px] lg:block lg:h-[calc(100dvh-60px)] lg:overflow-auto lg:border-b-0 lg:border-r`}>
        <ul className="space-y-0.5">
          {nav.map(([path, label, Icon]) => (
            <li key={path}>
              <NavLink to={path ? `${base}/${path}` : base} end={!path}
                className={({ isActive }) => `flex min-h-11 items-center gap-3 rounded-md px-3 font-bold ${isActive ? 'bg-plum-soft text-plum' : 'text-muted hover:bg-floor hover:text-ink'}`}>
                <Icon className="size-5 shrink-0" aria-hidden />{label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <main id="main" tabIndex={-1} className="min-w-0 p-4 outline-none sm:p-6"><div className="mx-auto max-w-6xl"><Outlet /></div></main>
    </div>
  )
}
