// Integration tests: real Express app against a real PostgreSQL database.
// Run: TEST_DATABASE_URL=postgres://user:pass@host:5432/sms_test npm test   (database is wiped!)
process.env.NODE_ENV = 'test';
process.env.DATABASE_URL = process.env.TEST_DATABASE_URL || 'postgres://sms:sms@localhost:5433/sms_test';
process.env.JWT_SECRET = 'test-secret-0123456789abcdef';
process.env.ADMIN_EMAIL = 'admin@test.local';
process.env.ADMIN_PASSWORD = 'Admin@12345';
process.env.SEED_DEMO_DATA = 'false';

const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const db = require('../backend/config/db');
const migrate = require('../backend/db/migrate');
const { ensureAdmin } = require('../backend/db/seed');
const app = require('../backend/app');

let server, base;

/** Tiny client that keeps a cookie jar per "browser". */
function client() {
  let cookie = '';
  const call = async (method, url, body) => {
    const res = await fetch(base + url, {
      method,
      headers: { 'Content-Type': 'application/json', ...(cookie ? { Cookie: cookie } : {}) },
      body: body ? JSON.stringify(body) : undefined,
    });
    const set = res.headers.getSetCookie?.() || [];
    for (const c of set) cookie = c.startsWith('sms_token=;') || /Expires=Thu, 01 Jan 1970/.test(c) ? '' : c.split(';')[0];
    let json = null;
    try { json = await res.json(); } catch { /* empty body */ }
    return { status: res.status, body: json };
  };
  return { get: (u) => call('GET', u), post: (u, b) => call('POST', u, b || {}), put: (u, b) => call('PUT', u, b), del: (u) => call('DELETE', u) };
}

const admin = client();
const stu = client();
const anon = client();
const ids = {};

before(async () => {
  await db.query('DROP SCHEMA public CASCADE; CREATE SCHEMA public;');
  await migrate();
  await ensureAdmin();
  await new Promise((r) => { server = app.listen(0, r); });
  base = `http://localhost:${server.address().port}`;
});
after(async () => { server.close(); await db.pool.end(); });

test('database connectivity', async () => {
  const r = await anon.get('/api/health');
  assert.equal(r.status, 200);
  assert.equal(r.body.database, 'connected');
});

test('protected routes reject anonymous users', async () => {
  for (const u of ['/api/students', '/api/dashboard/admin', '/api/courses', '/api/auth/me']) {
    assert.equal((await anon.get(u)).status, 401, u);
  }
});

test('admin login (valid / invalid) and password hashing', async () => {
  assert.equal((await anon.post('/api/auth/login', { email: 'admin@test.local', password: 'wrong-pass1' })).status, 401);
  assert.equal((await anon.post('/api/auth/login', { email: 'nobody@test.local', password: 'wrong-pass1' })).status, 401);
  const r = await admin.post('/api/auth/login', { email: 'admin@test.local', password: 'Admin@12345' });
  assert.equal(r.status, 200);
  assert.equal(r.body.user.role, 'admin');
  const { rows } = await db.query("SELECT password_hash FROM users WHERE email='admin@test.local'");
  assert.match(rows[0].password_hash, /^\$2[aby]\$/);
});

test('registration validation and student sign-up', async () => {
  const bad = await anon.post('/api/auth/register', { name: 'A', email: 'nope', password: 'short' });
  assert.equal(bad.status, 400);
  assert.ok(bad.body.details.email && bad.body.details.password);
  const ok = await stu.post('/api/auth/register', { name: 'Test Student', email: 'Test.Student@Mail.com', password: 'Student@123', phone: '9876543210' });
  assert.equal(ok.status, 201);
  assert.equal(ok.body.user.role, 'student');
  assert.ok(ok.body.user.student_id);
  assert.equal((await client().post('/api/auth/register', { name: 'Dup', email: 'test.student@mail.com', password: 'Student@123' })).status, 409);
  const me = await stu.get('/api/auth/me');
  assert.equal(me.body.student.email, 'test.student@mail.com');
  ids.selfStudent = me.body.student.id;
});

