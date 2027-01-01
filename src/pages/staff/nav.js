import {
  BarChart3, BedDouble, CalendarClock, CalendarDays, FlaskConical, House, IdCard, ListOrdered, Megaphone, Pill, PackageOpen,
  PhoneIncoming,  Receipt, ScrollText, Settings, UserCheck, UsersRound,
} from 'lucide-react'

/** [path, label, icon, roles, setting that must be on]. The same list builds the menu and guards the routes. */
export const PAGES = [
  ['', 'Today', House, null],
  ['queue', 'Queue', ListOrdered, ['receptionist', 'nurse', 'doctor']],
  ['appointments', 'Appointments', CalendarDays, ['receptionist', 'nurse', 'doctor', 'admin']],
  ['patients', 'Patients', UsersRound, ['receptionist', 'nurse', 'doctor']],
  ['wards', 'Wards and beds', BedDouble, ['receptionist', 'nurse', 'doctor', 'admin']],
  ['lab', 'Tests', FlaskConical, ['lab', 'nurse', 'doctor']],
  ['pharmacy', 'Prescriptions', Pill, ['pharmacist']],
  ['stock', 'Medicine stock', PackageOpen, ['pharmacist', 'admin']],
  ['requests', 'Assistant requests', PhoneIncoming, ['receptionist', 'nurse', 'doctor'], 'ai_enabled'],
  ['billing', 'Bills', Receipt, ['cashier', 'admin'], 'billing_enabled'],
  ['portal-requests', 'Portal requests', UserCheck, ['receptionist']],
  ['clinic-times', 'Clinic times', CalendarClock, ['admin', 'doctor', 'receptionist']],
  ['people', 'Staff accounts', IdCard, ['admin']],
  ['setup', 'Hospital set-up', Settings, ['admin']],
  ['news', 'News', Megaphone, ['admin']],
  ['reports', 'Reports', BarChart3, ['admin']],
  ['activity', 'Activity log', ScrollText, ['admin']],
]
export const pagesFor = (role, hospital) => PAGES.filter(([, , , roles, needs]) => (!roles || roles.includes(role)) && (!needs || hospital?.[needs]))
export const allowed = (path, role, hospital) => pagesFor(role, hospital).some(([p]) => p === path)
