# Workflows

Visit: `waiting` → `triaged` → `in_progress` → `finished`, or → `admitted` → `finished`. One open visit for each patient.

| Step | Who | Code |
|---|---|---|
| Register by NIC | Reception, nurse, doctor | `patients/api.py`, `patients/nic.py` |
| Book | Patient, reception | `appointments/services.py` |
| Arrive, queue number | Reception | `clinical/services.py: arrive, open_visit` |
| Triage, NEWS2 | Nurse | `clinical/services.py: triage`, `clinical/news2.py` |
| Consultation | Doctor | `start_consultation`, `finish` |
| Tests: ordered, collected, resulted, verified | Doctor, laboratory | `clinical/services.py` |
| Prescribe, with allergy check | Doctor | `clinical/services.py: prescribe` |
| Give out, earliest expiry first | Pharmacist | `pharmacy/services.py` |
| Bed, medicine rounds, discharge | Nurse, doctor | `inpatient/services.py` |
| Bills, only if turned on | Cashier | `billing/services.py` |

## Who sees what

- Doctors and nurses: clinical records. Every opened chart is logged.
- Reception: identity and contact details, no clinical notes.
- Laboratory and pharmacy: identity, allergies and their own work.
- Administrator: accounts, set-up, totals and the activity log, no clinical notes.
- Patient: own released results, medicines and visits, after staff have checked the NIC card.

## Answers the server gives

- `409`: not possible in the current state.
- `422` with `needs_override`: a safety check. Show the warnings and ask for a reason. Never send the reason automatically.
