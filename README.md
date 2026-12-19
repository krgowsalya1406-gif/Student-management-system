
<div align="center">

# 🎓 CAMPUSNEXUS
### The Intelligence Behind Smarter Campus Management

<img src="https://readme-typing-svg.demolab.com?font=Poppins&weight=700&size=25&duration=2800&pause=800&color=6366F1&center=true&vCenter=true&width=850&lines=Beyond+Records.+Towards+Smart+Education.+%F0%9F%93%9A;One+Platform.+Every+Academic+Activity.+%E2%9C%A8;Simplifying+Campus+Life+Through+Technology.+%F0%9F%8E%93;Organize.+Monitor.+Manage.+Succeed.+%F0%9F%9A%80" />

<br/>

**A centralized digital ecosystem that connects students, faculty, courses, and academic operations — all in one place.**

<br/>

<img src="https://img.shields.io/badge/PROJECT-CampusNexus-6366F1?style=for-the-badge"/>
<img src="https://img.shields.io/badge/DOMAIN-Education-06B6D4?style=for-the-badge"/>
<img src="https://img.shields.io/badge/STATUS-functional%20full--stack-22C55E?style=for-the-badge"/>

</div>

---

## 🌐 The Idea Behind CampusNexus

**What if an entire institution could be managed from one intelligent workspace?**

CampusNexus is a modern Student Management System designed to bring academic administration under one digital roof.

From student enrollment to examination results, attendance monitoring to fee management, the platform transforms disconnected administrative activities into an organized and accessible experience.

Less paperwork. Better organization. Smarter administration.

## 🎯 The Mission

To simplify educational administration by creating a connected digital environment where academic information is easy to manage, monitor, and access.

## 🚀 Features

| Module | What it does |
|:---|:---|
| 🔐 Authentication | Registration, login, logout, password change, forgot/reset password. Passwords hashed with bcrypt, sessions in an `httpOnly` cookie (JWT) |
| 🛡️ Role-based access | **Admin** manages everything; **Student** sees only their own dashboard, attendance and marks |
| 👨‍🎓 Student Hub | Register, view full profile, edit, delete; search by name/ID/email/phone; filter by department, year, gender and status; pagination |
| 🏛️ Departments | Add/edit/delete with live student, course and teacher counts |
| 🧑‍🏫 Faculty | Teacher records linked to departments |
| 📘 Courses | Course catalogue linked to department and teacher |
| 📅 Attendance | Record a whole class per day (Present / Late / Absent), edit later, per-course percentage summaries, filterable history |
| 📝 Examinations & 📊 Marks | Schedule exams with max/pass marks, enter marks per exam, automatic percentage, Pass/Fail and grade |
| 📈 Dashboards | Admin: totals, attendance trend, pass rate, recent students and academic activity. Student: attendance by course, results, upcoming exams. **All figures are computed from the database** |
| ⚙️ Profile Settings | Update personal details and change password |

Every screen talks to the REST API; nothing is stored in browser `localStorage`.

## 🔄 Architecture

```text
 Browser (HTML/CSS/vanilla JS)  ──fetch /api──▶  Express routes ─▶ validation (zod) ─▶ controllers ─▶ PostgreSQL
        frontend/                                  backend/routes     middleware        backend/controllers   (pg pool)
```

## 🛠️ Technology Stack

| Layer | Technology |
|:---|:---|
| Frontend | HTML5, CSS3, vanilla JavaScript (no build step) |
| Backend | Node.js 18+, Express 5 |
| Database | PostgreSQL (`pg`), plain SQL schema + migration script |
| Security | bcryptjs, JWT in httpOnly cookie, helmet (CSP), express-rate-limit, zod validation |
| Tests | Node's built-in test runner against a real PostgreSQL database |

## 📁 Project Structure