test('role-based access: student cannot use admin APIs', async () => {
  assert.equal((await stu.get('/api/students')).status, 403);
  assert.equal((await stu.post('/api/departments', { code: 'X1', name: 'Nope' })).status, 403);
  assert.equal((await stu.get('/api/dashboard/admin')).status, 403);
  assert.equal((await admin.get('/api/dashboard/student')).status, 403);
});

test('department CRUD + validation + delete protection', async () => {
  assert.equal((await admin.post('/api/departments', { code: 'x', name: '' })).status, 400);
  const c = await admin.post('/api/departments', { code: 'cse', name: 'Computer Science', head: 'Dr. Who' });
  assert.equal(c.status, 201);
  assert.equal(c.body.data.code, 'CSE');
  ids.dept = c.body.data.id;
  assert.equal((await admin.post('/api/departments', { code: 'CSE', name: 'Other' })).status, 409);
  const u = await admin.put(`/api/departments/${ids.dept}`, { code: 'CSE', name: 'Computer Science & Eng', head: 'Dr. Who' });
  assert.equal(u.body.data.name, 'Computer Science & Eng');
  const list = await stu.get('/api/departments');
  assert.equal(list.body.data.length, 1);
  const d2 = await admin.post('/api/departments', { code: 'TMP', name: 'Temporary' });
  assert.equal((await admin.del(`/api/departments/${d2.body.data.id}`)).status, 200);
  assert.equal((await admin.get(`/api/departments/${d2.body.data.id}`)).status, 404);
});

test('teacher + course CRUD', async () => {
  const t = await admin.post('/api/teachers', { name: 'Prof. Lee', email: 'lee@x.com', designation: 'Professor', department_id: ids.dept });
  assert.equal(t.status, 201);
  ids.teacher = t.body.data.id;
  assert.equal((await admin.post('/api/courses', { code: 'cs1', name: 'Bad', credits: 99, department_id: ids.dept })).status, 400);
  const c = await admin.post('/api/courses', { code: 'cs101', name: 'Intro', credits: 4, semester: 1, department_id: ids.dept, teacher_id: ids.teacher });
  assert.equal(c.status, 201);
  assert.equal(c.body.data.teacher_name, 'Prof. Lee');
  ids.course = c.body.data.id;
  const u = await admin.put(`/api/courses/${ids.course}`, { code: 'CS101', name: 'Intro to CS', credits: 3, semester: 1, department_id: ids.dept });
  assert.equal(u.body.data.credits, 3);
  // department with courses cannot be deleted
  assert.equal((await admin.del(`/api/departments/${ids.dept}`)).status, 409);
});

test('student CRUD, search and filtering', async () => {
  const bad = await admin.post('/api/students', { name: 'X', email: 'bad' });
  assert.equal(bad.status, 400);
  const c = await admin.post('/api/students', {
    name: 'Arun Kumar', email: 'arun@x.com', phone: '9876500000', dob: '2006-03-10', gender: 'Male',
    address: 'Madurai', parent_name: 'Suresh', parent_phone: '9876500001', department_id: ids.dept, year: 1,
  });
  assert.equal(c.status, 201);
  assert.match(c.body.data.student_code, /^STU\d{3}$/);
  ids.student = c.body.data.id;
  assert.equal((await admin.post('/api/students', { name: 'Arun Two', email: 'arun@x.com' })).status, 409);
  await admin.post('/api/students', { name: 'Priya S', email: 'priya@x.com', gender: 'Female', department_id: ids.dept, year: 2, status: 'Inactive' });

  assert.equal((await admin.get('/api/students?q=arun')).body.data.length, 1);
  assert.equal((await admin.get('/api/students?q=PRIYA')).body.data[0].name, 'Priya S');
  assert.equal((await admin.get('/api/students?status=Inactive')).body.meta.total, 1);
  assert.equal((await admin.get('/api/students?gender=Female')).body.meta.total, 1);
  assert.equal((await admin.get(`/api/students?department_id=${ids.dept}`)).body.meta.total, 2);
  assert.equal((await admin.get('/api/students?limit=1&page=2')).body.data.length, 1);

  const u = await admin.put(`/api/students/${ids.student}`, { name: 'Arun K', email: 'arun@x.com', department_id: ids.dept, year: 2, status: 'Active' });
  assert.equal(u.body.data.name, 'Arun K');
  const { rows } = await db.query('SELECT name FROM students WHERE id=$1', [ids.student]);
  assert.equal(rows[0].name, 'Arun K'); // really persisted
  assert.equal((await admin.get('/api/students/999999')).status, 404);
});

