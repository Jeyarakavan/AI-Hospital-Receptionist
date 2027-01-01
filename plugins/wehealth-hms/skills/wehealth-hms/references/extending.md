# Extend WeHealth

Each Django app has `models.py` (data and database rules), `services.py` (hospital rules) and `api.py` (who may call, and input checks).

## Add a feature

1. Ask who does the work, what happens before and after it, and what can go wrong for the patient.
2. Model: link to `Visit` or `Patient` with `on_delete=PROTECT`. Put rules that must always hold in the database, such as `UniqueConstraint`.
3. Service: check the state first, raise `Conflict` when it is not possible, and `NeedsOverride([...])` for a safety warning. Lock with `select_for_update()` when two people could act at once.
4. API: use `permission_classes = [roles(...)]`, read small bodies with `validated(request, ...)`, and call `audit(...)`.
5. Register the route in `config/urls.py`.
6. Screen: load with `useGet`, act with `useActions().run`, and build forms with `Form` from `src/ui/form.jsx`. Add the page to `src/pages/staff/nav.js` and `StaffApp.jsx`.
7. Tests: the normal path, the wrong role, the wrong state, and two people at once if it matters.

## Add a role

Add it to `User.ROLES` and `core/permissions.py`, give it a dashboard in `core/api.py`, pages in `nav.js`, and the label in `Admin.jsx`. Then check every endpoint that lists `STAFF`.

## Another country

Replace `parse` in `patients/nic.py`. Keep the same answer: a unique key, a birth date if known, and the sex if known. Then change the hints in the forms, `TIME_ZONE` and the emergency number in Hospital set-up.

## Style

Short, plain words on screen. Colours are in `src/styles.css`: plum for identity, lagoon for actions and progress, and red, yellow and green only for triage and safety.
