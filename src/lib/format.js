// The server sends hospital local time. Reading the clock time straight from the text shows
// the hospital's time to everyone, even to a patient who is travelling.
const wall = (iso) => new Date(`${iso.length === 10 ? `${iso}T00:00:00` : iso.slice(0, 19)}Z`)
const make = (options) => {
  const f = new Intl.DateTimeFormat('en-GB', { timeZone: 'UTC', ...options })
  return (iso) => (iso ? f.format(wall(iso)) : '')
}

export const date = make({ day: 'numeric', month: 'short', year: 'numeric' })
export const longDate = make({ weekday: 'long', day: 'numeric', month: 'long' })
export const shortDay = make({ weekday: 'short', day: 'numeric', month: 'short' })
export const time = make({ hour: '2-digit', minute: '2-digit', hour12: false })
export const dateTime = (iso) => (iso ? `${date(iso)}, ${time(iso)}` : '')

export const isoDay = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const addDays = (iso, n) => {
  const d = new Date(`${iso}T12:00:00`)
  d.setDate(d.getDate() + n)
  return isoDay(d)
}

export const patientNo = (p) => (p.nic ? `NIC ${p.nic}` : `No NIC, hospital number ${phn(p.phn)}`)
export const phn = (v) => (v ? `${v.slice(0, 4)} ${v.slice(4, 7)} ${v.slice(7)}` : '')
export const money = (v, currency = 'LKR') =>
  new Intl.NumberFormat('en-LK', { style: 'currency', currency, currencyDisplay: 'code' }).format(Number(v || 0))
export const waited = (iso) => {
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000))
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`
}
export const ageSex = (p) => {
  const sex = { female: 'Female', male: 'Male', other: 'Other', unknown: 'Sex unknown' }[p.sex]
  return `${sex}, ${p.age == null ? 'age unknown' : `${p.age} years`}`
}
export const range = (r) =>
  r.low != null && r.high != null ? `${+r.low} to ${+r.high}` : r.high != null ? `up to ${+r.high}` : r.low != null ? `from ${+r.low}` : ''
