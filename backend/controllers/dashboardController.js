const db = require('../config/db');
const { asyncHandler, HttpError } = require('../utils/http');

const one = async (sql, p) => (await db.query(sql, p)).rows[0];

exports.admin = asyncHandler(async (_req, res) => {
  const [counts, attToday, attOverall, trend, exams, passStats, recentStudents, deptBreakdown] = await Promise.all([
    one(`SELECT (SELECT COUNT(*)::int FROM students) AS students,
                (SELECT COUNT(*)::int FROM students WHERE status='Active') AS active_students,
                (SELECT COUNT(*)::int FROM departments) AS departments,
                (SELECT COUNT(*)::int FROM courses) AS courses,
                (SELECT COUNT(*)::int FROM teachers) AS teachers`),
    one(`SELECT COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE status='Present')::int AS present,
                COUNT(*) FILTER (WHERE status='Late')::int AS late,
                COUNT(*) FILTER (WHERE status='Absent')::int AS absent
           FROM attendance WHERE date = CURRENT_DATE`),
    one(`SELECT COUNT(*)::int AS total,
                ROUND(100.0 * COUNT(*) FILTER (WHERE status<>'Absent') / NULLIF(COUNT(*),0), 1) AS percentage FROM attendance`),
    db.query(`SELECT to_char(d::date,'YYYY-MM-DD') AS date, to_char(d::date,'Dy') AS label,
                     COUNT(a.id)::int AS total,
                     ROUND(100.0 * COUNT(a.id) FILTER (WHERE a.status<>'Absent') / NULLIF(COUNT(a.id),0), 1) AS percentage
                FROM generate_series(CURRENT_DATE - 6, CURRENT_DATE, '1 day') d
                LEFT JOIN attendance a ON a.date = d::date GROUP BY d ORDER BY d`),
    one(`SELECT COUNT(*)::int AS total,
                COUNT(*) FILTER (WHERE exam_date >= CURRENT_DATE)::int AS upcoming,
                COUNT(*) FILTER (WHERE exam_date < CURRENT_DATE)::int AS completed FROM examinations`),
    one(`SELECT COUNT(*)::int AS results,
                COUNT(*) FILTER (WHERE m.marks_obtained >= e.pass_marks)::int AS passed,
                ROUND(100.0 * COUNT(*) FILTER (WHERE m.marks_obtained >= e.pass_marks) / NULLIF(COUNT(*),0), 1) AS pass_percentage,
                ROUND(AVG(100.0 * m.marks_obtained / e.max_marks), 1) AS average_percentage
           FROM marks m JOIN examinations e ON e.id=m.exam_id`),
    db.query(`SELECT s.id, s.student_code, s.name, s.email, s.created_at, d.name AS department_name
                FROM students s LEFT JOIN departments d ON d.id=s.department_id ORDER BY s.created_at DESC, s.id DESC LIMIT 5`),
    db.query(`SELECT COALESCE(d.name,'Unassigned') AS name, COUNT(s.id)::int AS students
                FROM students s LEFT JOIN departments d ON d.id=s.department_id GROUP BY d.name ORDER BY students DESC LIMIT 6`),
  ]);

  // Recent academic activity merged from real records
  const [actAtt, actExam, actMarks, actStu] = await Promise.all([
    db.query(`SELECT MAX(a.created_at) AS at, c.code, c.name, a.date::text AS date, COUNT(*)::int AS n
                FROM attendance a JOIN courses c ON c.id=a.course_id GROUP BY c.id, a.date ORDER BY at DESC LIMIT 5`),
    db.query(`SELECT e.created_at AS at, e.name, c.code FROM examinations e JOIN courses c ON c.id=e.course_id ORDER BY e.created_at DESC LIMIT 5`),
    db.query(`SELECT MAX(m.updated_at) AS at, e.name, COUNT(*)::int AS n FROM marks m JOIN examinations e ON e.id=m.exam_id GROUP BY e.id ORDER BY at DESC LIMIT 5`),
    db.query(`SELECT created_at AS at, name FROM students ORDER BY created_at DESC LIMIT 5`),
  ]);
  const activity = [
    ...actAtt.rows.map((r) => ({ type: 'attendance', at: r.at, text: `Attendance recorded for ${r.code} ${r.name} (${r.date}, ${r.n} students)` })),
    ...actExam.rows.map((r) => ({ type: 'exam', at: r.at, text: `Examination "${r.name}" scheduled for ${r.code}` })),
    ...actMarks.rows.map((r) => ({ type: 'marks', at: r.at, text: `Marks updated for "${r.name}" (${r.n} students)` })),
    ...actStu.rows.map((r) => ({ type: 'student', at: r.at, text: `${r.name} was registered as a student` })),
  ].sort((a, b) => new Date(b.at) - new Date(a.at)).slice(0, 8);

  res.json({
    counts,
    attendance: { today: attToday, overall: attOverall, trend: trend.rows },
    exams: { ...exams, ...passStats },
    recent_students: recentStudents.rows,
    departments: deptBreakdown.rows,
    activity,
  });
});

exports.student = asyncHandler(async (req, res) => {
  const sid = req.user.student_id;
  if (!sid) throw new HttpError(404, 'No student profile is linked to this account');
  const student = (await db.query(
    `SELECT s.*, d.name AS department_name FROM students s LEFT JOIN departments d ON d.id=s.department_id WHERE s.id=$1`, [sid]
  )).rows[0];
  const [att, courses, marks, upcoming] = await Promise.all([
    one(`SELECT COUNT(*)::int AS total, COUNT(*) FILTER (WHERE status='Absent')::int AS absent,
                ROUND(100.0 * COUNT(*) FILTER (WHERE status<>'Absent') / NULLIF(COUNT(*),0), 1) AS percentage
           FROM attendance WHERE student_id=$1`, [sid]),
    db.query(`SELECT c.code, c.name, COUNT(a.id)::int AS total,
                     ROUND(100.0 * COUNT(a.id) FILTER (WHERE a.status<>'Absent') / NULLIF(COUNT(a.id),0), 1) AS percentage
                FROM courses c LEFT JOIN attendance a ON a.course_id=c.id AND a.student_id=$1
               WHERE c.department_id=$2 GROUP BY c.id ORDER BY c.code`, [sid, student.department_id]),
    db.query(`SELECT e.name AS exam_name, c.code AS course_code, m.marks_obtained, e.max_marks, e.pass_marks, e.exam_date
                FROM marks m JOIN examinations e ON e.id=m.exam_id JOIN courses c ON c.id=e.course_id
               WHERE m.student_id=$1 ORDER BY e.exam_date DESC LIMIT 5`, [sid]),
    db.query(`SELECT e.name, e.exam_date, e.max_marks, c.code AS course_code, c.name AS course_name
                FROM examinations e JOIN courses c ON c.id=e.course_id
               WHERE e.exam_date >= CURRENT_DATE AND c.department_id=$1 ORDER BY e.exam_date LIMIT 5`, [student.department_id]),
  ]);
  const avg = await one(
    `SELECT ROUND(AVG(100.0 * m.marks_obtained / e.max_marks), 1) AS average_percentage
       FROM marks m JOIN examinations e ON e.id=m.exam_id WHERE m.student_id=$1`, [sid]);
  res.json({
    student, attendance: att, courses: courses.rows,
    marks: marks.rows.map((m) => ({ ...m, passed: m.marks_obtained >= m.pass_marks })),
    average_percentage: avg.average_percentage, upcoming_exams: upcoming.rows,
  });
});
