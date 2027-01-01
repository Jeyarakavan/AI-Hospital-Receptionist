import { useEffect, useId, useRef } from 'react'
import { AlertTriangle, LoaderCircle, X } from 'lucide-react'

const cx = (...parts) => parts.filter(Boolean).join(' ')

const LOOK = {
  primary: 'bg-plum text-white hover:bg-plum-dark border-transparent',
  secondary: 'bg-white text-plum border-plum hover:bg-plum-soft',
  quiet: 'bg-transparent text-plum border-transparent underline underline-offset-4 hover:bg-plum-soft',
  danger: 'bg-white text-red border-red hover:bg-red-soft',
}
export const buttonClass = (look = 'primary', small) =>
  cx('inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md border font-bold no-underline disabled:opacity-50',
    small ? 'min-h-9 px-3 text-sm' : 'min-h-11 px-4', LOOK[look])

export function Button({ look, small, busy, className, children, type = 'button', ...rest }) {
  return (
    <button type={type} className={cx(buttonClass(look, small), className)} disabled={busy || rest.disabled} aria-busy={busy || undefined} {...rest}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Logo({ name = 'WeHealth', light, className }) {
  return (
    <span className={cx('inline-flex items-center gap-2.5 font-display text-xl font-extrabold', light ? 'text-white' : 'text-plum', className)}>
      <svg viewBox="0 0 48 48" className="size-9 shrink-0" aria-hidden>
        <rect width="48" height="48" rx="11" fill={light ? '#fff' : '#3B1F4E'} />
        <path d="M9 15l7 19 8-15 8 15 4.6-12.5" fill="none" stroke={light ? '#0B7F9E' : '#5CC8E0'} strokeWidth="4.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="38.4" cy="14.6" r="4.4" fill={light ? '#3B1F4E' : '#fff'} />
      </svg>
      <span className="translate-y-0.5">{name}</span>
    </span>
  )
}

const TONE = {
  neutral: 'bg-plum-soft text-plum',
  info: 'bg-lagoon-soft text-[#075a70]',
  good: 'bg-green-soft text-[#12572f]',
  warn: 'bg-yellow-soft text-[#5c4700]',
  bad: 'bg-red-soft text-red',
}
export const Tag = ({ tone = 'neutral', children }) => (
  <span className={cx('inline-flex items-center gap-1 whitespace-nowrap rounded px-2 py-0.5 text-sm font-bold', TONE[tone])}>{children}</span>
)

// Shape and word as well as colour, so triage is clear to colour-blind staff.
export function Triage({ level }) {
  if (!level) return <span className="text-sm text-muted">Not triaged</span>
  const style = { red: 'bg-red text-white', yellow: 'bg-yellow text-ink', green: 'bg-green text-white' }[level]
  const shape = { red: '◆', yellow: '▲', green: '●' }[level]
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded px-2 py-0.5 text-sm font-bold', style)}>
      <span aria-hidden>{shape}</span>
      {{ red: 'Red', yellow: 'Yellow', green: 'Green' }[level]}
    </span>
  )
}

export function News({ score, risk }) {
  if (score == null) return <span className="text-muted">Not scored</span>
  const tone = { low: 'neutral', low_medium: 'warn', medium: 'warn', high: 'bad' }[risk]
  const label = { low: 'low risk', low_medium: 'one extreme reading, urgent ward review', medium: 'urgent review', high: 'emergency review' }[risk]
  return <Tag tone={tone}>{score}, {label}</Tag>
}

export function Alert({ tone = 'info', title, children, action }) {
  return (
    <div role={tone === 'bad' ? 'alert' : 'status'} className={cx('flex flex-wrap items-start gap-3 rounded-md p-3', TONE[tone])}>
      {(tone === 'bad' || tone === 'warn') && <AlertTriangle className="mt-0.5 size-5 shrink-0" aria-hidden />}
      <div className="min-w-0 flex-1">
        {title && <p className="font-bold">{title}</p>}
        {children}
      </div>
      {action}
    </div>
  )
}

export const Page = ({ title, intro, actions, children }) => (
  <div className="space-y-5">
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1>{title}</h1>
        {intro && <p className="mt-1 max-w-[65ch] text-muted">{intro}</p>}
      </div>
      {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
    </div>
    {children}
  </div>
)

export const Panel = ({ title, actions, children, flush, className }) => (
  <section className={cx('panel', className)}>
    {title && (
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <h2>{title}</h2>
        {actions}
      </div>
    )}
    <div className={flush ? '' : 'p-4'}>{children}</div>
  </section>
)

export const Empty = ({ children, action }) => (
  <div className="flex flex-col items-start gap-3 p-4 text-muted">
    <p className="max-w-[60ch]">{children}</p>
    {action}
  </div>
)

/** Shows loading and errors for a query, then renders the data. */
export function Loaded({ query, children }) {
  if (query.data !== undefined) return children(query.data)
  if (query.error)
    return (
      <Alert tone="bad" title="This could not be loaded" action={<Button small look="secondary" onClick={() => query.refetch()}>Try again</Button>}>
        {query.error.message}
      </Alert>
    )
  return (
    <p className="flex items-center gap-2 p-4 text-muted" role="status">
      <LoaderCircle className="size-5 animate-spin" aria-hidden /> Loading
    </p>
  )
}

/** columns: [label, render(row), extraClass]. On phones each row becomes a labelled block. */
export function Table({ columns, rows, empty, rowKey = (r) => r.id, caption }) {
  if (!rows.length) return <Empty>{empty}</Empty>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead className="max-md:sr-only">
          <tr className="border-b border-line text-sm text-muted">
            {columns.map(([label]) => <th key={label} scope="col" className="px-4 py-2 font-bold">{label || <span className="sr-only">Actions</span>}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} className="border-b border-line last:border-0 max-md:block max-md:py-2">
              {columns.map(([label, render, extra]) => (
                <td key={label} className={cx('px-4 py-2.5 align-top max-md:flex max-md:gap-3 max-md:py-1', extra)}>
                  {label && <span className="w-28 shrink-0 text-sm text-muted md:hidden">{label}</span>}
                  <div className="min-w-0">{render(row)}</div>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Dialog({ title, onClose, children, wide }) {
  const ref = useRef(null)
  const id = useId()
  useEffect(() => {
    const el = ref.current
    if (!el.open) el.showModal()
    return () => el.close()
  }, [])
  return (
    <dialog ref={ref} aria-labelledby={id} onCancel={(e) => { e.preventDefault(); onClose() }}
      className={cx('max-h-[92dvh] w-[calc(100vw-1.5rem)] overflow-auto rounded-xl bg-white p-0 shadow-2xl', wide ? 'max-w-3xl' : 'max-w-lg')}>
      <div className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-white px-5 py-3">
        <h2 id={id}>{title}</h2>
        <button type="button" onClick={onClose} className="rounded p-2 hover:bg-plum-soft" aria-label="Close"><X className="size-5" aria-hidden /></button>
      </div>
      <div className="p-5">{children}</div>
    </dialog>
  )
}

export function Tabs({ tabs, value, onChange, label }) {
  return (
    <div className="no-print flex flex-wrap gap-1 border-b border-line" role="group" aria-label={label}>
      {tabs.map(([key, text, count]) => (
        <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}
          className={cx('-mb-px border-b-4 px-3 py-2 font-bold', value === key ? 'border-lagoon text-plum' : 'border-transparent text-muted hover:text-plum')}>
          {text}{count != null && <span className="ml-1.5 font-normal text-muted">{count}</span>}
        </button>
      ))}
    </div>
  )
}

export const Facts = ({ items, className }) => (
  <dl className={cx('grid gap-x-6 gap-y-3 sm:grid-cols-2', className)}>
    {items.filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => (
      <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="whitespace-pre-wrap break-words">{v}</dd></div>
    ))}
  </dl>
)

/** The wayfinding line: one path, with a marker where the patient is now. */
export function Journey({ steps, current, light }) {
  const at = steps.findIndex(([key]) => key === current)
  return (
    <ol className="flex w-full" aria-label="Progress">
      {steps.map(([key, label], i) => {
        const done = i < at, here = i === at
        return (
          <li key={key} className="relative flex-1 text-center" aria-current={here ? 'step' : undefined}>
            {i > 0 && <span aria-hidden className={cx('absolute right-1/2 top-[11px] h-1.5 w-full', i <= at ? (light ? 'bg-lagoon-bright' : 'bg-lagoon') : light ? 'bg-white/25' : 'bg-line')} />}
            <span aria-hidden className={cx('relative z-1 mx-auto block rounded-full border-[6px]',
              here ? 'size-7 -translate-y-px' : 'my-1 size-5',
              done || here ? (light ? 'border-lagoon-bright' : 'border-lagoon') : light ? 'border-[#6b5480]' : 'border-line',
              here ? (light ? 'bg-plum' : 'bg-white') : done ? (light ? 'bg-lagoon-bright' : 'bg-lagoon') : light ? 'bg-plum' : 'bg-white')} />
            <span className={cx('mt-1 block px-0.5 text-xs leading-tight sm:text-sm', here ? 'font-bold' : light ? 'text-white/75' : 'text-muted')}>{label}</span>
          </li>
        )
      })}
    </ol>
  )
}
