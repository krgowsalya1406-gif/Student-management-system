# 🎓 CampusNexus — Smart Student Management System

Role-based college management: students, faculty, attendance, examinations, fees, timetables, assignments, announcements and reports.

**Stack:** Python Flask · MySQL 8 · HTML/CSS/JavaScript · Bootstrap 5 · Chart.js · deployable on Render.

*Designed and developed by K.R. Gowsalya.*

## Roles

| Role | Can do |
|:--|:--|
| Super Admin | Everything a College Admin can, plus create, disable and reset administrator and user accounts |
| College Admin | Students, faculty, departments, courses, subjects, allocations, timetables, exams, marks, fees, announcements, reports |
| Faculty | Only their allocated classes: attendance, marks, assignments, feedback, messages, timetable, reports |
| Student | Own profile, attendance, results, fees and receipts, timetable, assignments, announcements |

## Run locally

Needs Python 3.11+ and MySQL 8 (MariaDB 10.11 also works).

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
mysql -u root -p -e "CREATE DATABASE sms CHARACTER SET utf8mb4"
```

Set the variables listed in `.env.example` in your shell (the app does not read `.env` files by itself), then:

```bash
flask --app wsgi init-db     # creates tables and the first Super Admin; safe to repeat
flask --app wsgi run         # http://127.0.0.1:5000
```

PowerShell uses `$env:MYSQL_PASSWORD="..."` to set a variable.

### Sample data (testing only)

Set `SEED_DEMO_DATA=true` and `DEMO_PASSWORD=<8+ characters>` before `init-db` on an empty database. All sample accounts use that password:
`super@demo.edu`, `admin@demo.edu`, `faculty1@demo.edu` … `faculty4@demo.edu`, `student1@demo.edu` … `student24@demo.edu`.
**Do not load sample data into a real college's database.**

## Deploy on Render

1. **Create a MySQL database.** Render does not host managed MySQL, so use a provider such as Aiven, TiDB Cloud or Railway (check their current free limits). Note the connection URL and CA certificate.
2. In Render choose **New → Blueprint**, pick this repository and the branch holding this code.
3. Fill in:
   - `MYSQL_URL` — `mysql://user:password@host:port/database` (percent-encode special characters in the password)
   - `MYSQL_SSL_CA` — the provider's CA certificate text (leave blank if it uses a public certificate authority)
   - `SUPERADMIN_EMAIL`, `SUPERADMIN_PASSWORD` — your first login; you must change the password at first sign-in
4. Deploy. Tables are created on start. `/health` reports whether the database is reachable.

To try it with sample data, set `SEED_DEMO_DATA=true` and `DEMO_PASSWORD` for the first deploy on an empty database.

## First-time setup order

Departments → Courses → Subjects → Faculty → Allocations → Students → Timetable → Examinations → Fees.

## How figures are calculated

No AI model is used; every number comes from database rows.

| Figure | Method |
|:--|:--|
| Attendance % | present ÷ (present + absent) × 100. Approved leave is not counted |
| Classes needed / can miss | How many consecutive classes must be attended to reach the limit (default 75%), or missed while staying at it |
| Attendance projection | Overall record plus 20 future classes at the rate of the last 10 |
| Grade points | O ≥90 (10), A+ ≥80 (9), A ≥70 (8), B+ ≥60 (7), B ≥55 (6), C ≥50 (5), F (0) |
| Subject grade | Internal + semester marks combined; needs the semester paper passed and ≥50% combined |
| SGPA / CGPA | Σ(credits × grade points) ÷ Σ credits, published results only |
| At academic risk | Any of: attendance below limit, average marks below 50%, a failed paper, 2+ assignments past deadline unsubmitted |
| Possible duplicate | Same name and date of birth, or same phone number |

Grade bands live in `app/services.py`; change them to match your university's rules.

## Behaviour worth knowing

- **Fees are recorded by the office** (cash, UPI, card, bank, cheque). There is no online payment gateway.
- **Notifications are in-app only** (no email or SMS). Fee reminders are generated when a student opens their dashboard or fees page, or by the admin's *Send due reminders* button.
- **Forgotten passwords** are reset by the Super Admin under *User accounts*.
- **Uploads** (photos 2 MB, documents 5 MB) are stored in MySQL so they survive redeploys. Watch your database storage limit.
- Students with payment history cannot be deleted; mark them *inactive*.

## Security

Salted password hashing, forced change of temporary passwords, lockout after 5 failed sign-ins, CSRF tokens on every form, parameterised SQL, server-side role and ownership checks, signed HttpOnly cookies (Secure in production) with 2-hour expiry, sign-out that invalidates old cookies, strict Content Security Policy, upload type and signature checks, and formula-safe Excel exports. All front-end libraries are served from the app itself.

## Project structure

```text
wsgi.py              entry point
app/
  __init__.py        app factory, errors, security headers
  schema.sql         MySQL tables, keys and constraints
  db.py security.py forms.py services.py exports.py ui.py lookups.py seed.py
  blueprints/        auth, main, people, academics, attendance, exams, fees, work, comms, reports
  templates/ static/
tests/test_app.py    integration tests
render.yaml Procfile requirements.txt .env.example
```

## Tests

```bash
pip install pytest
mysql -u root -p -e "CREATE DATABASE sms_test"
pytest tests           # wipes and refills the sms_test database
```

## Earlier version

The previous Node.js + PostgreSQL version remains in Git history (commit `1d4cc14`).
