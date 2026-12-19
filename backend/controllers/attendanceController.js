const db = require('../config/db');
const { HttpError, asyncHandler, notFound, idParam, paging } = require('../utils/http');

const today = () => new Date().toISOString().slice(0, 10);

/** Students expected in a course = active students of the course's department, with any recorded status for the date. */
exports.sheet = asyncHandler(async (req, res) => {
  const courseId = idParam(req.query.course_id);
  const date = req.query.date || today();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new HttpError(400, 'Invalid date');
  const course = (await db.query('SELECT id, code, name, department_id FROM courses WHERE id=$1', [courseId])).rows[0];
  if (!course) throw notFound('Course');
  const { rows } = await db.query(
    `SELECT s.id AS student_id, s.student_code, s.name, a.status
       FROM students s LEFT JOIN attendance a ON a.student_id=s.id AND a.course_id=$1 AND a.date=$2
      WHERE s.department_id=$3 AND s.status='Active' ORDER BY s.name`,
    [courseId, date, course.department_id]
  );
  res.json({ data: rows, course, date, recorded: rows.some((r) => r.status) });
});

exports.bulk = asyncHandler(async (req, res) => {
  const { course_id, date, records } = req.body;
  if (date > today()) throw new HttpError(400, 'Attendance cannot be recorded for a future date', { date: 'Future dates are not allowed' });
  const course = (await db.query('SELECT department_id FROM courses WHERE id=$1', [course_id])).rows[0];
  if (!course) throw notFound('Course');
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    const valid = await client.query('SELECT id FROM students WHERE department_id=$1 AND id = ANY($2::int[])', [
      course.department_id, records.map((r) => r.student_id),
    ]);
    const allowed = new Set(valid.rows.map((r) => r.id));
    const bad = records.find((r) => !allowed.has(r.student_id));
    if (bad) throw new HttpError(400, `Student ${bad.student_id} does not belong to this course's department`);
    for (const r of records) {
      await client.query(
        `INSERT INTO attendance (student_id,course_id,date,status) VALUES ($1,$2,$3,$4)
         ON CONFLICT (student_id,course_id,date) DO UPDATE SET status=EXCLUDED.status`,
        [r.student_id, course_id, date, r.status]
      );
    }
    await client.query('COMMIT');
    res.json({ message: `Attendance saved for ${records.length} student(s)` });
  } catch (e) {
    await client.query('ROLLBACK');
    throw e;
  } finally {
    client.release();
  }
});

exports.list = asyncHandler(async (req, res) => {
  const { course_id, from, to, status } = req.query;
  let { student_id } = req.query;
  if (req.user.role !== 'admin') student_id = req.user.student_id; // students only see their own
  if (req.user.role !== 'admin' && !student_id) return res.json({ data: [], meta: { total: 0, page: 1, limit: 10, pages: 1 } });
  const { limit, page, offset } = paging(req.query, 15);
  const params = [];
  const where = [];
  if (student_id) { params.push(idParam(student_id)); where.push(`a.student_id=$${params.length}`); }
  if (course_id) { params.push(idParam(course_id)); where.push(`a.course_id=$${params.length}`); }
  if (from) { params.push(from); where.push(`a.date >= $${params.length}`); }
  if (to) { params.push(to); where.push(`a.date <= $${params.length}`); }
  if (status) { params.push(status); where.push(`a.status = $${params.length}`); }
  const w = where.length ? 'WHERE ' + where.join(' AND ') : '';
  const total = (await db.query(`SELECT COUNT(*)::int n FROM attendance a ${w}`, params)).rows[0].n;
  const { rows } = await db.query(
    `SELECT a.id, a.date, a.status, s.id AS student_id, s.name AS student_name, s.student_code,
            c.id AS course_id, c.code AS course_code, c.name AS course_name
       FROM attendance a JOIN students s ON s.id=a.student_id JOIN courses c ON c.id=a.course_id
       ${w} ORDER BY a.date DESC, s.name LIMIT ${limit} OFFSET ${offset}`,
    params
  );
  res.json({ data: rows, meta: { total, page, limit, pages: Math.max(Math.ceil(total / limit), 1) } });
});

/** Per student & course totals and percentage (Present + Late count as attended). */
exports.summary = asyncHandler(async (req, res) => {
  let { student_id, course_id } = req.query;
  if (req.user.role !== 'admin') student_id = req.user.student_id;
  if (req.user.role !== 'admin' && !student_id) return res.json({ data: [] });
  const params = [];
  const where = [];
  if (student_id) { params.push(idParam(student_id)); where.push(`a.student_id=$${params.length}`); }
  if (course_id) { params.push(idParam(course_id)); where.push(`a.course_id=$${params.length}`); }
  const { rows } = await db.query(
    `SELECT s.id AS student_id, s.name AS student_name, s.student_code, c.id AS course_id, c.code AS course_code, c.name AS course_name,
            COUNT(*)::int AS total,
            COUNT(*) FILTER (WHERE a.status='Present')::int AS present,
            COUNT(*) FILTER (WHERE a.status='Late')::int AS late,
            COUNT(*) FILTER (WHERE a.status='Absent')::int AS absent,
            ROUND(100.0 * COUNT(*) FILTER (WHERE a.status<>'Absent') / COUNT(*), 1) AS percentage
       FROM attendance a JOIN students s ON s.id=a.student_id JOIN courses c ON c.id=a.course_id
       ${where.length ? 'WHERE ' + where.join(' AND ') : ''}
      GROUP BY s.id, c.id ORDER BY s.name, c.code`,
    params
  );
  res.json({ data: rows });
});

exports.remove = asyncHandler(async (req, res) => {
  const { rowCount } = await db.query('DELETE FROM attendance WHERE id=$1', [idParam(req.params.id)]);
  if (!rowCount) throw notFound('Attendance record');
  res.json({ message: 'Attendance record deleted' });
});
