# Bwari LEA -- School Infrastructure & Fault Reporting System (Backend)

Django REST Framework backend implementing the Application & API Tier from
Chapter 3 (Figure 3.2) of the project methodology: JWT authentication,
role-based access control, the fault-report lifecycle state machine, and the
district-wide analytics engine. Designed to be called directly by the
companion React frontend with no adapter layer in between -- response field
names (`ticketId`, `schoolId`, `photoUrl`, `createdAt`, etc.) match what
`src/api/faultsApi.js` already expects.

## Getting started (development, SQLite)

```bash
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo_data   # same schools/users/ticket as the frontend mock
python manage.py createsuperuser  # optional, for /admin/

python manage.py runserver        # http://127.0.0.1:8000
```

Point the React app at it by setting, in the frontend's `.env`:
```
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
```
and flipping `USE_MOCK = false` in `src/api/client.js`.

## Demo accounts (after `seed_demo_data`)

Password for all seeded accounts: `demo1234`

| Role | Email |
|---|---|
| School Administrator | a.suleiman@bwarilea.edu.ng |
| Bwari LEA Works Officer | m.danladi@bwarilea.gov.ng |
| System Administrator | i.yakubu@bwarilea.gov.ng |

## Endpoints

| Method | Path | Use case | Access |
|---|---|---|---|
| POST | `/api/v1/auth/token/` | UC-01 Authenticate via JWT (accepts `email` or `username` + `password`) | Public |
| POST | `/api/v1/auth/token/refresh/` | Refresh an access token | Public (valid refresh token) |
| GET | `/api/v1/auth/me/` | Current user's own profile | Any authenticated user |
| GET | `/api/v1/schools/` | List schools (with `openFaultCount`) | Any authenticated user |
| POST | `/api/v1/schools/` | UC-08 Register a school | System Administrator |
| GET/PATCH/DELETE | `/api/v1/schools/:id/` | Manage a school profile | GET: any user &middot; write: System Administrator |
| GET | `/api/v1/users/` | List users | System Administrator |
| POST | `/api/v1/users/` | UC-08 Provision a role-based account | System Administrator |
| GET/PATCH/DELETE | `/api/v1/users/:id/` | Manage a user | System Administrator |
| GET | `/api/v1/faults/` | UC-03 (own school) / UC-04 & UC-05 (district-wide + filters: `district`, `category`, `severity`, `status`, `search`) | Any authenticated user, scoped by role |
| POST | `/api/v1/faults/` | UC-02 Submit Fault Report (multipart: `category`, `severity`, `location`, `description`, `photoFile`) | School Administrator |
| GET | `/api/v1/faults/:id/` | Ticket detail with full maintenance-log history | Any authenticated user, scoped by role |
| PATCH | `/api/v1/faults/:id/status/` | UC-06 Update status + log a note (`status`, `note`, optional `proofPhoto`); enforces the state machine below | Bwari LEA Works Officer |
| GET | `/api/v1/analytics/summary/` | UC-07 District-wide analytics | Bwari LEA Works Officer / System Administrator |

## Status lifecycle (Figure 3.7 state machine)

```
REPORTED -> UNDER_REVIEW -> INSPECTED -> WORK_IN_PROGRESS -> RESOLVED
    \-> REJECTED   \-> REJECTED   \-> REJECTED
```
`RESOLVED` and `REJECTED` are terminal. Any other transition is rejected with
HTTP 400. Every transition writes a non-deletable `MaintenanceLog` row
(NFR-04), enforced in `faults/serializers.py::FaultStatusUpdateSerializer`.

## Data model

Matches Tables 3.3--3.6 of the project's Data Dictionary:

- `schools` (`core.School`) -- name, school_code, district, address,
  contact_phone, created_at, plus `school_type`/`enrollment` (implementation
  additions used by the dashboard, not in the printed table).
- `auth_user` (`core.User`, extends Django's `AbstractUser`) -- username,
  password (PBKDF2-SHA256), role, phone_number, school (FK, null for LEA/
  System staff), plus `title`/`email` (implementation additions the UI and
  JWT login need).
- `fault_reports` (`faults.FaultReport`) -- ticket_id (auto-generated
  `BWR-<year>-<hex4>`), school (FK), reported_by (FK), category, urgency,
  status, title (auto-derived if left blank), description,
  facility_location, damage_photo (<5MB, validated), created_at, plus
  `updated_at` (implementation addition, needed for the avg-resolution-time
  analytic).
- `maintenance_logs` (`faults.MaintenanceLog`) -- fault_report (FK),
  updated_by (FK), previous_status, new_status, official_notes, proof_photo
  (optional), timestamp.

Two intentional relaxations of the printed schema, both called out in
`core/models.py`: `School.address`/`contact_phone` default to blank because
the current "Add school" admin form doesn't collect them yet, and new users
get an auto-generated temporary password (returned once, in the create
response, as `temporaryPassword`) since the "Add user" form doesn't collect
one -- a real deployment should replace this with an invite-email flow
before going live.

## Permissions

`core/permissions.py` implements the three role-based classes named in
Figure 3.2: `IsSchoolAdmin`, `IsLEAOfficer`, `IsSuperAdmin`, plus
`IsLEAOfficerOrSuperAdmin` for the district-wide dashboard/analytics
endpoints. Every view in `core/views.py` and `faults/views.py` is gated by
one of these.

## Deploying with PostgreSQL

Copy `.env.example` to `.env` and fill in real values, then either:
- set `DATABASE_URL` (requires `pip install dj-database-url`), or
- set the individual `POSTGRES_*` variables (requires `pip install psycopg2-binary`)

Both are commented out in `requirements.txt` -- uncomment before deploying.
Run `python manage.py collectstatic` and put this behind Gunicorn + your
reverse proxy of choice; set `DJANGO_DEBUG=False` and a real
`DJANGO_SECRET_KEY`.

## Tests run before delivery

Verified against a live dev server: JWT login (by email), role-scoped fault
listing and filtering, multipart fault submission with photo validation,
the full status state machine (including a rejected invalid transition),
analytics aggregation, and school/user CRUD -- all with the exact request/
response shapes the React frontend sends and expects.
