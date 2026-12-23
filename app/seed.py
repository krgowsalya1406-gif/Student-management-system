"""First-run setup: schema, the first Super Admin and optional realistic sample data."""
import os
import random
from datetime import date, datetime, time, timedelta

from flask import g
from werkzeug.security import generate_password_hash

from . import db, forms, services


def bootstrap(app):
    with app.test_request_context():
        g.user = None
        db.init_schema(db.conn())
        if not db.scalar("SELECT COUNT(*) FROM users WHERE role='super_admin'"):
            email, pw = os.getenv("SUPERADMIN_EMAIL", "").strip().lower(), os.getenv("SUPERADMIN_PASSWORD", "")
            if email and pw:
                if len(pw) < 8:
                    raise SystemExit("SUPERADMIN_PASSWORD needs at least 8 characters.")
                user("Super Admin", email, "super_admin", pw, must_change=1)
                print(f"Created super admin {email}")
            else:
                print("No super admin yet: set SUPERADMIN_EMAIL and SUPERADMIN_PASSWORD, then run init-db again.")
        if os.getenv("SEED_DEMO_DATA", "").lower() == "true" and not db.scalar("SELECT COUNT(*) FROM departments"):
            pw = os.getenv("DEMO_PASSWORD", "")
            if len(pw) < 8:
                raise SystemExit("Set DEMO_PASSWORD (8+ characters) to load sample data.")
            demo(pw)
            print("Sample data loaded.")
        db.commit()
        print("Database ready.")


def user(name, email, role, password, must_change=0, hashed=None):
    return db.insert("users", {"name": name, "email": email, "role": role, "must_change_password": must_change,
                               "password_hash": hashed or generate_password_hash(password), "created_at": services.now()})


