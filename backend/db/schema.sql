-- CampusNexus schema (idempotent). Applied by backend/db/migrate.js

CREATE TABLE IF NOT EXISTS users (
  id              SERIAL PRIMARY KEY,
  name            VARCHAR(120) NOT NULL,
  email           VARCHAR(160) NOT NULL UNIQUE,
  phone           VARCHAR(20),
  password_hash   TEXT NOT NULL,
  role            VARCHAR(10) NOT NULL DEFAULT 'student' CHECK (role IN ('admin', 'student')),
  reset_token_hash TEXT,
  reset_expires   TIMESTAMPTZ,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS departments (
  id          SERIAL PRIMARY KEY,
  code        VARCHAR(10) NOT NULL UNIQUE,
  name        VARCHAR(120) NOT NULL UNIQUE,
  head        VARCHAR(120),
  description TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS teachers (
  id            SERIAL PRIMARY KEY,
  name          VARCHAR(120) NOT NULL,
  email         VARCHAR(160) NOT NULL UNIQUE,
  phone         VARCHAR(20),
  designation   VARCHAR(80),
  department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS students (
  id            SERIAL PRIMARY KEY,
  student_code  VARCHAR(20) NOT NULL UNIQUE,
  user_id       INTEGER UNIQUE REFERENCES users(id) ON DELETE SET NULL,
  name          VARCHAR(120) NOT NULL,
  email         VARCHAR(160) NOT NULL UNIQUE,
  phone         VARCHAR(20),
  dob           DATE,
  gender        VARCHAR(10) CHECK (gender IN ('Male', 'Female', 'Other')),
  address       TEXT,
  parent_name   VARCHAR(120),
  parent_phone  VARCHAR(20),
  department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
  year          SMALLINT CHECK (year BETWEEN 1 AND 6),
  status        VARCHAR(10) NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Inactive', 'Graduated')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_students_department ON students(department_id);
CREATE INDEX IF NOT EXISTS idx_students_created ON students(created_at DESC);

CREATE TABLE IF NOT EXISTS courses (
  id            SERIAL PRIMARY KEY,
  code          VARCHAR(20) NOT NULL UNIQUE,
  name          VARCHAR(140) NOT NULL,
  credits       SMALLINT NOT NULL DEFAULT 3 CHECK (credits BETWEEN 1 AND 10),
  semester      SMALLINT CHECK (semester BETWEEN 1 AND 12),
  department_id INTEGER NOT NULL REFERENCES departments(id) ON DELETE RESTRICT,
  teacher_id    INTEGER REFERENCES teachers(id) ON DELETE SET NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_courses_department ON courses(department_id);

CREATE TABLE IF NOT EXISTS attendance (
  id          SERIAL PRIMARY KEY,
  student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  course_id   INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  date        DATE NOT NULL,
  status      VARCHAR(10) NOT NULL CHECK (status IN ('Present', 'Absent', 'Late')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (student_id, course_id, date)
);
CREATE INDEX IF NOT EXISTS idx_attendance_course_date ON attendance(course_id, date);

CREATE TABLE IF NOT EXISTS examinations (
  id          SERIAL PRIMARY KEY,
  name        VARCHAR(140) NOT NULL,
  course_id   INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
  exam_date   DATE NOT NULL,
  max_marks   NUMERIC(6,2) NOT NULL DEFAULT 100 CHECK (max_marks > 0),
  pass_marks  NUMERIC(6,2) NOT NULL DEFAULT 40 CHECK (pass_marks >= 0),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (pass_marks <= max_marks)
);
CREATE INDEX IF NOT EXISTS idx_exams_course ON examinations(course_id);

CREATE TABLE IF NOT EXISTS marks (
  id              SERIAL PRIMARY KEY,
  exam_id         INTEGER NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
  student_id      INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
  marks_obtained  NUMERIC(6,2) NOT NULL CHECK (marks_obtained >= 0),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (exam_id, student_id)
);
CREATE INDEX IF NOT EXISTS idx_marks_student ON marks(student_id);

CREATE TABLE IF NOT EXISTS schema_migrations (
  id         SERIAL PRIMARY KEY,
  filename   TEXT NOT NULL UNIQUE,
  applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
