const bcrypt = require('bcryptjs');
const env = require('../config/env');
const { pool } = require('../config/db');
const migrate = require('./migrate');

/** Create the first administrator from env vars if no admin exists. */
async function ensureAdmin() {
  const { rows } = await pool.query("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1");
  if (rows.length) return console.log('[seed] admin already exists');
  if (!env.admin.email || env.admin.password.length < 8) {
    return console.warn('[seed] set ADMIN_EMAIL and ADMIN_PASSWORD (8+ chars) to create the first admin');
  }
  const hash = await bcrypt.hash(env.admin.password, 12);
  await pool.query(
    "INSERT INTO users (name, email, password_hash, role) VALUES ($1,$2,$3,'admin')",
    [env.admin.name, env.admin.email, hash]
  );
  console.log(`[seed] admin created: ${env.admin.email}`);
}

/** Optional demo content (SEED_DEMO_DATA=true). Idempotent. */
async function seedDemo() {
  const { rows } = await pool.query('SELECT COUNT(*)::int AS n FROM departments');
  if (rows[0].n > 0) return console.log('[seed] demo data skipped (departments exist)');
  const dep = async (code, name, head, description) =>
    (await pool.query(
      'INSERT INTO departments (code,name,head,description) VALUES ($1,$2,$3,$4) RETURNING id',
      [code, name, head, description]
    )).rows[0].id;
  const cs = await dep('CSE', 'Computer Science & Engineering', 'Dr. Meena Sundaram', 'Software, data and computing programmes');
  const ec = await dep('ECE', 'Electronics & Communication', 'Dr. R. Karthik', 'Electronics and communication systems');
  const me = await dep('MECH', 'Mechanical Engineering', 'Dr. S. Anand', 'Design, thermal and manufacturing');

  const teacher = async (name, email, designation, d) =>
    (await pool.query(
      'INSERT INTO teachers (name,email,phone,designation,department_id) VALUES ($1,$2,$3,$4,$5) RETURNING id',
      [name, email, '9876500100', designation, d]
    )).rows[0].id;
  const t1 = await teacher('Dr. Meena Sundaram', 'meena@campusnexus.local', 'Professor', cs);
  const t2 = await teacher('R. Lakshmi', 'lakshmi@campusnexus.local', 'Assistant Professor', cs);
  const t3 = await teacher('Dr. R. Karthik', 'karthik@campusnexus.local', 'Professor', ec);

  const course = async (code, name, credits, sem, d, t) =>
    (await pool.query(
      'INSERT INTO courses (code,name,credits,semester,department_id,teacher_id) VALUES ($1,$2,$3,$4,$5,$6) RETURNING id',
      [code, name, credits, sem, d, t]
    )).rows[0].id;
  const c1 = await course('CS101', 'Programming in Python', 4, 1, cs, t1);
  const c2 = await course('CS102', 'Database Systems', 3, 3, cs, t2);
  const c3 = await course('EC101', 'Digital Electronics', 3, 1, ec, t3);
  await course('ME101', 'Engineering Mechanics', 3, 1, me, null);

  const student = async (code, name, email, dob, gender, d, year, phone, address, pn, pp) =>
    (await pool.query(
      `INSERT INTO students (student_code,name,email,dob,gender,department_id,year,phone,address,parent_name,parent_phone)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11) RETURNING id`,
      [code, name, email, dob, gender, d, year, phone, address, pn, pp]
    )).rows[0].id;
  const s1 = await student('STU001', 'Gowsalya', 'gowsalya@email.com', '2006-01-01', 'Female', cs, 1, '9876543210', 'Chennai, Tamil Nadu', 'Kumar', '9876500000');
  const s2 = await student('STU002', 'Priya', 'priya@email.com', '2006-05-12', 'Female', cs, 1, '9876543211', 'Coimbatore, Tamil Nadu', 'Ramesh', '9876500001');
  const s3 = await student('STU003', 'Arun', 'arun@email.com', '2006-03-10', 'Male', ec, 1, '9876543212', 'Madurai, Tamil Nadu', 'Suresh', '9876500002');
  const s4 = await student('STU004', 'Kavya', 'kavya@email.com', '2007-08-22', 'Female', cs, 1, '9876543213', 'Salem, Tamil Nadu', 'Mohan', '9876500003');

  const today = new Date();
  for (let d = 0; d < 5; d++) {
    const date = new Date(today.getTime() - d * 86400000).toISOString().slice(0, 10);
    for (const [s, st] of [[s1, 'Present'], [s2, d % 2 ? 'Absent' : 'Present'], [s4, 'Present']]) {
      await pool.query('INSERT INTO attendance (student_id,course_id,date,status) VALUES ($1,$2,$3,$4)', [s, c1, date, st]);
    }
    await pool.query('INSERT INTO attendance (student_id,course_id,date,status) VALUES ($1,$2,$3,$4)', [s3, c3, date, 'Present']);
  }
  const exam = async (name, c, date) =>
    (await pool.query('INSERT INTO examinations (name,course_id,exam_date,max_marks,pass_marks) VALUES ($1,$2,$3,100,40) RETURNING id', [name, c, date])).rows[0].id;
  const e1 = await exam('Internal Test 1', c1, new Date(today.getTime() - 10 * 86400000).toISOString().slice(0, 10));
  await exam('Semester Exam', c2, new Date(today.getTime() + 20 * 86400000).toISOString().slice(0, 10));
  for (const [s, m] of [[s1, 88], [s2, 72], [s4, 35]]) {
    await pool.query('INSERT INTO marks (exam_id,student_id,marks_obtained) VALUES ($1,$2,$3)', [e1, s, m]);
  }
  console.log('[seed] demo data loaded');
}

async function run() {
  await migrate();
  await ensureAdmin();
  if (env.seedDemo) await seedDemo();
}

module.exports = { run, ensureAdmin, seedDemo };

if (require.main === module) {
  run()
    .then(() => pool.end())
    .catch((err) => { console.error('[seed] failed:', err.message); process.exit(1); });
}
