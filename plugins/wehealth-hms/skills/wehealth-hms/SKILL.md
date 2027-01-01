---
name: wehealth-hms
description: Set up, run, explain and extend WeHealth, an open-source hospital management system for public hospitals (Django, React, PostgreSQL). Use when someone works in the AI-Hospital-Receptionist or WeHealth repository, wants to install or configure it, asks how its patient, triage, ward, laboratory, pharmacy or NIC workflows work, or wants to add a feature, a role, a report or an AI agent to it.
---

# WeHealth hospital management

WeHealth follows a patient from booking to going home. Code: https://github.com/Jeyarakavan/AI-Hospital-Receptionist

Find out first what the person needs, then read only that file:

| Need | Read |
|---|---|
| Install, configure or deploy | [references/setup.md](references/setup.md) |
| Understand who does what, and in which order | [references/workflows.md](references/workflows.md) |
| Add or change a feature | [references/extending.md](references/extending.md) |
| Work on the assistant or phone calls | `docs/AI_AGENTS.md` in the repository |

The code is the truth. If a reference and the code differ, follow the code and say so.

## Rules you must not break

These protect patients. If a request needs one of them broken, explain the danger and offer a safe way.

1. **The NIC is the unique key.** Read it with `patients/nic.py`. Never merge or match patients by name or phone alone.
2. **Never refuse care for a missing card.** Keep the ways for children, visitors, lost cards and unknown patients.
3. **A NIC is not a password.** Health information opens online only after `id_checked_at` is set by staff.
4. **Care is free by default.** Everything must work with `billing_enabled` off. Show no prices on public pages.
5. **Check roles on the server** with `roles(...)`, and test that other roles are refused.
6. **Never delete clinical records.** Correct them with a reason.
7. **Keep each safety stop**: allergies, high-risk triage, wristband, dose timing, expired stock. A person may override only with a written reason.
8. **The assistant stays off by default**, checks for danger first, and never gives medical advice.
9. **Use made-up patients.** Never ask for, print or commit real patient data, passwords or keys.

Say clearly that the software is not a certified medical device when somebody plans real use.

## Before you say it is done

```bash
cd backend && python manage.py makemigrations --check --dry-run && python manage.py test tests
cd .. && npm run lint && npm run build
```

Report what you ran and what you could not check.
