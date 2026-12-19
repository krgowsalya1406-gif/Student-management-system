const db = require('../config/db');
const { HttpError, asyncHandler, notFound, idParam, paging } = require('../utils/http');

function grade(pct, passed) {
  if (!passed) return 'F';
  if (pct >= 90) return 'A+';
  if (pct >= 80) return 'A';
  if (pct >= 70) return 'B';
  if (pct >= 60) return 'C';
  return 'D';
}
const decorate = (r) => {
  const percentage = Math.round((r.marks_obtained / r.max_marks) * 1000) / 10;
  const passed = r.marks_obtained >= r.pass_marks;
  return { ...r, percentage, result: passed ? 'Pass' : 'Fail', grade: grade(percentage, passed) };
};

exports.list = asyncHandler(async (req, res) => {
  const { exam_id, course_id } = req.query;
  let { student_id } = req.query;
  if (req.user.role !== 'admin') student_id = req.user.student_id;
  if (req.user.role !== 'admin' && !student_id) return res.json({ data: [], meta: { total: 0, page: 1, limit: 15, pages: 1 } });
  const { limit, page, offset } = paging(req.query, 15);
  const params = [];
  const where = [];
  if (student_id) { params.push(idParam(student_id)); where.push(`m.student_id=$${params.length}`); }
  if (exam_id) { params.push(idParam(exam_id)); where.push(`m.exam_id=$${params.length}`); }
  if (course_id) { params.push(idParam(course_id)); where.push(`e.course_id=$${params.length}`); }
  const w = where.length ? 'WHERE ' + where.join(' AND ') : '';
  const base = `FROM marks m JOIN examinations e ON e.id=m.exam_id JOIN courses c ON c.id=e.course_id JOIN students s ON s.id=m.student_id ${w}`;
  const total = (await db.query(`SELECT COUNT(*)::int n ${base}`, params)).rows[0].n;
  const { rows } = await db.query(
    `SELECT m.id, m.marks_obtained, m.updated_at, e.id AS exam_id, e.name AS exam_name, e.exam_date, e.max_marks, e.pass_marks,
            c.code AS course_code, c.name AS course_name, s.id AS student_id, s.name AS student_name, s.student_code
       ${base} ORDER BY e.exam_date DESC, s.name LIMIT ${limit} OFFSET ${offset}`,
    params
  );
  res.json({ data: rows.map(decorate), meta: { total, page, limit, pages: Math.max(Math.ceil(total / limit), 1) } });
});

/** Mark entry sheet: every active student of the exam's course department with any existing mark. */
exports.sheet = asyncHandler(async (req, res) => {
  const examId = idParam(req.query.exam_id);
  const exam = (await db.query(
    `SELECT e.*, c.department_id, c.code AS course_code, c.name AS course_name FROM examinations e JOIN courses c ON c.id=e.course_id WHERE e.id=$1`,
    [examId]
  )).rows[0];
  if (!exam) throw notFound('Examination');
  const { rows } = await db.query(
    `SELECT s.id AS student_id, s.student_code, s.name, m.marks_obtained
       FROM students s LEFT JOIN marks m ON m.student_id=s.id AND m.exam_id=$1
      WHERE s.department_id=$2 AND s.status='Active' ORDER BY s.name`,
    [examId, exam.department_id]
  );
  res.json({ data: rows, exam });
});

exports.bulk = asyncHandler(async (req, res) => {
  const { exam_id, entries } = req.body;
  const exam = (await db.query(
    'SELECT e.max_marks, c.department_id FROM examinations e JOIN courses c ON c.id=e.course_id WHERE e.id=$1', [exam_id]
  )).rows[0];
  if (!exam) throw notFound('Examination');
  const over = entries.find((e) => e.marks_obtained > exam.max_marks);
  if (over) throw new HttpError(400, `Marks cannot exceed ${exam.max_marks}`, { marks_obtained: `Maximum is ${exam.max_marks}` });
  const client = await db.pool.connect();
  try {
    await client.query('BEGIN');
    const ok = await client.query('SELECT id FROM students WHERE department_id=$1 AND id = ANY($2::int[])', [
      exam.department_id, entries.map((e) => e.student_id),
    ]);
    const allowed = new Set(ok.rows.map((r) => r.id));
    const bad = entries.find((e) => !allowed.has(e.student_id));
    if (bad) throw new HttpError(400, `Student ${bad.student_id} is not in this exam's department`);
    for (const e of entries) {
      await client.query(
        `INSERT INTO marks (exam_id,student_id,marks_obtained) VALUES ($1,$2,$3)
         ON CONFLICT (exam_id,student_id) DO UPDATE SET marks_obtained=EXCLUDED.marks_obtained, updated_at=NOW()`,
        [exam_id, e.student_id, e.marks_obtained]
      );
    }
    await client.query('COMMIT');
    res.json({ message: `Marks saved for ${entries.length} student(s)` });
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  } finally {
    client.release();
  }
});

exports.remove = asyncHandler(async (req, res) => {
  const { rowCount } = await db.query('DELETE FROM marks WHERE id=$1', [idParam(req.params.id)]);
  if (!rowCount) throw notFound('Mark');
  res.json({ message: 'Mark deleted' });
});
