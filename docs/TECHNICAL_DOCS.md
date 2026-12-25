# Desert Wheels — Technical Documentation

## 1. Architecture Overview
The application follows a modular **Flask Application Factory + Blueprints** architecture backed by **SQLite**:

```text
dw/
├── app.py               # Application factory (create_app), error handlers, entry point
├── db.py                # SQLite connection lifecycle, PRAGMAs, migrations, atomic writes
├── security.py          # Fernet PII encryption, CSRF, RBAC decorators, rate limiting
├── reports.py           # Analytics & KPI aggregation engine
├── schema.sql           # Normalized relational schema, constraints, indexes, triggers
├── seed_data.py         # Deterministic 60-vehicle / 80-customer fictitious sample dataset
├── test_app.py          # Automated pytest suite
├── routes/
│   ├── auth.py          # /login, /logout
│   ├── bookings.py      # /, /bookings/<id>/cancel, /bookings/<id>/return
│   ├── customers.py     # /customers, /customers/<id>, /edit, /pii
│   ├── vehicles.py      # /vehicles, /service, /edit, /repaired, /photo
│   ├── reports.py       # /reports, /reports/export.xlsx, /reports/export.csv
│   └── users.py         # /users, /users/<id>/<action>
├── templates/           # Jinja2 templates + custom error.html
└── static/              # style.css, ui.js, placeholder.svg, cars/
```

## 2. Database Design & Concurrency Control
* **Referential Integrity:** `PRAGMA foreign_keys = ON` and `PRAGMA busy_timeout = 5000` are enforced on every connection.
* **Atomic Double-Booking Prevention:** Booking inserts execute inside `BEGIN IMMEDIATE` transactions. Three database-level `BEFORE INSERT` triggers (`no_overlap`, `service_block`, `damage_block`) enforce availability, service thresholds, and damage lockouts atomically.
* **Safe Cancellation Rule:** Cancellations only apply to open bookings whose `start` date is strictly in the future (`status = 'booked' AND start > today`). Bookings that have already started, been returned, or been cancelled cannot be cancelled.
* **Indexing:** Indexes on `bookings(vehicle_id, status, start, finish)`, `bookings(customer_id)`, `vehicles(branch)`, `maintenance(vehicle_id)`, and `audit(at DESC)` support fast filtering and reporting.

## 3. OWASP Top 10 Security Controls
| Risk | Implemented Control |
| :--- | :--- |
| **A01 Broken Access Control** | Server-side `@login_required(role)` decorator + branch-scoped `can_access_vehicle()` / `guard_booking()` checks on every mutating route. |
| **A02 Cryptographic Failures** | Werkzeug salted password hashing; Fernet symmetric encryption for Emirates ID/passport and driving licence at rest (`.data_key` with `0600` permissions). |
| **A03 Injection** | Parameterised SQL queries throughout; Excel export forces string cell types (`data_type = "s"`) to neutralize spreadsheet formula injection. |
| **A05 Security Misconfiguration** | CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store`, `HttpOnly`/`SameSite=Lax` cookies, and custom error pages. |
| **A07 Auth Failures** | Per-(IP, username) login rate limiting (5 attempts / 5 min) with automatic memory pruning; session cleared on login/logout; active-flag checked on every request. |
| **A09 Logging & Monitoring** | `audit` table recording bookings, cancellations, returns, edits, PII views/updates, exports, and user management actions. |