```text
.
├── backend/
│   ├── server.js            # entry point: migrate → seed admin → listen
│   ├── app.js               # Express app, security headers, static frontend
│   ├── config/              # env.js (environment), db.js (PostgreSQL pool)
│   ├── db/                  # schema.sql, migrate.js, seed.js
│   ├── middleware/          # auth (JWT + roles), validate (zod), error handling
│   ├── routes/              # API route table + validation schemas
│   ├── controllers/         # auth, students, departments, teachers, courses, attendance, exams, marks, dashboard
│   └── utils/
├── frontend/
│   ├── *.html               # index (login), signup, forgetpassword, resetpassword, dashboard, student, teacher, department, courses, attendance, exams, marks, profile
│   ├── css/app.css          # design system (responsive)
│   └── js/                  # api.js, ui.js, layout.js, crud.js + one script per page
├── tests/api.test.js        # integration tests (auth, RBAC, CRUD, attendance, marks, dashboards)
├── render.yaml              # one-click deployment blueprint (web service + PostgreSQL)
├── .env.example
└── package.json
```

## ⚙️ Installation

**Requirements:** Node.js 18+ and PostgreSQL 13+.

```bash
git clone https://github.com/krgowsalya1406-gif/Student-management-system.git
cd Student-management-system
npm install
```

### Database setup

```bash
# create a database and user (example)
psql -U postgres -c "CREATE USER sms WITH PASSWORD 'sms';"
psql -U postgres -c "CREATE DATABASE sms OWNER sms;"
```

Tables are created automatically on start (`backend/db/schema.sql`, idempotent). You can also run them by hand with `npm run migrate`.

### Environment variables

Copy `.env.example` to `.env` and edit:

| Variable | Description |
|:---|:---|
| `DATABASE_URL` | PostgreSQL connection string, e.g. `postgres://sms:sms@localhost:5432/sms` |
| `DB_SSL` | `true` for managed databases that require TLS (Render, Neon, Supabase…) |
| `JWT_SECRET` | Long random string (required in production). Generate: `node -e "console.log(require('crypto').randomBytes(48).toString('hex'))"` |
| `JWT_EXPIRES_IN` | Session lifetime, default `8h` |
| `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` | First administrator, created on start if no admin exists |
| `SEED_DEMO_DATA` | `true` loads sample departments, courses, students, attendance and marks (development only) |
| `PORT`, `NODE_ENV` | Server port and environment |

### Run

```bash
npm start        # http://localhost:3000  (serves the API and the frontend)
npm run dev      # auto-restart on changes
npm test         # integration tests (set TEST_DATABASE_URL to a throw-away database – it is wiped)
```

The frontend is served by the same Express server, so there is nothing separate to start. Open `http://localhost:3000`, sign in with the admin you configured, or register a student account.

**How students get access:** an administrator adds the student record; the student then registers with the **same e-mail** and is linked to that record automatically. A student who registers without an existing record gets a new one.

## 📡 API Documentation

All endpoints are under `/api`, return JSON, and require a session cookie (or `Authorization: Bearer <jwt>`) except where marked *public*. Errors look like `{ "error": "message", "details": { "field": "message" } }`.

| Method & path | Access | Description |
|:---|:---|:---|
| `GET /health` | public | Service and database status |
| `POST /auth/register` | public | `{name, email, password, phone?}` → creates a student account |
| `POST /auth/login` | public | `{email, password}` → sets session cookie |
| `POST /auth/logout` | any | Clears the session |
| `POST /auth/forgot-password` · `POST /auth/reset-password` | public | Request a reset link; set a new password with `{token, password}` |
| `GET /auth/me` · `PUT /auth/me` · `PUT /auth/password` | user | Current user, update profile, change password |
| `GET /dashboard/admin` | admin | Totals, attendance trend, exam statistics, recent students and activity |
| `GET /dashboard/student` | student | Own attendance, results, upcoming exams |
| `GET /students` | admin | Query: `q, department_id, year, gender, status, page, limit` |
| `POST /students` · `PUT /students/:id` · `DELETE /students/:id` | admin | Create / update / delete (delete also removes attendance, marks and login) |
| `GET /students/:id` | admin or the student themself | Student profile |
| `GET/POST /departments`, `GET/PUT/DELETE /departments/:id` | read: user, write: admin | Departments (cannot delete one that still has courses) |
| `GET/POST /teachers`, `GET/PUT/DELETE /teachers/:id` | read: user, write: admin | Teachers |
| `GET/POST /courses`, `GET/PUT/DELETE /courses/:id` | read: user, write: admin | Courses. Query: `q, department_id, semester` |
| `GET/POST /exams`, `GET/PUT/DELETE /exams/:id` | read: user, write: admin | Examinations. Query: `q, course_id, when=upcoming|past` |
| `GET /attendance/sheet?course_id&date` | admin | Students expected in a class, with any saved status |
| `POST /attendance/bulk` | admin | `{course_id, date, records:[{student_id, status}]}` – upserts, no future dates |
| `GET /attendance` · `GET /attendance/summary` | user | History and per-course percentages (students only see their own) |
| `DELETE /attendance/:id` | admin | Remove a record |
| `GET /marks/sheet?exam_id` | admin | Mark-entry sheet |
| `POST /marks/bulk` | admin | `{exam_id, entries:[{student_id, marks_obtained}]}` – upserts, cannot exceed max marks |
| `GET /marks` | user | Results with percentage, Pass/Fail and grade (students only see their own) |
| `DELETE /marks/:id` | admin | Remove a mark |

