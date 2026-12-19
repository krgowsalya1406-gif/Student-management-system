const db = require('../config/db');
const { asyncHandler, notFound, idParam } = require('../utils/http');

const SELECT = `SELECT d.*,
  (SELECT COUNT(*)::int FROM students s WHERE s.department_id=d.id) AS student_count,
  (SELECT COUNT(*)::int FROM courses c WHERE c.department_id=d.id) AS course_count,
  (SELECT COUNT(*)::int FROM teachers t WHERE t.department_id=d.id) AS teacher_count
  FROM departments d`;

exports.list = asyncHandler(async (req, res) => {
  const { q } = req.query;
  const params = [];
  let w = '';
  if (q) { params.push(`%${q}%`); w = 'WHERE d.name ILIKE $1 OR d.code ILIKE $1 OR d.head ILIKE $1'; }
  const { rows } = await db.query(`${SELECT} ${w} ORDER BY d.name`, params);
  res.json({ data: rows });
});

exports.get = asyncHandler(async (req, res) => {
  const { rows } = await db.query(`${SELECT} WHERE d.id=$1`, [idParam(req.params.id)]);
  if (!rows.length) throw notFound('Department');
  res.json({ data: rows[0] });
});

exports.create = asyncHandler(async (req, res) => {
  const { code, name, head, description } = req.body;
  const { rows } = await db.query(
    'INSERT INTO departments (code,name,head,description) VALUES ($1,$2,$3,$4) RETURNING id',
    [code, name, head, description]
  );
  const data = (await db.query(`${SELECT} WHERE d.id=$1`, [rows[0].id])).rows[0];
  res.status(201).json({ data, message: 'Department added' });
});

exports.update = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const { code, name, head, description } = req.body;
  const { rowCount } = await db.query(
    'UPDATE departments SET code=$1,name=$2,head=$3,description=$4 WHERE id=$5',
    [code, name, head, description, id]
  );
  if (!rowCount) throw notFound('Department');
  res.json({ data: (await db.query(`${SELECT} WHERE d.id=$1`, [id])).rows[0], message: 'Department updated' });
});

exports.remove = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  // courses.department_id is RESTRICT: departments with courses cannot be deleted (409 from the DB)
  const { rowCount } = await db.query('DELETE FROM departments WHERE id=$1', [id]);
  if (!rowCount) throw notFound('Department');
  res.json({ message: 'Department deleted' });
});