def demo(password):
    rnd = random.Random(42)
    hashed = generate_password_hash(password)
    today = services.today()
    if not db.one("SELECT id FROM users WHERE email='super@demo.edu'"):
        user("Meena Raman", "super@demo.edu", "super_admin", None, hashed=hashed)
    admin = user("Arun Prakash", "admin@demo.edu", "college_admin", None, hashed=hashed)

    depts = {c: db.insert("departments", {"code": c, "name": n}) for c, n in
             [("CS", "Computer Science"), ("COM", "Commerce"), ("MATH", "Mathematics")]}
    courses = {c: db.insert("courses", {"department_id": depts[d], "code": c, "name": n, "duration_semesters": 6, "semester_fee": fee})
               for c, d, n, fee in [("BCA", "CS", "Bachelor of Computer Applications", 28000),
                                    ("BCOM", "COM", "Bachelor of Commerce", 22000), ("BSCM", "MATH", "B.Sc Mathematics", 18000)]}
    faculty = []
    for i, (name, dept, desig) in enumerate([("Dr. Kavitha Sundar", "CS", "Associate Professor"), ("Mr. Suresh Kumar", "CS", "Assistant Professor"),
                                             ("Ms. Priya Nair", "COM", "Assistant Professor"), ("Dr. Joseph Raj", "MATH", "Professor")], 1):
        uid = user(name, f"faculty{i}@demo.edu", "faculty", None, hashed=hashed)
        faculty.append(db.insert("faculty", {"user_id": uid, "employee_code": f"EMP{i:03d}", "department_id": depts[dept], "designation": desig,
                                             "qualification": "PhD" if "Dr." in name else "M.Phil", "phone": f"98400{i:05d}",
                                             "joining_date": date(2018 + i, 6, 1)}))
    plan = {"BCA": [("Data Structures", 0), ("Database Systems", 1), ("Discrete Mathematics", 3)],
            "BCOM": [("Financial Accounting", 2), ("Business Economics", 2)],
            "BSCM": [("Real Analysis", 3), ("Linear Algebra", 3)]}
    subjects, allocs = {}, []
    for course, items in plan.items():
        for n, (name, fac) in enumerate(items, 1):
            sid = db.insert("subjects", {"course_id": courses[course], "semester": 3, "code": f"{course[:3]}30{n}", "name": name, "credits": 4})
            aid = db.insert("allocations", {"subject_id": sid, "section": "A", "faculty_id": faculty[fac]})
            subjects.setdefault(course, []).append(sid)
            allocs.append((aid, sid, course, faculty[fac]))

    names = ["Aishwarya M", "Bharath K", "Catherine J", "Dinesh R", "Elakkiya S", "Farhan A", "Gayathri P", "Hariharan V", "Indhu L",
             "Jeevan T", "Keerthana B", "Lokesh N", "Madhumitha C", "Naveen D", "Oviya G", "Pradeep H", "Ramya E", "Sanjay F",
             "Tharani I", "Vignesh O", "Yamini Q", "Zubair U", "Anitha W", "Balaji X"]
    students = {}
    for i, name in enumerate(names):
        course = ["BCA", "BCA", "BCOM", "BSCM"][i % 4]
        seq = len(students.get(course, [])) + 1
        uid = user(name, f"student{i + 1}@demo.edu", "student", None, hashed=hashed)
        sid = db.insert("students", {"user_id": uid, "student_code": f"{today.year - 1}-{course}-{seq:03d}", "course_id": courses[course],
                                     "semester": 3, "section": "A", "dob": date(2006, 1 + i % 12, 1 + i % 27),
                                     "gender": "Female" if i % 2 == 0 else "Male", "phone": f"90030{i + 1:05d}", "address": "Chennai",
                                     "guardian_name": f"Parent of {name}", "guardian_phone": f"90940{i + 1:05d}",
                                     "admission_date": date(today.year - 1, 7, 1)})
        # a few students are deliberately weaker so alerts and risk rules have real data to act on
        students.setdefault(course, []).append((sid, uid, 0.58 if i % 7 == 3 else 0.9))

    days = [today - timedelta(d) for d in range(75, 0, -1) if (today - timedelta(d)).isoweekday() <= 5]
    for aid, sub, course, fac in allocs:
        marker = db.scalar("SELECT user_id FROM faculty WHERE id=%s", (fac,))
        for d in days[::2]:
            for sid, _, ability in students[course]:
                roll = rnd.random()
                status = "present" if roll < ability else ("leave" if roll > 0.98 else "absent")
                db.insert("attendance", {"student_id": sid, "subject_id": sub, "date": d, "status": status, "marked_by": marker})
    for fac in faculty:
        for d in days[-15:]:
            db.insert("faculty_attendance", {"faculty_id": fac, "date": d, "status": "present" if rnd.random() < 0.94 else "leave"})

    year = today.year - (today.month < 6)
    for course, cid in courses.items():
        for name, kind, ago, mx, pm, published in [("Internal Test 1", "internal", 60, 50, 20, 1), ("Model Semester Exam", "semester", 20, 100, 40, 1),
                                                   ("Internal Test 2", "internal", -20, 50, 20, 0)]:
            eid = db.insert("examinations", {"name": name, "type": kind, "course_id": cid, "semester": 3,
                                             "academic_year": f"{year}-{(year + 1) % 100:02d}", "published": published})
            for n, sub in enumerate(subjects[course]):
                pid = db.insert("exam_papers", {"exam_id": eid, "subject_id": sub, "exam_date": today - timedelta(ago - n), "start_time": time(10),
                                                "end_time": time(12), "room": "Hall A", "max_marks": mx, "pass_marks": pm})
                if published:
                    for sid, _, ability in students[course]:
                        score = max(0, min(1, rnd.gauss(ability - 0.17, 0.11)))
                        db.insert("marks", {"paper_id": pid, "student_id": sid, "marks_obtained": round(score * mx)})

    fee_no = 0
    for course, group in students.items():
        amount = db.scalar("SELECT semester_fee FROM courses WHERE id=%s", (courses[course],))
        for sid, _, _ in group:
            fee_id = db.insert("fees", {"student_id": sid, "title": "Tuition fee", "semester": 3, "amount": amount,
                                        "due_date": today - timedelta(10) if fee_no % 5 == 4 else today + timedelta(5 + fee_no % 3 * 10)})
            paid = [amount, amount, amount / 2, 0, 0][fee_no % 5]
            if paid:
                pid = db.insert("payments", {"fee_id": fee_id, "amount": paid, "method": "UPI", "reference": f"DEMO-UPI-{fee_id:05d}",
                                             "paid_on": today - timedelta(rnd.randint(1, 40)), "recorded_by": admin})
                db.update("payments", pid, {"receipt_no": f"RCPT-{today.year}-{pid:05d}"})
            fee_no += 1

    # timetable: one period a day per class, rotating subjects, no room or faculty clashes
    rooms = {"BCA": ("CS-101", 9), "BCOM": ("COM-201", 10), "BSCM": ("M-301", 11)}
    for aid, sub, course, fac in allocs:
        room, hour = rooms[course]
        idx = subjects[course].index(sub)
        for day in range(1, 6):
            if day % len(subjects[course]) == idx:
                db.insert("timetables", {"allocation_id": aid, "day_of_week": day, "start_time": time(hour), "end_time": time(hour, 50), "room": room})

    for n, (aid, sub, course, fac) in enumerate(allocs[:4]):
        db.insert("assignments", {"allocation_id": aid, "title": f"Assignment {n + 1}: unit review",
                                  "description": "Answer the unit review questions and upload a single PDF.",
                                  "due_at": datetime.combine(today + timedelta(7 + n), time(17)), "max_marks": 20, "created_at": services.now()})

    for title, body, cat, when in [("Semester examinations", "Check the examination timetable and clear pending dues before hall tickets are issued.", "Important", None),
                                   ("Annual Tech Symposium", "Registrations are open to all departments.", "Event", today + timedelta(18)),
                                   ("Submit assignments on time", "Late submissions are not accepted by the portal.", "Academic Reminder", None)]:
        db.insert("announcements", {"title": title, "body": body, "category": cat, "audience": "everyone", "event_date": when,
                                    "created_by": admin, "created_at": services.now()})
    services.log("Loaded sample data")
