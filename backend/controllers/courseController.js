const db = require('../config/db');
const { asyncHandler, notFound, idParam } = require('../utils/http');

const SELECT = `SELECT c.*, d.name AS department_name, d.code AS department_code, t.name AS teacher_name,
  (SELECT COUNT(*)::int FROM students s WHERE s.department_id=c.department_id AND s.status='Active') AS student_count
  FROM courses c JOIN departments d ON d.id=c.department_id LEFT JOIN teachers t ON t.id=c.teacher_id`;

exports.list = asyncHandler(async (req, res) => {
  const { q, department_id, semester } = req.query;
  const params = [];
  const where = [];
  if (q) { params.push(`%${q}%`); where.push(`(c.name ILIKE $${params.length} OR c.code ILIKE $${params.length})`); }
  if (department_id) { params.push(idParam(department_id)); where.push(`c.department_id=$${params.length}`); }
  if (semester) { params.push(Number(semester)); where.push(`c.semester=$${params.length}`); }
  const { rows } = await db.query(`${SELECT} ${where.length ? 'WHERE ' + where.join(' AND ') : ''} ORDER BY c.code`, params);
  res.json({ data: rows });
});

exports.get = asyncHandler(async (req, res) => {
  const { rows } = await db.query(`${SELECT} WHERE c.id=$1`, [idParam(req.params.id)]);
  if (!rows.length) throw notFound('Course');
  res.json({ data: rows[0] });
});

exports.create = asyncHandler(async (req, res) => {
  const { code, name, credits, semester, department_id, teacher_id } = req.body;
  const { rows } = await db.query(
    'INSERT INTO courses (code,name,credits,semester,department_id,teacher_id) VALUES ($1,$2,$3,$4,$5,$6) RETURNING id',
    [code, name, credits, semester, department_id, teacher_id]
  );
  res.status(201).json({ data: (await db.query(`${SELECT} WHERE c.id=$1`, [rows[0].id])).rows[0], message: 'Course added' });
});

exports.update = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const { code, name, credits, semester, department_id, teacher_id } = req.body;
  const { rowCount } = await db.query(
    'UPDATE courses SET code=$1,name=$2,credits=$3,semester=$4,department_id=$5,teacher_id=$6 WHERE id=$7',
    [code, name, credits, semester, department_id, teacher_id, id]
  );
  if (!rowCount) throw notFound('Course');
  res.json({ data: (await db.query(`${SELECT} WHERE c.id=$1`, [id])).rows[0], message: 'Course updated' });
});

exports.remove = asyncHandler(async (req, res) => {
  const { rowCount } = await db.query('DELETE FROM courses WHERE id=$1', [idParam(req.params.id)]);
  if (!rowCount) throw notFound('Course');
  res.json({ message: 'Course deleted (its attendance and examinations were removed too)' });
});
