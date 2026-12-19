const db = require('../config/db');
const { asyncHandler, notFound, idParam } = require('../utils/http');

const SELECT = `SELECT e.*, c.code AS course_code, c.name AS course_name,
  (SELECT COUNT(*)::int FROM marks m WHERE m.exam_id=e.id) AS marks_count
  FROM examinations e JOIN courses c ON c.id=e.course_id`;

exports.list = asyncHandler(async (req, res) => {
  const { course_id, q, when } = req.query;
  const params = [];
  const where = [];
  if (course_id) { params.push(idParam(course_id)); where.push(`e.course_id=$${params.length}`); }
  if (q) { params.push(`%${q}%`); where.push(`(e.name ILIKE $${params.length} OR c.name ILIKE $${params.length} OR c.code ILIKE $${params.length})`); }
  if (when === 'upcoming') where.push('e.exam_date >= CURRENT_DATE');
  if (when === 'past') where.push('e.exam_date < CURRENT_DATE');
  const { rows } = await db.query(`${SELECT} ${where.length ? 'WHERE ' + where.join(' AND ') : ''} ORDER BY e.exam_date DESC, e.id DESC`, params);
  res.json({ data: rows });
});

exports.get = asyncHandler(async (req, res) => {
  const { rows } = await db.query(`${SELECT} WHERE e.id=$1`, [idParam(req.params.id)]);
  if (!rows.length) throw notFound('Examination');
  res.json({ data: rows[0] });
});

exports.create = asyncHandler(async (req, res) => {
  const { name, course_id, exam_date, max_marks, pass_marks } = req.body;
  const { rows } = await db.query(
    'INSERT INTO examinations (name,course_id,exam_date,max_marks,pass_marks) VALUES ($1,$2,$3,$4,$5) RETURNING id',
    [name, course_id, exam_date, max_marks, pass_marks]
  );
  res.status(201).json({ data: (await db.query(`${SELECT} WHERE e.id=$1`, [rows[0].id])).rows[0], message: 'Examination added' });
});

exports.update = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const { name, course_id, exam_date, max_marks, pass_marks } = req.body;
  const { rowCount } = await db.query(
    'UPDATE examinations SET name=$1,course_id=$2,exam_date=$3,max_marks=$4,pass_marks=$5 WHERE id=$6',
    [name, course_id, exam_date, max_marks, pass_marks, id]
  );
  if (!rowCount) throw notFound('Examination');
  res.json({ data: (await db.query(`${SELECT} WHERE e.id=$1`, [id])).rows[0], message: 'Examination updated' });
});

exports.remove = asyncHandler(async (req, res) => {
  const { rowCount } = await db.query('DELETE FROM examinations WHERE id=$1', [idParam(req.params.id)]);
  if (!rowCount) throw notFound('Examination');
  res.json({ message: 'Examination deleted (its marks were removed too)' });
});
