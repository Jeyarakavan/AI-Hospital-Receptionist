import { useEffect, useId, useState } from 'react'
import { useGet } from '../lib/data'
import { ageSex, date, patientNo } from '../lib/format'
import { Button } from './kit'

export const useDebounced = (value, ms = 300) => {
  const [out, setOut] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setOut(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return out
}

/** Search box that shows two identifiers for every match, so the right person is chosen. */
export default function PatientPicker({ value, onChange }) {
  const id = useId()
  const [text, setText] = useState('')
  const term = useDebounced(text.trim())
  const found = useGet('patients/', { search: term }, { enabled: term.length >= 2 && !value })
  if (value)
    return (
      <div className="flex items-center justify-between gap-3 rounded-md bg-plum-soft p-3">
        <PatientLine p={value} />
        <Button small look="secondary" onClick={() => onChange(null)}>Change</Button>
      </div>
    )
  return (
    <div>
      <label htmlFor={id} className="mb-1 block font-bold">Patient</label>
      <p id={`${id}-hint`} className="mb-1 text-sm text-muted">Type the NIC number, name, hospital number or phone.</p>
      <input id={id} type="search" className="control" autoComplete="off" value={text} aria-describedby={`${id}-hint`} onChange={(e) => setText(e.target.value)} />
      {term.length >= 2 && found.data && (
        <ul className="mt-2 max-h-64 divide-y divide-line overflow-auto rounded-md border border-line">
          {found.data.results.map((p) => (
            <li key={p.id}><button type="button" className="block w-full px-3 py-2 text-left hover:bg-plum-soft" onClick={() => onChange(p)}><PatientLine p={p} /></button></li>
          ))}
          {!found.data.results.length && <li className="p-3 text-muted">Nobody found. Check the spelling, or register a new patient from the Patients page.</li>}
        </ul>
      )}
    </div>
  )
}

export const PatientLine = ({ p }) => (
  <span className="block min-w-0">
    <b>{p.full_name}</b>
    <span className="block text-sm text-muted">{patientNo(p)}, {ageSex(p)}{p.date_of_birth && `, born ${date(p.date_of_birth)}`}</span>
  </span>
)