**Database tables:** `users`, `students`, `departments`, `teachers`, `courses`, `attendance`, `examinations`, `marks` (see `backend/db/schema.sql` for keys, foreign keys, uniqueness and check constraints).

**Attendance rules:** Present and Late both count as attended. A course's class list is the active students of the course's department.

**Password reset:** no mail server is bundled. Outside production the reset link is returned in the API response (and printed in the server log) so the flow can be used and tested. Before going live, send the link by e-mail from `forgotPassword` in `backend/controllers/authController.js` (any SMTP/API provider).

## 🚢 Deployment

The app is a single Node service plus PostgreSQL. Use a **managed PostgreSQL** database so data persists across deploys.

### Render (blueprint included)

1. Push the repository to GitHub.
2. In Render choose **New → Blueprint** and select the repository; `render.yaml` provisions the web service and a PostgreSQL database and wires `DATABASE_URL`.
3. Set `ADMIN_EMAIL` and `ADMIN_PASSWORD` when prompted (`JWT_SECRET` is generated for you).
4. Deploy. The schema is created and the admin is seeded on first start. Health check: `/api/health`.

### Any other host (Railway, Fly.io, VPS, Neon + Node host…)

- Provision PostgreSQL and set `DATABASE_URL` (+ `DB_SSL=true` if TLS is required).
- Set `NODE_ENV=production`, a strong `JWT_SECRET`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`.
- Run `npm install --omit=dev && npm start`. Serve over HTTPS (cookies are `secure` in production; the app trusts one proxy hop).
- Do not set `SEED_DEMO_DATA` in production.

## 🔮 Beyond Today's Campus

The next generation of CampusNexus could include:

- 🤖 **AI Academic Intelligence** — Identify learning patterns and predict academic performance.
- 📸 **Smart Attendance Recognition** — Explore automated attendance tracking.
- 🧠 **Personalized Learning Insights** — Suggest learning improvements based on academic progress.
- 💬 **AI Campus Assistant** — Answer student queries instantly.
- 📱 **Campus on Mobile** — Access academic services through a mobile application.
- 🔔 **Intelligent Notifications** — Send automated academic reminders.
- 💳 **Digital Fee Gateway** — Support online fee payments.
- 👨‍👩‍👧 **Parent Connect** — Provide parents with academic progress updates.
- 📅 **Smart Timetable Generator** — Simplify class scheduling.
- ☁️ **Cloud-Based Access** — Make academic records accessible securely from anywhere.

## 💡 What I Learned

Building CampusNexus helped me explore the practical side of software development:

- Creating structured web applications.
- Designing interactive dashboards.
- Understanding CRUD operations.
- Managing academic information.
- Applying search and filtering techniques.
- Integrating a PostgreSQL database with a REST API.
- Improving responsive UI design.
- Organizing projects using Git and GitHub.

## 🌟 The Bigger Vision

**A campus is more than classrooms, records, and schedules. It is a connected ecosystem of people, learning, and opportunities.**

CampusNexus aims to bring that ecosystem together through technology — making academic administration more accessible, organized, and intelligent.

---

## 👩‍💻 Meet the Developer

<div align="center">

### K.R. Gowsalya

**Designed with 💜 and developed with passion.**

</div>
