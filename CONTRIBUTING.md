# Contributing

Nurses, doctors, pharmacists, students and developers are all welcome. A clear description of how your ward really works is as useful as code.

## Never share patient data

Do not put real names, NIC numbers, phone numbers, results or screenshots of real patients in an issue, a test or a commit. Use `seed_demo`. Its NIC numbers belong to nobody.

## Start

1. For anything bigger than a small fix, open an issue first.
2. Set up the project with the [README](README.md#for-development).
3. Make a branch from `main`, for example `fix/queue-order`.
4. Keep one topic in each pull request.

## Check your work

```bash
cd backend
python manage.py makemigrations --check --dry-run
python manage.py test tests
cd ..
npm run lint
npm run build
```

The tests need PostgreSQL. They make and remove their own test database.

## Rules that protect patients

- **The NIC is the key.** Always read it with `patients/nic.py`. Never match patients by name or phone alone, and never make a missing card a reason to refuse care.
- **Free care is the default.** A new screen must make sense with billing turned off. Never show a price on a public page.
- **The server decides.** Hiding a button is not security. Give every endpoint its roles with `roles(...)`, and test that other roles are refused.
- **Need to know.** Reception and administrators do not see clinical notes. Patients see only their own released results.
- **Nothing clinical is deleted.** Correct it with a reason, and keep the history.
- **Put rules in `services.py`.** Screens, the portal and the AI agents must all use the same function.
- **Log it.** Use `audit(...)` when somebody opens or changes a record.
- **A safety check needs a test and a source.** Link the guideline in the pull request.

## Words on screen

Write short sentences and everyday words. Say what happened and what to do next. Use real labels on form fields, keep the keyboard focus visible, and never use colour alone to give a meaning. See [ACCESSIBILITY.md](ACCESSIBILITY.md).

## Need help?

Open an issue, or write to jeyagandan74@gmail.com. By contributing you agree to the [MIT licence](LICENSE) and the [code of conduct](CODE_OF_CONDUCT.md).
