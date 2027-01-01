# Security policy

## Report a problem privately

Do not open a public issue. Write to **jeyagandan74@gmail.com** with:

- what an attacker could do,
- the steps to repeat it,
- the version or commit.

Use made-up patients only. If you find real patient data, stop, do not copy it, and tell us at once. Please give us time to fix the problem before you publish it.

## Supported versions

| Version | Supported |
|---|---|
| 2.x | Yes |
| 1.x | No. It has serious known problems, described in the [gap analysis](docs/GAP_ANALYSIS.md). |

## What is built in

- Staff accounts are made only by an administrator, with a temporary password that must be changed.
- Every endpoint checks the role on the server. Each role sees only what its work needs.
- Sign-in uses an HttpOnly session cookie with CSRF protection. Five wrong passwords lock the account for 15 minutes.
- A NIC number never opens health information. Staff must see the card first.
- Opening a patient record is logged, with who and when.
- API answers are never cached by the browser, and only the site's own scripts may run.

## Before real use

You are responsible for these:

- HTTPS, backups that you have tested, server updates, and disk encryption.
- `DEBUG=false` and your own `SECRET_KEY`.
- The rules of your country. In Sri Lanka, look at the Personal Data Protection Act No. 9 of 2022 and the National Digital Health Guidelines.
- A clinical safety review and an independent security test.
- Two-step sign-in is **not** built yet. It is on the [roadmap](docs/ROADMAP.md).
- The assistant stays off until you have read [docs/AI_AGENTS.md](docs/AI_AGENTS.md).