test('student can only view own record', async () => {
  assert.equal((await stu.get(`/api/students/${ids.selfStudent}`)).status, 200);
  assert.equal((await stu.get(`/api/students/${ids.student}`)).status, 403);
});

test('admin-created student is claimed on registration with same email', async () => {
  const c = client();
  const r = await c.post('/api/auth/register', { name: 'Arun K', email: 'arun@x.com', password: 'Arun@12345' });
  assert.equal(r.status, 201);
  assert.equal(r.body.user.student_id, ids.student);
});

test('attendance recording, update and summaries', async () => {
  // put the self-registered student in the department so they appear on the sheet
  await admin.put(`/api/students/${ids.selfStudent}`, { name: 'Test Student', email: 'test.student@mail.com', department_id: ids.dept, year: 1, status: 'Active' });
  const sheet = await admin.get(`/api/attendance/sheet?course_id=${ids.course}&date=2026-01-05`);
  assert.equal(sheet.status, 200);
  assert.equal(sheet.body.data.length, 2); // Arun K + Test Student (Priya is Inactive)
  const records = sheet.body.data.map((s, i) => ({ student_id: s.student_id, status: i ? 'Absent' : 'Present' }));
  assert.equal((await admin.post('/api/attendance/bulk', { course_id: ids.course, date: '2026-01-05', records })).status, 200);
  assert.equal((await admin.post('/api/attendance/bulk', { course_id: ids.course, date: '2999-01-01', records })).status, 400);
  // re-save is an update, not a duplicate
  records[1].status = 'Late';
  await admin.post('/api/attendance/bulk', { course_id: ids.course, date: '2026-01-05', records });
  const n = await db.query('SELECT COUNT(*)::int n FROM attendance');
  assert.equal(n.rows[0].n, 2);
  const sum = await admin.get(`/api/attendance/summary?course_id=${ids.course}`);
  assert.equal(sum.body.data.length, 2);
  const mine = await stu.get('/api/attendance');
  assert.equal(mine.body.data.length, 1);
  assert.equal(mine.body.data[0].student_id, ids.selfStudent);
  assert.equal((await stu.post('/api/attendance/bulk', { course_id: ids.course, date: '2026-01-05', records })).status, 403);
});

test('examinations and marks with grading', async () => {
  assert.equal((await admin.post('/api/exams', { name: 'Mid', course_id: ids.course, exam_date: '2026-02-01', max_marks: 50, pass_marks: 60 })).status, 400);
  const e = await admin.post('/api/exams', { name: 'Midterm', course_id: ids.course, exam_date: '2026-02-01', max_marks: 100, pass_marks: 40 });
  assert.equal(e.status, 201);
  ids.exam = e.body.data.id;
  const sheet = await admin.get(`/api/marks/sheet?exam_id=${ids.exam}`);
  assert.equal(sheet.body.data.length, 2);
  const [a, b] = sheet.body.data;
  assert.equal((await admin.post('/api/marks/bulk', { exam_id: ids.exam, entries: [{ student_id: a.student_id, marks_obtained: 101 }] })).status, 400);
  assert.equal((await admin.post('/api/marks/bulk', { exam_id: ids.exam, entries: [{ student_id: a.student_id, marks_obtained: 92 }, { student_id: b.student_id, marks_obtained: 30 }] })).status, 200);
  const all = await admin.get(`/api/marks?exam_id=${ids.exam}`);
  const byId = Object.fromEntries(all.body.data.map((m) => [m.student_id, m]));
  assert.equal(byId[a.student_id].grade, 'A+');
  assert.equal(byId[b.student_id].result, 'Fail');
  assert.equal(byId[b.student_id].grade, 'F');
  const mine = await stu.get('/api/marks');
  assert.equal(mine.body.data.length, 1);
  assert.equal(mine.body.data[0].student_id, ids.selfStudent);
});

