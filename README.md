<p align="center"><img src="docs/brand/banner.png" alt="WeHealth: open-source hospital management for public hospitals. One patient, one NIC, one record. Book, arrive, triage, doctor, tests, medicines, ward, home." width="100%"></p>

<p align="center">
  <a href="https://github.com/Jeyarakavan/AI-Hospital-Receptionist/actions/workflows/ci.yml"><img src="https://github.com/Jeyarakavan/AI-Hospital-Receptionist/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-3B1F4E" alt="MIT licence"></a>
  <img src="https://img.shields.io/badge/database-PostgreSQL-0B7F9E" alt="PostgreSQL">
</p>

WeHealth runs a hospital from the first booking until the patient goes home. Staff and patients use the same system, and each person sees only what they need.

It is made for **government hospitals**, where care is free. Prices, bills and the cashier stay hidden unless a hospital turns charging on.

> [!WARNING]
> This is not a certified medical device and has not been used in a real hospital. Test it with made-up patients. Before real use you need clinical, legal and security approval. See [SECURITY.md](SECURITY.md).

![A doctor's view of an admitted patient: NIC, allergies, progress line, notes and diagnosis](docs/screenshots/visit.png)

## One patient, one NIC, one record

- The **NIC number is the unique key**. The database refuses a second patient with the same NIC.
- Old cards (`855420159V`) and new cards (`198554200159`) open the **same** record.
- The birth date and sex are read from the NIC, and staff are warned when the form says something else.
- All visits, results, medicines and ward stays belong to that one record.
- **Nobody is refused care without a card.** Children use a guardian's NIC, visitors use a passport, and staff can write a reason. An unknown emergency patient can be registered at once. Everybody also gets a hospital number for the wristband.
- A NIC number is not a secret. An online account shows health information only after staff have seen the card once.

## What each person can do

| Person | Work |
|---|---|
| **Patient** | Book, move or cancel a visit, follow the queue, read released results, medicines and visit history |
| **Receptionist** | Register by NIC, book, take arrivals and walk-ins, check cards of online accounts |
| **Nurse** | Triage by urgency, vital signs with a NEWS2 score, beds, medicine rounds with a wristband check |
| **Doctor** | Notes, diagnoses, allergies, tests, prescriptions, admission, discharge summary |
| **Laboratory** | Samples, results, a check before release, alerts for dangerous values |
| **Pharmacist** | Give out medicines, earliest expiry first. Stock, batches and low-stock warnings |
| **Administrator** | Staff accounts, departments, wards, clinic times, reports, activity log |
| **Cashier** | Only in a hospital that charges: bills, payments, refunds |

<table><tr>
<td width="50%"><img src="docs/screenshots/register.png" alt="Registering a patient by NIC number"></td>
<td width="50%"><img src="docs/screenshots/wards.png" alt="Bed board with free, occupied and out-of-use beds"></td>
</tr><tr>
<td><img src="docs/screenshots/home.png" alt="Public home page with a department directory"></td>
<td><img src="docs/screenshots/reports.png" alt="Reports page with visits by day and by department"></td>
</tr></table>

<p align="center"><img src="docs/screenshots/portal-home.png" alt="Patient home page on a phone" width="30%"> <img src="docs/screenshots/portal-results.png" alt="Test results on a phone" width="30%"> <img src="docs/screenshots/portal-medicines.png" alt="Medicines on a phone" width="30%"></p>

## Try it

### With Docker

Make a file named `.env` in this folder with two lines of your own:

```
SECRET_KEY=a-long-random-text
DB_PASSWORD=another-random-text
```

Then start it and make the first administrator. The command asks for a password.

```bash
docker compose up --build -d
docker compose exec web python manage.py create_admin --email you@example.org --name "Your Name"
```

Open http://localhost:8000.

### For development

You need Python 3.11 or newer, Node.js 20.19 or newer, and PostgreSQL 14 or newer with an **empty** database named `wehealth`.

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then write your database user and password in it
python manage.py migrate
python manage.py seed_demo      # a made-up hospital; it prints the accounts and a password
python manage.py runserver
```

In a second terminal:

```bash
npm install
npm run dev
```

Open http://localhost:5173. To see a hospital that charges, use `seed_demo --billing`.

> [!IMPORTANT]
> Version 2 is a rebuild with new tables. It cannot open a version 1 database, so start with an empty one.

## How it is built

React 19 and Tailwind in the browser, Django 5.2 and Django REST Framework on the server, and **PostgreSQL as the only database**.

```
src/               screens: public site, patient portal, staff
backend/
  patients/        records, NIC rules, allergies
  appointments/    clinic times and bookings
  clinical/        visits, triage, NEWS2, notes, tests, prescriptions
  inpatient/       beds, rounds, discharge
  pharmacy/        medicines and stock
  billing/         optional
  ai_agents/       optional assistant, off by default
docs/              decisions and guides
plugins/           the Claude skill
```

## AI agents: a base for future work

The hospital works fully **without AI**. `backend/ai_agents` holds a small multi-agent system to build on: a safety agent, booking, information and ward agents, and a phone connection. It is **off by default**. Agents use the same rules as the staff screens, and pass anything uncertain to a person. Read [docs/AI_AGENTS.md](docs/AI_AGENTS.md) first.

## Use it as a Claude skill

This repository is also a plugin marketplace for Claude Code. The skill teaches Claude to set up, explain and extend WeHealth without breaking its safety rules.

```
/plugin marketplace add Jeyarakavan/AI-Hospital-Receptionist
/plugin install wehealth-hms@wehealth
```

## More

- [Hospital workflows](docs/WORKFLOWS.md) and the sources behind them
- [What changed from version 1, and why](docs/GAP_ANALYSIS.md)
- [Roadmap](docs/ROADMAP.md)
- [Contributing](CONTRIBUTING.md), [Code of conduct](CODE_OF_CONDUCT.md), [Security](SECURITY.md), [Accessibility](ACCESSIBILITY.md)

Thank you to [everyone who contributed](https://github.com/Jeyarakavan/AI-Hospital-Receptionist/graphs/contributors). MIT licence.
