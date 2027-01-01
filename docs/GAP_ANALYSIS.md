# From version 1 to version 2

Version 1 was read line by line before the rebuild. These are the main findings.

## Security

| Version 1 | Version 2 |
|---|---|
| Any signed-in user could become an administrator by changing `role` in their own profile | Roles can be set only by an administrator |
| Any signed-in user could ask the AI chat to register a doctor. The new account waited for approval, but its password was the username | Removed. Staff accounts are made only by an administrator |
| Every signed-in user could change or delete patients and medical profiles | Roles are checked for each endpoint, and tested |
| Password reset codes were saved as plain text, with no limit on guesses | Signed links that work once, for 30 minutes |
| A default administrator `admin` with the password `admin123` | No default accounts |
| The phone webhook did not check who was calling it | The signature is checked |

## Logic

| Version 1 | Version 2 |
|---|---|
| Patients were matched by phone or email, so a family could become one record | The NIC is the unique key |
| Two people could book the same time | The database row is locked, and tested with two bookings at once |
| Changing any appointment crashed | Fixed and tested |
| A doctor could not reject an appointment: the action was on the wrong address | Booking, moving, cancelling and no-shows all work |
| "Today" used UTC, so mornings in Sri Lanka could fall on the wrong day | Hospital local time everywhere |
| Age was saved as a number and became wrong | Calculated from the birth date |
| Deleting a user also deleted medical records | Clinical records cannot be deleted |

## Missing, and now built

Patient portal, departments, triage and queue, vital signs, allergies, laboratory, pharmacy stock, wards and beds, medicine rounds, discharge, activity log and reports. Billing is optional.

## Data

PostgreSQL held the main data, and MongoDB held notifications, calls and chats. When MongoDB was down, messages disappeared without an error. Now PostgreSQL holds everything.

## Removed

Dead pages, three different hospital names, unused speech packages, image upload and the SendGrid package. Email now uses any SMTP server.

The old agents are compared one by one in [AI_AGENTS.md](AI_AGENTS.md).