test('dashboards compute statistics from the database', async () => {
  const d = await admin.get('/api/dashboard/admin');
  assert.equal(d.status, 200);
  assert.equal(d.body.counts.students, 3);
  assert.equal(d.body.counts.departments, 1);
  assert.equal(d.body.counts.courses, 1);
  assert.equal(d.body.attendance.overall.total, 2);
  assert.equal(d.body.exams.total, 1);
  assert.equal(d.body.exams.results, 2);
  assert.equal(d.body.recent_students.length, 3);
  assert.ok(d.body.activity.length > 0);
  // numbers move when records change
  await admin.post('/api/departments', { code: 'ECE', name: 'Electronics' });
  assert.equal((await admin.get('/api/dashboard/admin')).body.counts.departments, 2);
  const s = await stu.get('/api/dashboard/student');
  assert.equal(s.status, 200);
  assert.equal(s.body.student.id, ids.selfStudent);
  assert.equal(s.body.marks.length, 1);
});

test('profile update and password change', async () => {
  assert.equal((await stu.put('/api/auth/me', { name: 'Test S', phone: '9000000000', address: 'Chennai', parent_name: 'P', parent_phone: '' })).status, 200);
  assert.equal((await stu.get('/api/auth/me')).body.student.address, 'Chennai');
  assert.equal((await stu.put('/api/auth/password', { current_password: 'wrong', new_password: 'Newpass@123' })).status, 400);
  assert.equal((await stu.put('/api/auth/password', { current_password: 'Student@123', new_password: 'Newpass@123' })).status, 200);
  assert.equal((await client().post('/api/auth/login', { email: 'test.student@mail.com', password: 'Newpass@123' })).status, 200);
});

test('forgot / reset password flow', async () => {
  const f = await anon.post('/api/auth/forgot-password', { email: 'test.student@mail.com' });
  assert.equal(f.status, 200);
  const token = new URL(f.body.dev_reset_link).searchParams.get('token');
  assert.equal((await anon.post('/api/auth/reset-password', { token: 'x'.repeat(64), password: 'Another@123' })).status, 400);
  assert.equal((await anon.post('/api/auth/reset-password', { token, password: 'Another@123' })).status, 200);
  assert.equal((await anon.post('/api/auth/reset-password', { token, password: 'Another@456' })).status, 400); // single use
  assert.equal((await client().post('/api/auth/login', { email: 'test.student@mail.com', password: 'Another@123' })).status, 200);
  // unknown e-mail gets the same generic answer
  const u = await anon.post('/api/auth/forgot-password', { email: 'ghost@x.com' });
  assert.equal(u.status, 200);
  assert.equal(u.body.dev_reset_link, undefined);
});

test('logout ends the session', async () => {
  const c = client();
  await c.post('/api/auth/login', { email: 'admin@test.local', password: 'Admin@12345' });
  assert.equal((await c.get('/api/auth/me')).status, 200);
  await c.post('/api/auth/logout');
  assert.equal((await c.get('/api/auth/me')).status, 401);
});

test('deleting records removes them from the database', async () => {
  assert.equal((await admin.del(`/api/students/${ids.student}`)).status, 200);
  const r = await db.query('SELECT 1 FROM students WHERE id=$1', [ids.student]);
  assert.equal(r.rowCount, 0);
  const u = await db.query("SELECT 1 FROM users WHERE email='arun@x.com'");
  assert.equal(u.rowCount, 0); // linked login removed
  assert.equal((await admin.del(`/api/students/${ids.student}`)).status, 404);
  assert.equal((await admin.del(`/api/exams/${ids.exam}`)).status, 200);
  assert.equal((await db.query('SELECT 1 FROM marks')).rowCount, 0); // cascade
  assert.equal((await admin.del(`/api/courses/${ids.course}`)).status, 200);
  assert.equal((await admin.del('/api/students/abc')).status, 400);
  assert.equal((await admin.get('/api/nope')).status, 404);
});
