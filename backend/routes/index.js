const express = require('express');
const { rateLimit } = require('express-rate-limit');
const { authenticate, authorize } = require('../middleware/auth');
const { validate, z, optStr, optDate, optInt, reqInt, reqDate, phone, email, password } = require('../middleware/validate');

const auth = require('../controllers/authController');
const students = require('../controllers/studentController');
const departments = require('../controllers/departmentController');
const teachers = require('../controllers/teacherController');
const courses = require('../controllers/courseController');
const attendance = require('../controllers/attendanceController');
const exams = require('../controllers/examController');
const marks = require('../controllers/markController');
const dashboard = require('../controllers/dashboardController');

const router = express.Router();
const admin = [authenticate, authorize('admin')];
const anyUser = [authenticate];

// ---------- schemas ----------
const schemas = {
  register: z.object({ name: z.string().trim().min(2, 'Name is too short').max(120), email: email(), phone: phone(), password: password() }),
  login: z.object({ email: email(), password: z.string().min(1, 'Password is required') }),
  profile: z.object({ name: z.string().trim().min(2).max(120), phone: phone(), address: optStr(500), parent_name: optStr(120), parent_phone: phone() }),
  changePassword: z.object({ current_password: z.string().min(1, 'Current password is required'), new_password: password() }),
  forgot: z.object({ email: email() }),
  reset: z.object({ token: z.string().min(10, 'Missing token'), password: password() }),
  student: z.object({
    student_code: z.preprocess((v) => (v === '' ? undefined : v), z.string().trim().max(20).regex(/^[A-Za-z0-9-]+$/, 'Letters, numbers and - only').optional()),
    name: z.string().trim().min(2, 'Name is too short').max(120),
    email: email(), phone: phone(), dob: optDate(),
    gender: z.preprocess((v) => (v === '' ? null : v), z.enum(['Male', 'Female', 'Other']).nullable().optional().default(null)),
    address: optStr(500), parent_name: optStr(120), parent_phone: phone(),
    department_id: optInt(1, 2147483647), year: optInt(1, 6),
    status: z.enum(['Active', 'Inactive', 'Graduated']).default('Active'),
  }),
  department: z.object({
    code: z.string().trim().toUpperCase().min(2, 'Code is too short').max(10), name: z.string().trim().min(2).max(120),
    head: optStr(120), description: optStr(1000),
  }),
  teacher: z.object({
    name: z.string().trim().min(2).max(120), email: email(), phone: phone(), designation: optStr(80), department_id: optInt(1, 2147483647),
  }),
  course: z.object({
    code: z.string().trim().toUpperCase().min(2).max(20), name: z.string().trim().min(2).max(140),
    credits: reqInt(1, 10), semester: optInt(1, 12), department_id: reqInt(), teacher_id: optInt(1, 2147483647),
  }),
  exam: z.object({
    name: z.string().trim().min(2).max(140), course_id: reqInt(), exam_date: reqDate(),
    max_marks: z.coerce.number().positive().max(1000), pass_marks: z.coerce.number().min(0).max(1000),
  }).refine((d) => d.pass_marks <= d.max_marks, { message: 'Pass marks cannot exceed maximum marks', path: ['pass_marks'] }),
  attendance: z.object({
    course_id: reqInt(), date: reqDate(),
    records: z.array(z.object({ student_id: reqInt(), status: z.enum(['Present', 'Absent', 'Late']) })).min(1, 'No records supplied').max(500),
  }),
  marks: z.object({
    exam_id: reqInt(),
    entries: z.array(z.object({ student_id: reqInt(), marks_obtained: z.coerce.number().min(0, 'Marks cannot be negative') })).min(1, 'No marks supplied').max(500),
  }),
};

// ---------- auth ----------
const authLimiter = rateLimit({ windowMs: 15 * 60 * 1000, limit: process.env.NODE_ENV === 'test' ? 1000 : 30, standardHeaders: true, legacyHeaders: false, message: { error: 'Too many attempts, please try again later' } });
router.post('/auth/register', authLimiter, validate(schemas.register), auth.register);
router.post('/auth/login', authLimiter, validate(schemas.login), auth.login);
router.post('/auth/logout', auth.logout);
router.post('/auth/forgot-password', authLimiter, validate(schemas.forgot), auth.forgotPassword);
router.post('/auth/reset-password', authLimiter, validate(schemas.reset), auth.resetPassword);
router.get('/auth/me', anyUser, auth.me);
router.put('/auth/me', anyUser, validate(schemas.profile), auth.updateMe);
router.put('/auth/password', anyUser, validate(schemas.changePassword), auth.changePassword);

// ---------- dashboard ----------
router.get('/dashboard/admin', admin, dashboard.admin);
router.get('/dashboard/student', anyUser, authorize('student'), dashboard.student);

// ---------- students ----------
router.get('/students', admin, students.list);
router.post('/students', admin, validate(schemas.student), students.create);
router.get('/students/:id', anyUser, students.get);
router.put('/students/:id', admin, validate(schemas.student), students.update);
router.delete('/students/:id', admin, students.remove);

// ---------- departments / teachers / courses (read: any user, write: admin) ----------
const crud = (base, ctrl, schema) => {
  router.get(base, anyUser, ctrl.list);
  router.get(`${base}/:id`, anyUser, ctrl.get);
  router.post(base, admin, validate(schema), ctrl.create);
  router.put(`${base}/:id`, admin, validate(schema), ctrl.update);
  router.delete(`${base}/:id`, admin, ctrl.remove);
};
crud('/departments', departments, schemas.department);
crud('/teachers', teachers, schemas.teacher);
crud('/courses', courses, schemas.course);
crud('/exams', exams, schemas.exam);

// ---------- attendance ----------
router.get('/attendance/sheet', admin, attendance.sheet);
router.get('/attendance/summary', anyUser, attendance.summary);
router.get('/attendance', anyUser, attendance.list);
router.post('/attendance/bulk', admin, validate(schemas.attendance), attendance.bulk);
router.delete('/attendance/:id', admin, attendance.remove);

// ---------- marks ----------
router.get('/marks/sheet', admin, marks.sheet);
router.get('/marks', anyUser, marks.list);
router.post('/marks/bulk', admin, validate(schemas.marks), marks.bulk);
router.delete('/marks/:id', admin, marks.remove);

module.exports = router;
