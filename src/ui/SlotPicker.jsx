import { useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useGet } from '../lib/data'
import { addDays, isoDay, shortDay, time } from '../lib/format'
import { Button, Loaded } from './kit'

/** Pick a day, then a free time. Staff and the public use different addresses for the same list. */
export default function SlotPicker({ doctor, value, onChange, url = 'public/slots/', maxDays = 30 }) {
  const today = isoDay()
  const [day, setDay] = useState(value?.slice(0, 10) || today)
  const [first, setFirst] = useState(0)
  const slots = useGet(url, { doctor, date: day }, { enabled: !!doctor })
  const days = Array.from({ length: 7 }, (_, i) => addDays(today, first + i)).filter((d) => d <= addDays(today, maxDays))
  return (
    <div className="space-y-4">
      <div className="flex items-stretch gap-1">
        <Button look="quiet" small aria-label="Earlier days" disabled={!first} onClick={() => setFirst(first - 7)}><ChevronLeft className="size-5" aria-hidden /></Button>
        <div className="grid flex-1 grid-cols-4 gap-1 sm:grid-cols-7" role="group" aria-label="Day">
          {days.map((d) => (
            <button key={d} type="button" aria-pressed={d === day} onClick={() => setDay(d)}
              className={`min-h-11 rounded-md px-1 py-2 text-sm font-bold ${d === day ? 'bg-plum text-white' : 'bg-plum-soft text-plum hover:bg-line'}`}>
              {d === today ? 'Today' : shortDay(d)}
            </button>
          ))}
        </div>
        <Button look="quiet" small aria-label="Later days" disabled={first + 7 > maxDays} onClick={() => setFirst(first + 7)}><ChevronRight className="size-5" aria-hidden /></Button>
      </div>
      <Loaded query={slots}>
        {(rows) => {
          const free = rows.filter((s) => s.available)
          if (!free.length) return <p className="text-muted">No free times on {shortDay(day)}. Try another day.</p>
          return (
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-6" role="group" aria-label={`Free times on ${shortDay(day)}`}>
              {free.map((s) => (
                <button key={s.start} type="button" aria-pressed={value === s.start} onClick={() => onChange(s.start)}
                  className={`min-h-11 rounded-md border font-bold tabular-nums ${value === s.start ? 'border-lagoon bg-lagoon text-white' : 'border-lagoon bg-white text-[#075a70] hover:bg-lagoon-soft'}`}>
                  {time(s.start)}
                </button>
              ))}
            </div>
          )
        }}
      </Loaded>
    </div>
  )
}
