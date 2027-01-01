import { useId, useState } from 'react'
import { Alert, Button } from './kit'

const blank = (fields, initial) =>
  Object.fromEntries(fields.filter((f) => f.name).map((f) => [f.name, initial?.[f.name] ?? f.value ?? (f.type === 'checkbox' ? false : '')]))

/**
 * One form for the whole app.
 * fields: [{ name, label, type, options, required, hint, half, show(values), value, ...input props }]
 * onSubmit may throw an ApiError: messages appear next to the right field.
 */
export function Form({ fields, initial, onSubmit, submit = 'Save', onCancel, children, look }) {
  const [values, setValues] = useState(() => blank(fields, initial))
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const shown = fields.filter((f) => !f.show || f.show(values))

  const send = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErrors({})
    const out = {}
    for (const f of shown) {
      if (!f.name) continue
      const v = values[f.name]
      if (v === '' && ['number', 'date', 'datetime-local'].includes(f.type)) out[f.name] = null
      else if (v === '' && f.type === 'select') out[f.name] = f.emptyValue === undefined ? null : f.emptyValue
      else out[f.name] = f.type === 'number' ? Number(v) : v
    }
    try {
      await onSubmit(out, () => setValues(blank(fields, initial)))
    } catch (error) {
      const known = Object.fromEntries(Object.entries(error.fields || {}).filter(([k]) => shown.some((f) => f.name === k)))
      setErrors(Object.keys(known).length ? known : { _: error.message })
      if (error.status === undefined) throw error
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={send} className="space-y-4">
      {errors._ && <Alert tone="bad">{errors._}</Alert>}
      <div className="grid gap-4 sm:grid-cols-6">
        {shown.map((f, i) =>
          f.heading ? <h3 key={`h${i}`} className="border-t border-line pt-4 sm:col-span-6">{f.heading}</h3> : (
            <Field key={f.name} field={f} value={values[f.name]} error={errors[f.name]}
              onChange={(v) => setValues((old) => ({ ...old, [f.name]: v, ...f.also?.(v, old) }))} />
          ))}
      </div>
      {typeof children === 'function' ? children(values, setValues) : children}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy} look={look}>{submit}</Button>
        {onCancel && <Button look="quiet" onClick={onCancel}>Cancel</Button>}
      </div>
    </form>
  )
}

export function Field({ field, value, onChange, error }) {
  const id = useId()
  const { name, label, type = 'text', options, hint, half, third, emptyLabel, required, ...rest } = field
  const input = { ...rest }
  for (const k of ['show', 'value', 'also', 'emptyValue']) delete input[k]
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(' ') || undefined
  const common = { id, name, required, 'aria-invalid': error ? true : undefined, 'aria-describedby': described, ...input }
  const message = error && <p id={`${id}-error`} className="mt-1 font-bold text-red">{Array.isArray(error) ? error.flat().join(' ') : String(error)}</p>
  const span = third ? 'sm:col-span-2' : half ? 'sm:col-span-3' : 'sm:col-span-6'

  if (type === 'checkbox')
    return (
      <div className={span}>
        <label htmlFor={id} className="flex min-h-11 items-center gap-3">
          <input type="checkbox" checked={!!value} onChange={(e) => onChange(e.target.checked)} className="size-5 shrink-0 accent-plum" {...common} />
          <span>{label}{hint && <span id={`${id}-hint`} className="block text-sm text-muted">{hint}</span>}</span>
        </label>
        {message}
      </div>
    )
  return (
    <div className={span}>
      <label htmlFor={id} className="mb-1 block font-bold">
        {label}{!required && <span className="font-normal text-muted"> (optional)</span>}
      </label>
      {hint && <p id={`${id}-hint`} className="mb-1 text-sm text-muted">{hint}</p>}
      {type === 'select' ? (
        <select className="control" value={value ?? ''} onChange={(e) => onChange(e.target.value)} {...common}>
          <option value="">{emptyLabel || 'Choose'}</option>
          {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
        </select>
      ) : type === 'textarea' ? (
        <textarea className="control" rows={3} value={value ?? ''} onChange={(e) => onChange(e.target.value)} {...common} />
      ) : (
        <input className="control" type={type} value={value ?? ''} onChange={(e) => onChange(e.target.value)} {...common} />
      )}
      {message}
    </div>
  )
}
