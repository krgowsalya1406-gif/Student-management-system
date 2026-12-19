const db = require('../config/db');
const { asyncHandler, notFound, idParam } = require('../utils/http');

const SELECT = `SELECT t.*, d.name AS department_name FROM teachers t LEFT JOIN departments d ON d.id=t.department_id`;

exports.list = asyncHandler(async (req, res) => {
  const { q, department_id } = req.query;
  const params = [];
  const where = [];
  if (q) { params.push(`%${q}%`); where.push(`(t.name ILIKE $${params.length} OR t.email ILIKE $${params.length})`); }
  if (department_id) { params.push(idParam(department_id)); where.push(`t.department_id=$${params.length}`); }
  const { rows } = await db.query(`${SELECT} ${where.length ? 'WHERE ' + where.join(' AND ') : ''} ORDER BY t.name`, params);
  res.json({ data: rows });
});

exports.get = asyncHandler(async (req, res) => {
  const { rows } = await db.query(`${SELECT} WHERE t.id=$1`, [idParam(req.params.id)]);
  if (!rows.length) throw notFound('Teacher');
  res.json({ data: rows[0] });
});

exports.create = asyncHandler(async (req, res) => {
  const { name, email, phone, designation, department_id } = req.body;
  const { rows } = await db.query(
    'INSERT INTO teachers (name,email,phone,designation,department_id) VALUES ($1,$2,$3,$4,$5) RETURNING id',
    [name, email, phone, designation, department_id]
  );
  res.status(201).json({ data: (await db.query(`${SELECT} WHERE t.id=$1`, [rows[0].id])).rows[0], message: 'Teacher added' });
});

exports.update = asyncHandler(async (req, res) => {
  const id = idParam(req.params.id);
  const { name, email, phone, designation, department_id } = req.body;
  const { rowCount } = await db.query(
    'UPDATE teachers SET name=$1,email=$2,phone=$3,designation=$4,department_id=$5 WHERE id=$6',
    [name, email, phone, designation, department_id, id]
  );
  if (!rowCount) throw notFound('Teacher');
  res.json({ data: (await db.query(`${SELECT} WHERE t.id=$1`, [id])).rows[0], message: 'Teacher updated' });
});

exports.remove = asyncHandler(async (req, res) => {
  const { rowCount } = await db.query('DELETE FROM teachers WHERE id=$1', [idParam(req.params.id)]);
  if (!rowCount) throw notFound('Teacher');
  res.json({ message: 'Teacher deleted' });
});
