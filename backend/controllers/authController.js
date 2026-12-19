const crypto = require('crypto');
const bcrypt = require('bcryptjs');
const db = require('../config/db');
const env = require('../config/env');
const { HttpError, asyncHandler } = require('../utils/http');
const { setAuthCookie, clearAuthCookie } = require('../middleware/auth');
const { nextStudentCode } = require('../utils/studentCode');

const publicUser = (u) => ({ id: u.id, name: u.name, email: u.email, phone: u.phone, role: u.role, student_id: u.student_id ?? null });
const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex');

exports.register = asyncHandler(async (req, res) => {
  const { name, email, password, phone } = req.body;
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    const hash = await bcrypt.hash(password, 12);
    const { rows } = await client.query(
      "INSERT INTO users (name,email,phone,password_hash,role) VALUES ($1,$2,$3,$4,'student') RETURNING id,name,email,phone,role",
      [name, email, phone, hash]
    );
    const user = rows[0];
    // Claim a student record an administrator already created for this e-mail, else create one
    const claimed = await client.query(
      'UPDATE students SET user_id=$1 WHERE email=$2 AND user_id IS NULL RETURNING id',
      [user.id, email]
    );
    let studentId = claimed.rows[0]?.id;
    if (!studentId) {
      const code = await nextStudentCode(client);
      const ins = await client.query(
        'INSERT INTO students (student_code,user_id,name,email,phone) VALUES ($1,$2,$3,$4,$5) RETURNING id',
        [code, user.id, name, email, phone]
      );
      studentId = ins.rows[0].id;
    }
    await client.query('COMMIT');
    user.student_id = studentId;
    setAuthCookie(res, user);
    res.status(201).json({ user: publicUser(user) });
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  } finally {
    client.release();
  }
});

exports.login = asyncHandler(async (req, res) => {
  const { email, password } = req.body;
  const { rows } = await db.query(
    `SELECT u.*, s.id AS student_id FROM users u LEFT JOIN students s ON s.user_id=u.id WHERE u.email=$1`,
    [email]
  );
  const user = rows[0];
  // Same message for unknown e-mail and wrong password (no account enumeration)
  const ok = user && (await bcrypt.compare(password, user.password_hash));
  if (!ok) throw new HttpError(401, 'Invalid email or password');
  setAuthCookie(res, user);
  res.json({ user: publicUser(user) });
});

exports.logout = (_req, res) => {
  clearAuthCookie(res);
  res.json({ message: 'Signed out' });
};

exports.me = asyncHandler(async (req, res) => {
  let student = null;
  if (req.user.student_id) {
    const r = await db.query(
      `SELECT s.*, d.name AS department_name FROM students s LEFT JOIN departments d ON d.id=s.department_id WHERE s.id=$1`,
      [req.user.student_id]
    );
    student = r.rows[0] || null;
  }
  res.json({ user: publicUser(req.user), student });
});

exports.updateMe = asyncHandler(async (req, res) => {
  const { name, phone, address, parent_name, parent_phone } = req.body;
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    await client.query('UPDATE users SET name=$1, phone=$2 WHERE id=$3', [name, phone, req.user.id]);
    if (req.user.student_id) {
      await client.query(
        'UPDATE students SET name=$1, phone=$2, address=$3, parent_name=$4, parent_phone=$5 WHERE id=$6',
        [name, phone, address, parent_name, parent_phone, req.user.student_id]
      );
    }
    await client.query('COMMIT');
  } catch (e) {
    await client.query('ROLLBACK');
    throw e;
  } finally {
    client.release();
  }
  res.json({ message: 'Profile updated' });
});

exports.changePassword = asyncHandler(async (req, res) => {
  const { current_password, new_password } = req.body;
  const { rows } = await db.query('SELECT password_hash FROM users WHERE id=$1', [req.user.id]);
  if (!(await bcrypt.compare(current_password, rows[0].password_hash))) {
    throw new HttpError(400, 'Current password is incorrect', { current_password: 'Current password is incorrect' });
  }
  await db.query('UPDATE users SET password_hash=$1 WHERE id=$2', [await bcrypt.hash(new_password, 12), req.user.id]);
  res.json({ message: 'Password changed' });
});

exports.forgotPassword = asyncHandler(async (req, res) => {
  const { email } = req.body;
  const { rows } = await db.query('SELECT id FROM users WHERE email=$1', [email]);
  const out = { message: 'If that email is registered, a password reset link has been generated.' };
  if (rows.length) {
    const token = crypto.randomBytes(32).toString('hex');
    await db.query(
      "UPDATE users SET reset_token_hash=$1, reset_expires=NOW() + INTERVAL '30 minutes' WHERE id=$2",
      [sha256(token), rows[0].id]
    );
    const link = `${req.protocol}://${req.get('host')}/resetpassword.html?token=${token}`;
    // No mail server is bundled: outside production the link is returned so the flow can be used and tested.
    if (!env.isProd) { out.dev_reset_link = link; console.log('[auth] password reset link:', link); }
  }
  res.json(out);
});

exports.resetPassword = asyncHandler(async (req, res) => {
  const { token, password } = req.body;
  const { rows } = await db.query(
    'SELECT id FROM users WHERE reset_token_hash=$1 AND reset_expires > NOW()',
    [sha256(token)]
  );
  if (!rows.length) throw new HttpError(400, 'Reset link is invalid or has expired');
  await db.query(
    'UPDATE users SET password_hash=$1, reset_token_hash=NULL, reset_expires=NULL WHERE id=$2',
    [await bcrypt.hash(password, 12), rows[0].id]
  );
  res.json({ message: 'Password updated. You can sign in now.' });
});
