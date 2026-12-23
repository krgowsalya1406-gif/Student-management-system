CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('super_admin','college_admin','faculty','student') NOT NULL,
  is_active TINYINT NOT NULL DEFAULT 1,
  session_version INT NOT NULL DEFAULT 1,
  must_change_password TINYINT NOT NULL DEFAULT 0,
  failed_logins INT NOT NULL DEFAULT 0,
  locked_until DATETIME NULL,
  last_login DATETIME NULL,
  created_at DATETIME NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS files (
  id INT AUTO_INCREMENT PRIMARY KEY,
  original_name VARCHAR(255) NOT NULL,
  mime VARCHAR(120) NOT NULL,
  size INT NOT NULL,
  data MEDIUMBLOB NOT NULL,
  uploaded_by INT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS departments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(12) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS courses (
  id INT AUTO_INCREMENT PRIMARY KEY,
  department_id INT NOT NULL,
  code VARCHAR(12) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  duration_semesters TINYINT NOT NULL,
  semester_fee DECIMAL(10,2) NOT NULL DEFAULT 0,
  UNIQUE (department_id, name),
  FOREIGN KEY (department_id) REFERENCES departments(id),
  CHECK (duration_semesters BETWEEN 1 AND 12), CHECK (semester_fee >= 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS subjects (
  id INT AUTO_INCREMENT PRIMARY KEY,
  course_id INT NOT NULL,
  semester TINYINT NOT NULL,
  code VARCHAR(12) NOT NULL UNIQUE,
  name VARCHAR(100) NOT NULL,
  credits TINYINT NOT NULL,
  UNIQUE (course_id, semester, name),
  FOREIGN KEY (course_id) REFERENCES courses(id),
  CHECK (credits BETWEEN 1 AND 10)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS faculty (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL UNIQUE,
  employee_code VARCHAR(20) NOT NULL UNIQUE,
  department_id INT NOT NULL,
  designation VARCHAR(80) NOT NULL,
  qualification VARCHAR(120),
  phone VARCHAR(15),
  joining_date DATE,
  photo_file_id INT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (department_id) REFERENCES departments(id),
  FOREIGN KEY (photo_file_id) REFERENCES files(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS students (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL UNIQUE,
  student_code VARCHAR(24) NOT NULL UNIQUE,
  course_id INT NOT NULL,
  semester TINYINT NOT NULL,
  section VARCHAR(4) NOT NULL DEFAULT 'A',
  dob DATE NOT NULL,
  gender ENUM('Female','Male','Other') NOT NULL,
  phone VARCHAR(15) NOT NULL,
  address VARCHAR(255),
  guardian_name VARCHAR(100),
  guardian_phone VARCHAR(15),
  admission_date DATE NOT NULL,
  status ENUM('active','inactive','graduated') NOT NULL DEFAULT 'active',
  photo_file_id INT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (course_id) REFERENCES courses(id),
  FOREIGN KEY (photo_file_id) REFERENCES files(id) ON DELETE SET NULL,
  INDEX (course_id, semester, section)
) ENGINE=InnoDB;

-- A "class" is course + semester + section. An allocation gives one subject of a class to one faculty member.
CREATE TABLE IF NOT EXISTS allocations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  subject_id INT NOT NULL,
  section VARCHAR(4) NOT NULL,
  faculty_id INT NOT NULL,
  UNIQUE (subject_id, section),
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (faculty_id) REFERENCES faculty(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS attendance (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id INT NOT NULL,
  subject_id INT NOT NULL,
  date DATE NOT NULL,
  status ENUM('present','absent','leave') NOT NULL,
  marked_by INT NULL,
  UNIQUE (student_id, subject_id, date),
  FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  FOREIGN KEY (marked_by) REFERENCES users(id) ON DELETE SET NULL,
  INDEX (subject_id, date)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS faculty_attendance (
  id INT AUTO_INCREMENT PRIMARY KEY,
  faculty_id INT NOT NULL,
  date DATE NOT NULL,
  status ENUM('present','absent','leave') NOT NULL,
  UNIQUE (faculty_id, date),
  FOREIGN KEY (faculty_id) REFERENCES faculty(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS examinations (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  type ENUM('internal','semester') NOT NULL,
  course_id INT NOT NULL,
  semester TINYINT NOT NULL,
  academic_year VARCHAR(9) NOT NULL,
  published TINYINT NOT NULL DEFAULT 0,
  UNIQUE (course_id, semester, academic_year, name),
  FOREIGN KEY (course_id) REFERENCES courses(id)
) ENGINE=InnoDB;

-- Examination timetable: one paper per subject per examination.
CREATE TABLE IF NOT EXISTS exam_papers (
  id INT AUTO_INCREMENT PRIMARY KEY,
  exam_id INT NOT NULL,
  subject_id INT NOT NULL,
  exam_date DATE NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  room VARCHAR(30),
  max_marks DECIMAL(6,2) NOT NULL,
  pass_marks DECIMAL(6,2) NOT NULL,
  UNIQUE (exam_id, subject_id),
  FOREIGN KEY (exam_id) REFERENCES examinations(id) ON DELETE CASCADE,
  FOREIGN KEY (subject_id) REFERENCES subjects(id),
  CHECK (max_marks > 0), CHECK (pass_marks >= 0 AND pass_marks <= max_marks), CHECK (end_time > start_time)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS marks (
  id INT AUTO_INCREMENT PRIMARY KEY,
  paper_id INT NOT NULL,
  student_id INT NOT NULL,
  marks_obtained DECIMAL(6,2) NOT NULL,
  is_absent TINYINT NOT NULL DEFAULT 0,
  UNIQUE (paper_id, student_id),
  FOREIGN KEY (paper_id) REFERENCES exam_papers(id) ON DELETE CASCADE,
  FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
  CHECK (marks_obtained >= 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS fees (
  id INT AUTO_INCREMENT PRIMARY KEY,
  student_id INT NOT NULL,
  title VARCHAR(100) NOT NULL,
  semester TINYINT NOT NULL,
  amount DECIMAL(10,2) NOT NULL,
  due_date DATE NOT NULL,
  UNIQUE (student_id, semester, title),
  FOREIGN KEY (student_id) REFERENCES students(id),
  CHECK (amount > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  fee_id INT NOT NULL,
  receipt_no VARCHAR(24) NULL UNIQUE,
  amount DECIMAL(10,2) NOT NULL,
  method ENUM('Cash','UPI','Card','Bank Transfer','Cheque') NOT NULL,
  reference VARCHAR(60) NULL UNIQUE,
  paid_on DATE NOT NULL,
  recorded_by INT NULL,
  FOREIGN KEY (fee_id) REFERENCES fees(id),
  FOREIGN KEY (recorded_by) REFERENCES users(id) ON DELETE SET NULL,
  CHECK (amount > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS timetables (
  id INT AUTO_INCREMENT PRIMARY KEY,
  allocation_id INT NOT NULL,
  day_of_week TINYINT NOT NULL,
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  room VARCHAR(30) NOT NULL,
  UNIQUE (allocation_id, day_of_week, start_time),
  FOREIGN KEY (allocation_id) REFERENCES allocations(id) ON DELETE CASCADE,
  CHECK (day_of_week BETWEEN 1 AND 6), CHECK (end_time > start_time)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS assignments (
  id INT AUTO_INCREMENT PRIMARY KEY,
  allocation_id INT NOT NULL,
  title VARCHAR(150) NOT NULL,
  description TEXT NOT NULL,
  due_at DATETIME NOT NULL,
  max_marks DECIMAL(6,2) NOT NULL,
  file_id INT NULL,
  created_at DATETIME NOT NULL,
  UNIQUE (allocation_id, title),
  FOREIGN KEY (allocation_id) REFERENCES allocations(id),
  FOREIGN KEY (file_id) REFERENCES files(id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS submissions (
  id INT AUTO_INCREMENT PRIMARY KEY,
  assignment_id INT NOT NULL,
  student_id INT NOT NULL,
  file_id INT NOT NULL,
  note VARCHAR(500),
  submitted_at DATETIME NOT NULL,
  marks DECIMAL(6,2) NULL,
  feedback VARCHAR(1000) NULL,
  graded_at DATETIME NULL,
  UNIQUE (assignment_id, student_id),
  FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE,
  FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
  FOREIGN KEY (file_id) REFERENCES files(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS announcements (
  id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(150) NOT NULL,
  body TEXT NOT NULL,
  category ENUM('Announcement','Important','Event','Academic Reminder','Message') NOT NULL,
  audience ENUM('everyone','students','faculty','class') NOT NULL,
  course_id INT NULL, semester TINYINT NULL, section VARCHAR(4) NULL,
  event_date DATE NULL,
  created_by INT NOT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
  FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  title VARCHAR(150) NOT NULL,
  body VARCHAR(500) NOT NULL,
  link VARCHAR(200),
  dedupe_key VARCHAR(100) NULL,
  is_read TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL,
  UNIQUE (user_id, dedupe_key),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS activity_log (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NULL,
  action VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
) ENGINE=InnoDB;
