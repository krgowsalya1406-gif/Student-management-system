const db = require('../config/db');
const { HttpError, asyncHandler, notFound, idParam, paging } = require('../utils/http');
const { nextStudentCode } = require('../utils/studentCode');

const SELECT = `SELECT s.*, d.name AS department_name, d.code AS department_code
                  FROM students s LEFT JOIN departments d ON d.id = s.department_id`;

exports.list = asyncHandler(async (req, res) => {
  const { q, department_id, status, gender, year } = req.query;
  const { limit, page, offset } = paging(req.query);
  const where = [];
  const params = [];
  const add = (sql, val) => { params.push(val); where.push(sql.replace('?', `$${params.length}`)); };
  if (q) {
    params.push(`%${q}%`);
    const n = params.length;
    where.push(`(s.name ILIKE $${n} OR s.email ILIKE $${n} OR s.student_code ILIKE $${n} OR s.phone ILIKE $${n})`);
  }
  if (department_id) add('s.department_id = ?', idParam(department_id));
  if (status) add('s.status = ?', status);
  if (gender) add('s.gender = ?', gender);
  if (year) add('s.year = ?', Number(year));
  const w = where.length ? 'WHERE ' + where.join(' AND ') : '';
  const total = (await db.query(`SELECT COUNT(*)::int AS n FROM students s ${w}`, params)).rows[0].n;
  const { rows } = await db.query(
    `${SELECT} ${w} ORDER BY s.created_at DESC, s.id DESC LIMIT ${limit} OFFSET ${offset}`,
    params
  );
  res.json({ data: rows, meta: { total, page, limit, pages: Math.max(Math.ceil(total / limit), 1) } });
});

exports.get = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  if (req.user.role !== 'admin' && req.user.student_id !== id) throw new HttpError(403, 'You can only view your own record');
  const { rows } = await db.query(`${SELECT} WHERE s.id=$1`, [id]);
  if (!rows.length) throw notFound('Student');
  res.json({ data: rows[0] });
});

exports.create = asyncHandler(async (req, res) => {
  const b = req.body;
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    const code = b.student_code || (await nextStudentCode(client));
    const { rows } = await client.query(
      `INSERT INTO students (student_code,name,email,phone,dob,gender,address,parent_name,parent_phone,department_id,year,status,user_id)
       VALUES ($1,$2,$3::varchar,$4,$5,$6,$7,$8,$9,$10,$11,$12,
         (SELECT u.id FROM users u WHERE u.email=$3::varchar AND u.role='student'
            AND NOT EXISTS (SELECT 1 FROM students x WHERE x.user_id=u.id)))
       RETURNING id`,
      [code, b.name, b.email, b.phone, b.dob, b.gender, b.address, b.parent_name, b.parent_phone, b.department_id, b.year, b.status]
    );
    await client.query('COMMIT');
    const created = (await db.query(`${SELECT} WHERE s.id=$1`, [rows[0].id])).rows[0];
    res.status(201).json({ data: created, message: 'Student added' });
  } catch (e) {
    await client.query('ROLLBACK');
    throw e;
  } finally {
    client.release();
  }
});

exports.update = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const b = req.body;
  const { rowCount } = await db.query(
    `UPDATE students SET student_code=COALESCE($1,student_code), name=$2, email=$3, phone=$4, dob=$5, gender=$6, address=$7,
            parent_name=$8, parent_phone=$9, department_id=$10, year=$11, status=$12 WHERE id=$13`,
    [b.student_code, b.name, b.email, b.phone, b.dob, b.gender, b.address, b.parent_name, b.parent_phone, b.department_id, b.year, b.status, id]
  );
  if (!rowCount) throw notFound('Student');
  const updated = (await db.query(`${SELECT} WHERE s.id=$1`, [id])).rows[0];
  res.json({ data: updated, message: 'Student updated' });
});

exports.remove = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    const { rows } = await client.query('DELETE FROM students WHERE id=$1 RETURNING user_id', [id]);
    if (!rows.length) throw notFound('Student');
    // A student's login goes with the student record (attendance and marks cascade in the DB)
    if (rows[0].user_id) await client.query("DELETE FROM users WHERE id=$1 AND role='student'", [rows[0].user_id]);
    await client.query('COMMIT');
    res.json({ message: 'Student deleted' });
  } catch (e) {
    await client.query('ROLLBACK');
    throw e;
  } finally {
    client.release();
  }
});
