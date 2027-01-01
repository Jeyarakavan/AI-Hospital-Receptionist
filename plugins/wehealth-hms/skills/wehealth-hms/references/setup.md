# Set up

Needs Python 3.11+, Node.js 20.19+ and PostgreSQL 14+ with an **empty** database. A version 1 database cannot be used.

## Development

1. In `backend`: make a virtual environment and run `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env`. The person writes their own database password.
3. `python manage.py migrate`
4. `python manage.py seed_demo` makes a demo hospital and prints its accounts. It refuses to run with `DEBUG=false` or when accounts exist. Add `--billing` for a hospital that charges.
5. `python manage.py runserver`, and in the main folder `npm install` and `npm run dev`. Open http://localhost:5173.

## Production

- With Docker: write `SECRET_KEY` and `DB_PASSWORD` in `.env` next to `compose.yaml`, then `docker compose up --build -d`.
- Without Docker: `npm run build`, then run `gunicorn config.wsgi` in `backend`. Django also serves the built site.
- First administrator: `python manage.py create_admin --email ... --name ...`. It asks for the password, so the person should type it themselves.
- Put it behind HTTPS. Set `HTTPS=true`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `FRONTEND_URL`.
- `PHN_POI` must be issued by the Ministry of Health in Sri Lanka. `WH22` is an example.

## First steps for an administrator

Hospital details, departments, wards and beds, tests, staff accounts, clinic times, then medicines and stock.

## Common problems

| Sign | Reason |
|---|---|
| "Set SECRET_KEY" at start | `DEBUG=false` without a key |
| Every form gives 403 | The address is missing in `CSRF_TRUSTED_ORIGINS`, or `HTTPS=true` without HTTPS |
| No emails | `EMAIL_HOST` is empty, so emails are printed in the terminal |
| No bills or cashier | Correct for free care. Turn on charging in Hospital set-up |
